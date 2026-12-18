"""`extract` step: model read per page → grounding → at most one retry with the reasons → values for review.

Step 2 routes every value to review (table read, normalisation and auto-check are step 3). Gemini's calls happen
before the write transaction; all writes for the document happen in one lease-fenced transaction.
"""
from __future__ import annotations

import re
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from sqlalchemy import func, insert, select, update
from sqlalchemy.engine import Engine

from careledger import schema
from careledger.audit import append as audit, write_anchor
from careledger.grounding import RowCheck, check_row, row_slopes
from careledger.llm.gemini import (BadJson, Blocked, DemoMiss, GeminiClient, NotConfigured, RateLimited,
                                   SourceNotApproved, Truncated)
from careledger.llm.model_read import READ_A_SCHEMA, build_prompt
from careledger.pipeline.words import load_words
from careledger.pixel_read import pixels_gate, read_boxes
from careledger.runner.fencing import StepHandled, fenced
from careledger.runner.queue import Claim, dead_letter, defer
from careledger.words import Word

ClientFactory = Callable[[Engine], GeminiClient]
QUOTA_WAIT_LIMIT = timedelta(hours=72)  # from the first quota wait: two daily resets missed, then give up visibly
UNREADABLE = (Blocked, Truncated, BadJson)


_DATE = re.compile(r"(\d{1,2})[/\- ]([A-Za-z]{3}|\d{1,2})[/\- ](\d{4})")


def parse_report_date(s: str | None) -> date | None:
    """Indian lab dates are day-first: '15/02/2026', '21/Apr/2021 01:09PM', '03 Nov 2020', '22-12-2023'."""
    m = _DATE.search(s or "")
    if not m:
        return None
    day, month, year = m.groups()
    fmt = "%d %b %Y" if month.isalpha() else "%d %m %Y"
    try:
        return datetime.strptime(f"{day} {month.title()} {year}", fmt).date()
    except ValueError:
        return None


def _word_id(w) -> str:
    return getattr(w, "word_id", None) or w.id


def date_word_ids(words, date_text: str | None) -> list[str]:
    """The ids of the word(s) on the page that print `date_text` (preferring the one after "Collected")."""
    target = parse_report_date(date_text)
    if target is None:
        return []
    seq = list(words)
    for size in (1, 2, 3):
        hits = [i for i in range(len(seq) - size + 1)
                if parse_report_date(" ".join(w.text for w in seq[i:i + size])) == target]
        if hits:
            best = next((i for i in hits if i and "collect" in seq[i - 1].text.lower()), hits[0])
            return [_word_id(w) for w in seq[best:best + size]]
    return []


def date_grounded(words: dict[str, Word], ids: list[str], date_text: str | None) -> bool:
    """The collection date is grounded when the words it cites exist and say the same date."""
    target = parse_report_date(date_text)
    if target is None or not ids or any(i not in words for i in ids):
        return False
    return parse_report_date(" ".join(words[i].text for i in ids)) == target


def _pixel_reads(pages, results, words_by_page, data_dir: Path) -> dict:
    """Text pages only: what the page image shows under each value's cited words (the third read)."""
    from PIL import Image

    out = {}
    for p in pages:
        res = results.get(p.id)
        if p.word_source != "text_layer" or not res or not res["answer"]:
            continue
        words = words_by_page[p.id]
        boxes = []
        for row in res["answer"].get("rows") or []:
            cited = [words[i] for i in row.get("value_ids") or [] if i in words]
            boxes.append((min(w.x0 for w in cited), min(w.y0 for w in cited), max(w.x1 for w in cited),
                          max(w.y1 for w in cited)) if cited else None)
        with Image.open(data_dir / p.image_ref) as im:
            out[p.id] = read_boxes(im, boxes)
    return out


def _check(rows: list[dict], words: dict[str, Word], image_page: bool) -> list[RowCheck]:
    slopes = row_slopes(rows, words) if image_page else [None] * len(rows)
    return [check_row(r, words, image_page=image_page, slope=s) for r, s in zip(rows, slopes)]


def _reasons(rows, checks, words) -> list[dict]:
    out = []
    for i, (r, c) in enumerate(zip(rows, checks)):
        if c.grounded:
            continue
        cited = ", ".join(f"{wid} '{words[wid].text}'" for wid in r.get("value_ids") or [] if wid in words)
        out.append({"row": i, "label": r.get("label_raw", ""), "reasons": c.reasons, "cited": cited})
    return out


def _bbox(row: dict, words: dict[str, Word]) -> list[float] | None:
    ws = [words[i] for k in ("label_ids", "value_ids", "unit_ids") for i in row.get(k) or [] if i in words]
    if not ws:
        return None
    return [min(w.x0 for w in ws), min(w.y0 for w in ws), max(w.x1 for w in ws), max(w.y1 for w in ws)]


