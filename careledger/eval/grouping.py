"""Step 5 grouping check (no quota: ground-truth model read). A fixed synthetic set of the ways families send
reports, and what the group step made of each:
- split: two reports in one PDF -> two reports, each with its own parent;
- duplicate: the same report sent again as a different file -> suppressed and linked;
- amendment: the same report with one value changed -> linked, the changed value held for review;
- two-part: one report sent as two files -> "same report?" asked;
- unknown parent: a name that is none of the parents -> the parent question stays.
The one number that must be zero: a report assigned to the wrong parent.
"""
from __future__ import annotations

import dataclasses
import random
from pathlib import Path

from sqlalchemy import text

from careledger.data import load_lab_tests
from careledger.devseed import GroundTruthClient
from careledger.generator import (
    PATIENTS,
    ground_truth,
    ground_truth_multi,
    make_report,
    render_pdf,
)
from careledger.intake import ingest
from careledger.pipeline.extract import handle_extract
from careledger.pipeline.pages import handle_pages
from careledger.pipeline.words import handle_words
from careledger.route import handle_route
from careledger.runner.worker import run_once
from careledger.sources.guard import SourceGuard


class Submitter:
    """Sends synthetic files through the real pipeline with the ground-truth model read (no quota)."""

    def __init__(self, engine, settings, *, seed: int, family_phone: str):
        self.engine, self.settings, self.seed, self.family_phone = engine, settings, seed, family_phone
        self.lab_tests = load_lab_tests()
        self.guard = SourceGuard(settings.qr_secret, {})
        self.out_dir = Path(settings.data_dir) / "grouping"
        self.truths: dict = {}
        client = GroundTruthClient(engine, self.truths)
        self.handlers = {
            "pages": lambda e, c: handle_pages(e, c, data_dir=settings.data_dir),
            "words": lambda e, c: handle_words(e, c, data_dir=settings.data_dir),
            "extract": lambda e, c: handle_extract(e, c, data_dir=settings.data_dir, client_factory=lambda _e: client),
            "route": lambda e, c: handle_route(e, c)}
        self.counter = 0

    def spec(self, patient: int, n: int = 6):
        self.counter += 1
        return make_report(random.Random(self.seed * 1000 + self.counter), self.lab_tests, "basic", PATIENTS[patient],
                           n_rows=n)

    def send(self, spec_or_specs, truth):
        self.counter += 1
        pdf = render_pdf(spec_or_specs, self.out_dir / f"g{self.seed}_{self.counter}.pdf",
                         self.settings.qr_secret).read_bytes()
        doc = ingest(self.engine, self.settings, self.guard, data=pdf, filename=f"g{self.counter}.pdf",
                     mime="application/pdf", channel="upload", channel_message_id=None, family_phone=self.family_phone,
                     user_id=None).document_id
        self.truths[doc] = truth
        while run_once(self.engine, self.family_phone, handlers=self.handlers):
            pass
        return doc


