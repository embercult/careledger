"""Routing (design §5 step 12, §7): compute every gate for every open value and decide.

A value is auto-checked only when every gate passes and no always-review condition holds; otherwise it goes
to review with the failing gates named. Verified, rejected and replaced values are never touched. Routing
is idempotent and re-runs when a patient is assigned or a layout's trust changes.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Literal

from sqlalchemy import insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Connection

from careledger import schema
from careledger.audit import append as audit, write_anchor
from careledger.data import LabTest, load_lab_tests
from careledger.grounding import normalise_token
from careledger.normalise import load_units, normalise
from careledger.pipeline.words import load_words
from careledger.table_read import agree, match_row, parse_table, table_header
from careledger.validate import Check, abnormal, date_ok, flag_consistent, plausible

GATES = ("approved_source", "grounded", "unit_matches_evidence", "table_read_agrees", "exact_alias_loinc", "unit_valid",
         "value_plausible", "flag_consistent", "dates_valid", "layout_trusted", "patient_resolved", "grouping_certain",
         "text_layer_page", "pixels_agree")
OPEN = ("extracted", "needs_review", "auto_checked")
LOW_OCR = 0.85
f, r, p, ri = schema.report_values, schema.reports, schema.pages, schema.review_queue


@dataclass
class RouteSummary:
    auto_checked: int = 0
    needs_review: int = 0
    changed: int = 0


@lru_cache(maxsize=1)
def _tables() -> tuple[dict[str, LabTest], list[LabTest], dict]:
    lab_tests = load_lab_tests()
    return {a.key: a for a in lab_tests}, lab_tests, load_units()


def decide(gates: dict, always: dict) -> Literal["auto_checked", "needs_review"]:
    if all(gates.get(g, {}).get("result") == "pass" for g in GATES) and not any(always.values()):
        return "auto_checked"
    return "needs_review"


def layout_fingerprint(words, lab_name: str | None, page_width: int) -> str | None:
    header = table_header(list(words))
    if header is None:
        return None
    texts, cols = header
    bands = sorted((c, round(x / page_width * 50)) for c, x in cols.items())  # 2 % of page width
    key = "|".join([(lab_name or "").strip().casefold(), " ".join(t.casefold() for t in texts), repr(bands)])
    return hashlib.sha256(key.encode()).hexdigest()[:32]


def _g(result: str, detail: str = "") -> dict:
    return {"result": result, "detail": detail}


def route_report(conn: Connection, report_id, *, revoke_reason: str | None = None) -> RouteSummary:
    by_key, lab_tests, units = _tables()
    rep = conn.execute(select(r).where(r.c.id == report_id)).one()
    # One locking rule: lock this report's open values first (in id order), before anything takes the audit lock,
    # so a caregiver's concurrent verify/reject either waits for routing or routing sees its result.
    open_values = conn.execute(select(f).where(f.c.report_id == report_id, f.c.status.in_(OPEN))
                              .order_by(f.c.id).with_for_update()).all()
    # A report's own pages (step 5: a document may hold several reports, and a report may span documents).
    pages = {pg.id: pg for pg in conn.execute(select(p).join(schema.report_pages, schema.report_pages.c.page_id == p.c.id)
                                                  .where(schema.report_pages.c.report_id == report_id))}
    if not pages:  # reports made before report_pages rows existed for them: the document's pages
        pages = {pg.id: pg for pg in conn.execute(select(p).where(p.c.document_id == rep.document_id))}
    doc_ids = {pg.document_id for pg in pages.values()} or {rep.document_id}
    source_ok = all(conn.execute(select(schema.documents.c.source_ok).where(schema.documents.c.id.in_(doc_ids))).scalars())
    words = {pid: load_words(conn, pid) for pid in pages}
    table_read = {pid: parse_table(list(words[pid].values()), page_width=pg.width_px)
              for pid, pg in pages.items() if pg.word_source == "text_layer"}

    fingerprint = rep.layout_fingerprint
    if fingerprint is None:
        for pid in sorted(pages, key=lambda i: pages[i].page_no):
            fingerprint = layout_fingerprint(words[pid].values(), rep.lab_name, pages[pid].width_px)
            if fingerprint:
                break
        if fingerprint:
            conn.execute(update(r).where(r.c.id == report_id).values(layout_fingerprint=fingerprint))
            conn.execute(pg_insert(schema.layouts).values(fingerprint=fingerprint, lab_name=rep.lab_name)
                         .on_conflict_do_nothing(index_elements=["fingerprint"]))
    layout = conn.execute(select(schema.layouts).where(schema.layouts.c.fingerprint == fingerprint)
                          .with_for_update(read=True)).first() if fingerprint else None
    trusted = bool(layout and layout.trusted and rep.lab_name)
    if trusted:
        layout_detail = ""
    elif not rep.lab_name:
        layout_detail = "lab not identified on the report"
    elif layout is not None and layout.revoked_at is not None:
        why = revoke_reason
        if why is None:
            why = conn.execute(select(schema.audit_events.c.reason)
                               .where(schema.audit_events.c.action == "layout.revoked",
                                      schema.audit_events.c.entity_ref == f"layout:{fingerprint}")
                               .order_by(schema.audit_events.c.id.desc()).limit(1)).scalar() or ""
        cause = "after a rejection" if "rejection" in why else (
            "after an erasure" if "erasure" in why else "after a correction")
        layout_detail = f"layout trust revoked {layout.revoked_at:%Y-%m-%d %H:%M} {cause}"
    else:
        layout_detail = "layout not yet trusted (k=3)"
    dates = date_ok(rep.collection_date, rep.report_date)
    if dates.result == "pass":
        from careledger.pipeline.extract import parse_report_date

        heads = [pg.header for pg in pages.values()]
        confirmed = conn.execute(select(schema.audit_events.c.id).where(
            schema.audit_events.c.action == "report.collection_date_set",
            schema.audit_events.c.entity_ref == f"report:{report_id}").limit(1)).first() is not None
        if not confirmed and not any(h and h.get("collection_date_grounded") and parse_report_date(h.get("collection_date"))
                                     == rep.collection_date for h in heads):
            dates = Check("fail", "collection date not printed on the page: its words were not cited, "
                                  "or they say another date")
    summary = RouteSummary()

    # Descriptive columns (lab_test, LOINC, canonical value) for values people already decided, e.g. verified
    # before this report was routed; their status and gates are never touched.
    for done in conn.execute(select(f).where(f.c.report_id == report_id, f.c.status.not_in(OPEN),
                                             f.c.lab_test_key.is_(None))).all():
        nd = normalise(done.label_text or done.label_raw, done.value_raw, done.unit_text or done.unit_raw, lab_tests, units)
        conn.execute(update(f).where(f.c.id == done.id).values(
            lab_test_key=nd.lab_test_key, loinc=nd.loinc, value_type=nd.value_type, value_num=nd.value_num,
            unit_canonical=nd.unit_canonical, value_canonical=nd.value_canonical))

    regrouped = set(conn.execute(select(schema.review_queue.c.value_id).where(
        schema.review_queue.c.report_id == report_id, schema.review_queue.c.resolved_at.is_(None),
        schema.review_queue.c.reason.in_(("regrouped", "unlinked", "reopened")))).scalars())
    grouping_open = conn.execute(select(schema.review_queue.c.id).where(
        schema.review_queue.c.report_id == report_id, schema.review_queue.c.kind == "grouping",
        schema.review_queue.c.resolved_at.is_(None))).first() is not None
    amended, repeated, amended_date = {}, set(), None
    if rep.amends is not None:
        from careledger.pipeline.group import _values

        amended, theirs_rep = _values(conn, rep.amends)
        repeated = theirs_rep | _values(conn, report_id)[1]
        amended_date = conn.execute(select(r.c.collection_date).where(r.c.id == rep.amends)).scalar()

    def grouping_gate(report_value) -> dict:
        if grouping_open:
            return _g("fail", "waiting for the answer to 'same report?'")
        label = " ".join((report_value.label_text or report_value.label_raw or "").casefold().split())
        if label in repeated:
            return _g("fail", "this test is printed more than once; compare it with the report this one amends")
        old = amended.get(label)
        if old is not None and normalise_token(report_value.value_raw) != old[1]:
            when = f" of {amended_date:%d/%m/%Y}" if amended_date else ""
            return _g("fail", f"changed from {old[0]} in the report{when} it amends; verifying replaces {old[0]}"
                              f" (keep both if it is a separate test)")
        return _g("pass")

    for report_value in open_values:
        page = pages[report_value.page_id]
        text_page = page.word_source == "text_layer"
        n = normalise(report_value.label_text or report_value.label_raw, report_value.value_raw, report_value.unit_text or report_value.unit_raw, lab_tests, units)
        lab_test = by_key.get(n.lab_test_key) if n.lab_test_key else None
        row = {"label_text": report_value.label_text, "label_raw": report_value.label_raw, "value_raw": report_value.value_raw,
               "unit_text": report_value.unit_text, "unit_raw": report_value.unit_raw, "range_raw": report_value.range_raw,
               "flag_raw": report_value.flag_raw}
        rb_row = None
        if text_page:
            agrees, why = agree(row, table_read.get(report_value.page_id, []))
            rb_gate = _g("pass" if agrees else "fail", why)
            rb_row = match_row(row, table_read.get(report_value.page_id, []))
        else:
            rb_gate = _g("n/a", "photo: no second read (decision 027)")
        cited = [w for ids in ((report_value.provenance or {}).get("word_ids") or {}).values() for w in ids]
        confs = [words[report_value.page_id][w].confidence for w in cited if w in words[report_value.page_id]]
        low_ocr = any(c is not None and c < LOW_OCR for c in confs)
        flag_check = flag_consistent(n.value_num, report_value.flag_raw, report_value.range_raw)
        if rb_row is not None and flag_check.result == "pass":  # both reads must be consistent
            flag_check = flag_consistent(n.value_num, rb_row.flag, rb_row.range)
        gates = dict(report_value.gates or {})
        gates.update({
            "approved_source": _g("pass" if source_ok else "fail"),
            "grounded": gates.get("grounded") or _g("fail", "not grounded"),
            "unit_matches_evidence": gates.get("unit_matches_evidence") or _g("fail", "not checked"),
            "table_read_agrees": rb_gate,
            "exact_alias_loinc": _g("pass" if n.loinc else "fail", ", ".join(n.reasons)),
            "unit_valid": _g("pass" if n.unit_canonical else "fail", "" if n.unit_canonical else "unit not in the unit table"),
            "value_plausible": plausible(n, lab_test).as_gate(),
            "flag_consistent": flag_check.as_gate(),
            "dates_valid": dates.as_gate(),
            "layout_trusted": _g("pass" if trusted else "fail", layout_detail),
            "patient_resolved": _g("pass" if rep.patient_id else "fail", "" if rep.patient_id else "patient not chosen"),
            "grouping_certain": grouping_gate(report_value),
            "text_layer_page": _g("pass" if text_page else "fail", "" if text_page else "photo or scan"),
            "pixels_agree": gates.get("pixels_agree") or _g("fail", "pixels not read"),
        })
        always = {"image_page": not text_page,
                  # moved, un-hidden or reopened by a caregiver: a person looks again before it shows
                  # sticky in gates["always_review"] so a second re-route never clears it
                  "regrouped": report_value.id in regrouped
                  or bool(((report_value.gates or {}).get("always_review") or {}).get("regrouped")),
                  # abnormal if EITHER read says so: one model misread must not hide a lab's flag
                  "abnormal": abnormal(n.value_num, report_value.range_raw, report_value.flag_raw)
                  or (rb_row is not None and abnormal(n.value_num, rb_row.range, rb_row.flag)),
                  "censored_or_qualitative": n.value_type in ("censored", "qualitative"),
                  "low_ocr_confidence": low_ocr}
        gates["always_review"] = always
        status = decide(gates, always)
        failing = [g for g in GATES if gates[g].get("result") != "pass"] + [k for k, v in always.items() if v]

        changed = status != report_value.status
        conn.execute(update(f).where(f.c.id == report_value.id).values(
            gates=gates, table_read=rb_gate, lab_test_key=n.lab_test_key, loinc=n.loinc, value_type=n.value_type,
            value_num=n.value_num, unit_canonical=n.unit_canonical, value_canonical=n.value_canonical, status=status,
            version=f.c.version + 1 if changed else f.c.version))
        open_item = conn.execute(select(ri.c.id).where(ri.c.value_id == report_value.id, ri.c.resolved_at.is_(None))).scalar()
        if status == "needs_review":
            reason = "gates: " + ", ".join(failing)
            if open_item:
                conn.execute(update(ri).where(ri.c.id == open_item).values(reason=reason))
            else:
                conn.execute(insert(ri).values(kind="value", value_id=report_value.id, report_id=report_id, reason=reason))
            summary.needs_review += 1
        else:
            if open_item:
                conn.execute(update(ri).where(ri.c.id == open_item).values(resolved_at=datetime.now(timezone.utc)))
            summary.auto_checked += 1
        if changed or "layout_trusted" not in (report_value.gates or {}):
            summary.changed += 1
            audit(conn, actor="worker:route", action="value.routed", entity_ref=f"value:{report_value.id}",
                  document_id=rep.document_id, reason=f"{status}; failing: {', '.join(failing) or 'none'}")
    return summary


def handle_route(engine, claim, *, data_dir: Path | None = None) -> str:
    from careledger.pipeline.group import group_document
    from careledger.runner.fencing import fenced

    with fenced(engine, claim) as c:
        report_ids = group_document(c, claim.document_id)  # step 5: form reports first (idempotent)
        if not report_ids:
            return "no report"
        total = RouteSummary()
        for rid in report_ids:
            s = route_report(c, rid)
            total.auto_checked += s.auto_checked
            total.needs_review += s.needs_review
    if data_dir is not None:
        write_anchor(engine, Path(data_dir) / "audit_anchor")
    return f"{len(report_ids)} report(s): {total.auto_checked} auto-checked, {total.needs_review} to review"


def reroute(conn: Connection, report_ids) -> None:
    for rid in report_ids:
        route_report(conn, rid)