def _attempt_id(engine: Engine, claim: Claim) -> int | None:
    with engine.connect() as c:
        return c.execute(select(schema.step_attempts.c.id).where(schema.step_attempts.c.step_id == claim.step_id,
                                                                 schema.step_attempts.c.attempt == claim.attempt)).scalar()


def _read_page(client, claim, attempt_id, page, words: dict[str, Word], image_png: bytes) -> dict:
    """Returns {"answer", "checks", "attempt", "error"} for one page; raises quota/transient errors."""
    ordered = sorted(words.values(), key=lambda w: int(w.id[1:]) if w.id[1:].isdigit() else 0)
    image_page = page.word_source == "ocr"
    kw = dict(document_id=claim.document_id, page_no=page.page_no, image_png=image_png, schema=READ_A_SCHEMA,
              step_attempt_id=attempt_id)
    try:
        first = client.generate_json(prompt=build_prompt(ordered, None), **kw)
    except UNREADABLE as exc:
        first, first_error = None, exc
    else:
        first_error = None
    if first is not None:
        rows = first.get("rows") or []
        checks = _check(rows, words, image_page)
        if rows and all(c.grounded for c in checks):  # an empty answer deserves the retry too
            return {"answer": first, "checks": checks, "attempt": 1, "error": None}
        problems = _reasons(rows, checks, words) or [{"row": "all", "label": "", "reasons": ["no_rows_returned"]}]
        retry_prompt = build_prompt(ordered, problems)
    else:
        rows, checks = [], []
        retry_prompt = build_prompt(ordered, [{"row": "all", "label": "", "reasons": [f"unusable_answer ({first_error})"]}])
    # (The retry prompt always differs from the first, so it can never be answered from the first call's cache.)
    try:  # the one bounded retry (decision 030)
        second = client.generate_json(prompt=retry_prompt, **kw)
    except UNREADABLE as exc:
        if first is not None:
            return {"answer": first, "checks": checks, "attempt": 1, "error": None}
        return {"answer": None, "checks": [], "attempt": 2, "error": f"{type(exc).__name__}: {exc}; first: {first_error}"}
    rows2 = second.get("rows") or []
    checks2 = _check(rows2, words, image_page)
    counts = {"first_rows": len(rows), "retry_rows": len(rows2)}
    # Use the retry only if it lost no rows: told "row N has problems", a model may simply drop row N.
    if first is None or (len(rows2) >= len(rows) and sum(c.grounded for c in checks2) >= sum(c.grounded for c in checks)):
        return {"answer": second, "checks": checks2, "attempt": 2, "error": None, **counts}
    return {"answer": first, "checks": checks, "attempt": 1, "error": None, **counts}