def run_grouping(engine, settings, *, n_per_case: int = 5, seed: int = 0) -> dict:
    s = Submitter(engine, settings, seed=seed, family_phone="eval-grouping")
    expected: dict = {}  # document id -> expected parent names of its reports, in page order (None = must ask)

    def spec(patient, n=6):
        return s.spec(patient, n)

    def send(spec_or_specs, truth, parents):
        doc = s.send(spec_or_specs, truth)
        expected[doc] = parents
        return doc

    def reports(doc):
        with engine.connect() as c:
            return c.execute(text("""SELECT r.*, p.display_name AS parent,
                    (SELECT array_agg(pg.page_no ORDER BY pg.page_no) FROM report_pages rp JOIN pages pg
                     ON pg.id = rp.page_id WHERE rp.report_id = r.id) AS page_nos
                    FROM reports r LEFT JOIN patients p ON p.id = r.patient_id WHERE r.document_id = :d
                    ORDER BY page_nos"""), {"d": doc}).all()

    res = {k: 0 for k in ("split_ok", "split_total", "duplicates_suppressed", "duplicates_total", "amendments_linked",
                          "amendments_total", "same_report_asked", "same_report_total", "unknown_parent_asked",
                          "unknown_parent_total")}
    for i in range(n_per_case):
        a, b = spec(i % 2), spec((i + 1) % 2)
        doc = send([a, b], ground_truth_multi([a, b]), [a.patient.name, b.patient.name])
        reps = reports(doc)
        res["split_total"] += 1
        res["split_ok"] += [x.page_nos for x in reps] == [[1], [2]]

        c = spec(i % 2)
        orig = send(c, ground_truth(c), [c.patient.name])
        again = dataclasses.replace(c, layout="dense")
        dup = send(again, ground_truth(again), [c.patient.name])
        res["duplicates_total"] += 1
        res["duplicates_suppressed"] += reports(dup)[0].duplicate_of == reports(orig)[0].id

        d = spec(i % 2)
        row = d.rows[0]
        changed = dataclasses.replace(row, value_text=_bump(row.value_text))
        amended = dataclasses.replace(d, layout="dense", rows=(changed, *d.rows[1:]))
        first = send(d, ground_truth(d), [d.patient.name])
        second = send(amended, ground_truth(amended), [d.patient.name])
        res["amendments_total"] += 1
        res["amendments_linked"] += reports(second)[0].amends == reports(first)[0].id

        e = spec(i % 2, n=12)
        p1, p2 = dataclasses.replace(e, rows=e.rows[:6]), dataclasses.replace(e, rows=e.rows[6:])
        send(p1, ground_truth(p1), [e.patient.name])
        part2 = send(p2, ground_truth(p2), [e.patient.name])
        with engine.connect() as conn:
            asked = conn.execute(text("SELECT count(*) FROM review_queue WHERE kind = 'grouping' AND report_id = :r"),
                                 {"r": reports(part2)[0].id}).scalar()
        res["same_report_total"] += 1
        res["same_report_asked"] += asked == 1

        f = spec(i % 2)
        t = ground_truth(f)
        t["patient"] = {"name": "Anita Rao"}  # read as a name that is not one of the parents
        unknown = send(f, t, [None])
        res["unknown_parent_total"] += 1
        res["unknown_parent_asked"] += reports(unknown)[0].patient_id is None

    wrong = assigned = asked = 0
    for doc, parents in expected.items():
        for rep, want in zip(reports(doc), parents):
            if rep.parent is None:
                asked += 1
            elif rep.parent != want:
                wrong += 1
            else:
                assigned += 1
    return {**res, "wrong_patient": wrong, "auto_assigned": assigned, "parent_asked": asked}


def _bump(value_text: str) -> str:
    """The same printed value, one unit higher in its last digit (keeps the decimals)."""
    digits = value_text.replace(",", "")
    if "." in digits:
        whole, frac = digits.split(".")
        n = int(whole + frac) + 1
        s = str(n).rjust(len(frac) + 1, "0")
        return f"{s[:-len(frac)]}.{s[-len(frac):]}"
    return str(int(digits) + 1)


def render_grouping(res: dict) -> str:
    rows = [("Two reports in one PDF split correctly", res["split_ok"], res["split_total"]),
            ("Same report sent again: suppressed and linked", res["duplicates_suppressed"], res["duplicates_total"]),
            ("One value changed: linked as an amendment", res["amendments_linked"], res["amendments_total"]),
            ("One report in two files: 'same report?' asked", res["same_report_asked"], res["same_report_total"]),
            ("Name that is no parent: the parent question stays", res["unknown_parent_asked"], res["unknown_parent_total"])]
    lines = ["", "## Grouping (step 5; ground-truth model read, no quota)", "", "| Case | Handled | Of |", "|---|---|---|"]
    lines += [f"| {name} | {ok} | {n} |" for name, ok, n in rows]
    lines += ["", (f"Parents chosen from the header: {res['auto_assigned']} right, **{res['wrong_patient']} wrong**, "
                   f"{res['parent_asked']} left to a person.")]
    return "\n".join(lines) + "\n"
