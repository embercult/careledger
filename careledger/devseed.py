"""Fill a local database with synthetic reports ready to review, through the real pipeline (pages, words,
extract) but with Gemini replaced by an answer built from each report's ground truth: no network, no quota.

    python -m careledger.devseed --n 3

For demos and end-to-end tests only. Refuses any database that is not local.
"""
from __future__ import annotations

import argparse
import random
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.engine import Engine, make_url

from careledger import schema
from careledger.data import load_lab_tests
from careledger.generator import PATIENTS, ground_truth, make_report, render_pdf
from careledger.intake import ingest
from careledger.llm.model_read import SCHEMA_VERSION
from careledger.pipeline.extract import date_word_ids, handle_extract
from careledger.pipeline.pages import handle_pages
from careledger.pipeline.words import handle_words
from careledger.route import handle_route
from careledger.runner.worker import run_once
from careledger.settings import Settings
from careledger.sources.guard import SourceGuard


def value_word(words, label: str, value_text: str, used: set):
    """The word that prints `value_text` on the row labelled `label`: the label's line is found first, so a range
    bound or another row with the same number is never taken. Falls back to the first unused match in page order."""
    def cy(w):
        return (w.y0 + w.y1) / 2
    first = label.split()[0] if label.split() else ""
    for w in sorted((w for w in words if w.text == first), key=lambda w: (w.y0, w.x0)):
        line = sorted((x for x in words if abs(cy(x) - cy(w)) < 8 and x.x0 >= w.x0), key=lambda x: x.x0)
        if " ".join(x.text for x in line).startswith(label):
            end = line[len(label.split()) - 1].x1
            hit = next((x for x in line if x.text == value_text and x.x0 > end and x.word_id not in used), None)
            if hit is not None:
                return hit
    return next(w for w in sorted(words, key=lambda w: (w.y0, w.x0)) if w.text == value_text and w.word_id not in used)


class GroundTruthClient:
    """Answers model read from the generator's ground truth, citing the page's real word ids."""

    model, schema_version = "ground-truth", SCHEMA_VERSION

    def __init__(self, engine: Engine, truths: dict[uuid.UUID, dict]):
        self.engine, self.truths = engine, truths

    def generate_json(self, *, document_id, page_no, image_png, prompt, schema, step_attempt_id):  # noqa: ARG002
        truth = self.truths[document_id]
        with self.engine.connect() as c:
            page_id = c.execute(select(schema_pages.c.id).where(schema_pages.c.document_id == document_id,
                                                                schema_pages.c.page_no == page_no)).scalar_one()
            words = c.execute(select(schema_words).where(schema_words.c.page_id == page_id)).all()
        rows, used = [], set()
        for r in (r for r in truth["rows"] if r["page_no"] == page_no):
            value = value_word(words, r["label"], r["value_text"], used)  # never cite a value word twice
            used.add(value.word_id)
            band = [w for w in words if abs((w.y0 + w.y1) / 2 - (value.y0 + value.y1) / 2) < 8]
            label = sorted((w for w in band if w.x1 < value.x0 - 20 and w.x0 < 700), key=lambda w: w.x0)
            unit = [w for w in band if w.text == r["unit"] and w.x0 > value.x1][:1]
            rows.append({"label_raw": r["label"], "value_raw": r["value_text"], "unit_raw": r["unit"],
                         "range_raw": r["range_text"], "flag_raw": r["flag"], "label_ids": [w.word_id for w in label],
                         "value_ids": [value.word_id], "unit_ids": [w.word_id for w in unit], "range_ids": []})
        head = (truth.get("page_headers") or {}).get(page_no) or truth
        return {"doc_type": "lab_report", "lab_name": head["lab_name"], "collection_date": head["collection_date"],
                "collection_date_ids": date_word_ids(sorted(words, key=lambda w: (round(w.y0 / 8), w.x0)),
                                                     head["collection_date"]),
                "report_date": head["report_date"], "patient": {"name": (head.get("patient") or {}).get("name", "")},
                "rows": rows}


schema_pages, schema_words = schema.pages, schema.words


def _local(url: str) -> bool:
    return make_url(url).host in ("127.0.0.1", "localhost", "::1")