def handle_extract(engine: Engine, claim: Claim, *, data_dir: Path, client_factory: ClientFactory) -> str | None:
    data_dir = Path(data_dir)
    with engine.connect() as c:
        pages = c.execute(select(schema.pages).where(schema.pages.c.document_id == claim.document_id)
                          .order_by(schema.pages.c.page_no)).all()
        report_id = c.execute(select(schema.reports.c.id).where(schema.reports.c.document_id == claim.document_id)).scalar()
        done_pages = set()
        if report_id is not None:
            done_pages = {r[0] for r in c.execute(select(schema.report_values.c.page_id).where(schema.report_values.c.report_id == report_id))}
        words_by_page = {p.id: load_words(c, p.id) for p in pages}
    todo = [p for p in pages if p.id not in done_pages]
    client = client_factory(engine) if todo else None
    attempt_id = _attempt_id(engine, claim)
    results = {}
    try:
        for p in todo:
            results[p.id] = _read_page(client, claim, attempt_id, p, words_by_page[p.id],
                                       (data_dir / p.image_ref).read_bytes())
    except RateLimited as exc:
        now = datetime.now(timezone.utc)
        with engine.connect() as c:
            first = c.execute(select(func.min(schema.step_attempts.c.started_at)).where(
                schema.step_attempts.c.step_id == claim.step_id,
                schema.step_attempts.c.outcome == "deferred")).scalar()
        if first is not None and now - first >= QUOTA_WAIT_LIMIT:
            dead_letter(engine, claim, f"quota: still rate limited 72 h after the first quota wait ({exc})")
            raise StepHandled("quota exhausted") from exc
        defer(engine, claim, now + exc.retry_after, str(exc))
        raise StepHandled("deferred for quota") from exc
    except NotConfigured as exc:  # a wrong key or model: retrying for 13 minutes would only hide it
        dead_letter(engine, claim, str(exc))
        raise StepHandled("Gemini not configured") from exc
    except SourceNotApproved as exc:
        dead_letter(engine, claim, f"source_not_approved: {exc}")
        raise StepHandled("source not approved") from exc
    except DemoMiss as exc:  # demo mode never falls back to a live call (decision 067)
        dead_letter(engine, claim, f"demo: {exc}")
        raise StepHandled("not in the demo pack") from exc

    pixels = _pixel_reads(pages, results, words_by_page, data_dir)

    n_values = n_grounded = 0
    with fenced(engine, claim) as c:
        for pid, res in results.items():  # each page's own header: step 5 groups pages into reports by it
            a = res["answer"] or {}
            head = {"lab_name": a.get("lab_name") or "", "collection_date": a.get("collection_date") or "",
                    "report_date": a.get("report_date") or "", "patient_name": (a.get("patient") or {}).get("name") or ""}
            if res["answer"]:
                head["collection_date_grounded"] = date_grounded(words_by_page[pid], a.get("collection_date_ids") or [],
                                                                 a.get("collection_date"))
            c.execute(update(schema.pages).where(schema.pages.c.id == pid)
                      .values(header=head if res["answer"] and any(head.values()) else None))
        if report_id is None:
            header = next((r["answer"] for r in results.values() if r["answer"]), {}) or {}
            report_id = uuid.uuid4()
            c.execute(insert(schema.reports).values(
                id=report_id, document_id=claim.document_id, lab_name=(header.get("lab_name") or None),
                collection_date=parse_report_date(header.get("collection_date")), report_date=parse_report_date(header.get("report_date"))))
            for p in pages:
                c.execute(insert(schema.report_pages).values(report_id=report_id, page_id=p.id, ord=p.page_no))
            c.execute(insert(schema.review_queue).values(kind="patient", report_id=report_id, reason="choose_patient"))
            audit(c, actor="worker:extract", action="report.created", entity_ref=f"report:{report_id}",
                  document_id=claim.document_id)
        for p in todo:
            res, words = results[p.id], words_by_page[p.id]
            if res["answer"] is None or not (res["answer"].get("rows") or []):
                reason = "page_unreadable_by_model" if res["answer"] is None else "no_rows_found"
                c.execute(insert(schema.review_queue).values(kind="unreadable_page", report_id=report_id, page_id=p.id,
                                                             reason=reason))
                audit(c, actor="worker:extract", action=f"page.{reason}", entity_ref=f"page:{p.id}",
                      document_id=claim.document_id, reason=res["error"])
                continue
            for i, (row, chk) in enumerate(zip(res["answer"].get("rows") or [], res["checks"])):
                value_id = uuid.uuid4()
                gates = {"approved_source": {"result": "pass"},
                         "grounded": {"result": "pass" if chk.grounded else "fail", "reasons": chk.reasons},
                         "unit_matches_evidence": {"result": "pass" if chk.unit_ok else "fail"},
                         "image_page": p.word_source == "ocr",
                         "pixels_agree": (pixels_gate(row.get("value_raw") or "", pixels[p.id][i])
                                          if p.id in pixels else
                                          {"result": "n/a", "detail": "photo: its words already come from the pixels"})}
                unit_text = chk.unit_text
                if p.word_source == "ocr" and not chk.unit_ok and chk.unit_text:
                    # OCR of a unit is the weaker read on images (e.g. 'g/dL' -> '7p/6'): keep it as evidence for
                    # the caregiver, and show the model's unit, which the caregiver confirms against the crop.
                    gates["unit_matches_evidence"]["page_text"] = chk.unit_text
                    unit_text = None
                c.execute(insert(schema.report_values).values(
                    id=value_id, report_id=report_id, page_id=p.id, row_index=i, label_raw=row.get("label_raw") or "",
                    value_raw=row.get("value_raw") or "", unit_raw=row.get("unit_raw"), range_raw=row.get("range_raw"),
                    flag_raw=row.get("flag_raw"), label_text=chk.label_text, unit_text=unit_text,
                    provenance={"page_no": p.page_no, "bbox": _bbox(row, words),
                                "word_ids": {k: row.get(f"{k}_ids") or [] for k in ("label", "value", "unit", "range")}},
                    model_read={**row, "attempt": res["attempt"], "first_rows": res.get("first_rows"),
                            "retry_rows": res.get("retry_rows")}, gates=gates, status="needs_review"))
                c.execute(insert(schema.review_queue).values(
                    kind="value", value_id=value_id, report_id=report_id,
                    reason="step2_review_all" if chk.grounded else "ungrounded"))
                audit(c, actor="worker:extract", action="value.extracted", entity_ref=f"value:{value_id}",
                      document_id=claim.document_id, after={"value": row.get("value_raw"), "unit": row.get("unit_raw")},
                      reason=None if chk.grounded else "ungrounded: " + ",".join(chk.reasons))
                n_values += 1
                n_grounded += chk.grounded
        c.execute(update(schema.documents).where(schema.documents.c.id == claim.document_id).values(status="done"))
        from careledger.runner.queue import enqueue

        enqueue(c, claim.document_id, "route")
        audit(c, actor="worker:extract", action="pipeline.extract", entity_ref=f"document:{claim.document_id}",
              document_id=claim.document_id, reason=f"{n_values} values, {n_grounded} grounded")
    write_anchor(engine, data_dir / "audit_anchor")
    return f"{n_values} values, {n_grounded} grounded"