def seed(engine: Engine, settings: Settings, *, n: int = 3, seed: int = 1, unknown_parent: bool = False) -> list[dict]:
    """`unknown_parent`: the stand-in reads no patient name, so a person must choose the parent (step 5 otherwise
    chooses it from the header)."""
    if not _local(settings.database_url):
        raise SystemExit("devseed only runs against a local database")
    rng, lab_tests = random.Random(seed), load_lab_tests()
    guard = SourceGuard(settings.qr_secret, {})
    truths: dict[uuid.UUID, dict] = {}
    out_dir = Path(settings.data_dir) / "seed"
    for i in range(n):
        spec = make_report(rng, lab_tests, "basic", PATIENTS[i % 2], n_rows=rng.randint(6, 12))
        pdf = render_pdf(spec, out_dir / f"{spec.report_id}.pdf", settings.qr_secret).read_bytes()
        result = ingest(engine, settings, guard, data=pdf, filename=f"{spec.report_id}.pdf", mime="application/pdf",
                        channel="seed", channel_message_id=None, family_phone=None, user_id=None)
        truths[result.document_id] = ground_truth(spec)
        if unknown_parent:
            truths[result.document_id]["patient"] = {"name": ""}
    client = GroundTruthClient(engine, truths)
    handlers = {
        "pages": lambda e, c: handle_pages(e, c, data_dir=settings.data_dir),
        "words": lambda e, c: handle_words(e, c, data_dir=settings.data_dir),
        "extract": lambda e, c: handle_extract(e, c, data_dir=settings.data_dir, client_factory=lambda _e: client),
        "route": lambda e, c: handle_route(e, c, data_dir=settings.data_dir),
    }
    while run_once(engine, "devseed", handlers=handlers, anchor=settings.data_dir / "audit_anchor"):
        pass
    with engine.connect() as c:
        return [{"document_id": str(d), "report_id": t["report_id"],
                 "report_values": c.execute(select(schema.report_values.c.id).join(schema.reports, schema.report_values.c.report_id == schema.reports.c.id)
                                    .where(schema.reports.c.document_id == d)).all().__len__()}
                for d, t in truths.items()]


def main(argv: list[str] | None = None) -> None:
    from careledger.db import make_engine, migrate
    from careledger.settings import load_settings
    from careledger.users import seed_users

    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=3)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--trusted-demo", action="store_true",
                    help="verify 3 reports so their layout is trusted, then add a 4th with auto-checked values")
    ap.add_argument("--grouping-demo", action="store_true",
                    help="a resent report, an amended report and a report sent as two files (step 5)")
    args = ap.parse_args(argv)
    settings = load_settings()
    migrate(settings.database_url)
    engine = make_engine(settings.database_url)
    seed_users(engine, settings.seed_password)
    if args.trusted_demo:
        print(seed_trusted_demo(engine, settings))
        return
    if args.grouping_demo:
        print(seed_grouping_demo(engine, settings))
        return
    for r in seed(engine, settings, n=args.n, seed=args.seed):
        print(r)



def seed_trusted_demo(engine: Engine, settings: Settings, *, user_name: str = "Viplav") -> dict:
    """Seed 3 reports and verify every value as `user_name` (the layout becomes trusted), then seed a 4th and
    assign its parent: its normal values are auto-checked, its abnormal ones wait for review."""
    from careledger import review

    with engine.connect() as c:
        user_id = c.execute(select(schema.users.c.id).where(schema.users.c.name == user_name)).scalar_one()
    first = seed(engine, settings, n=3, seed=11)
    for d in first:
        with engine.connect() as c:
            report_values = c.execute(select(schema.report_values.c.id, schema.report_values.c.version)
                              .join(schema.reports, schema.report_values.c.report_id == schema.reports.c.id)
                              .where(schema.reports.c.document_id == uuid.UUID(d["document_id"]),
                                     schema.report_values.c.status.in_(("needs_review", "auto_checked")))).all()
            report_id = c.execute(select(schema.reports.c.id).where(
                schema.reports.c.document_id == uuid.UUID(d["document_id"]))).scalar_one()
        review.assign_patient(engine, report_id, 1, user_id)
        for fid, version in report_values:
            review.verify(engine, fid, user_id, version=version)
    (fourth,) = seed(engine, settings, n=1, seed=12)
    with engine.connect() as c:
        report_id = c.execute(select(schema.reports.c.id).where(
            schema.reports.c.document_id == uuid.UUID(fourth["document_id"]))).scalar_one()
    review.assign_patient(engine, report_id, 1, user_id)
    with engine.connect() as c:
        trusted = bool(c.execute(select(schema.layouts.c.trusted)).scalar())
    return {"trusted": trusted, "document_id": fourth["document_id"]}


def seed_grouping_demo(engine: Engine, settings: Settings) -> dict:
    """Step 5 demo: a report, the same report sent again (resent: not shown twice), a corrected version with one value changed
    (an amendment), and a report sent as two files (a "same report?" question)."""
    import dataclasses

    from careledger.eval.grouping import Submitter, _bump

    if not _local(settings.database_url):
        raise SystemExit("devseed only runs against a local database")
    s = Submitter(engine, settings, seed=77, channel="seed")
    a = s.spec(0)
    original = s.send(a, ground_truth(a))
    again = dataclasses.replace(a, layout="dense")
    duplicate = s.send(again, ground_truth(again))
    row = a.rows[0]
    amended_spec = dataclasses.replace(a, report_id=a.report_id + "-R", layout="dense",
                                       rows=(dataclasses.replace(row, value_text=_bump(row.value_text)), *a.rows[1:]))
    amended = s.send(amended_spec, ground_truth(amended_spec))
    b = s.spec(1, n=12)
    part1, part2 = dataclasses.replace(b, rows=b.rows[:6]), dataclasses.replace(b, rows=b.rows[6:])
    s.send(part1, ground_truth(part1))
    second_part = s.send(part2, ground_truth(part2))
    return {"original": str(original), "duplicate": str(duplicate), "amended": str(amended),
            "second_part": str(second_part)}


if __name__ == "__main__":
    main()
