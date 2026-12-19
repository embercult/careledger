"""Eval cases: what goes in (a document), what should come out (ground-truth rows), and who it belongs to."""
from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from careledger.data import load_lab_tests
from careledger.generator import PATIENTS, ground_truth, make_report, render_pdf

LABELS = Path("data/eval/eka_labels.json")


@dataclass
class Case:
    name: str
    data: bytes
    mime: str
    truth_rows: list[dict]  # label, value (printed number text), unit, range, flag, lab_test_key (synthetic only), value_num
    patient_index: int
    capture: str  # digital | photo | text_pdf
    truth: dict = field(default_factory=dict)  # full generator truth (synthetic), for the ground-truth stand-in
    collection_date: date | None = None  # the printed collection date, when the labelled truth has one


def synthetic_cases(layouts: list[str], n: int, seed: int, secret: bytes, out_dir: Path = Path("var/eval/cases")) -> list[Case]:
    rng, lab_tests = random.Random(seed), load_lab_tests()
    cases = []
    for i in range(n):
        layout = layouts[i % len(layouts)]
        spec = make_report(rng, lab_tests, layout, PATIENTS[i % 2], n_rows=rng.randint(6, 18))
        pdf = render_pdf(spec, out_dir / f"{spec.report_id}.pdf", secret).read_bytes()
        truth = ground_truth(spec)
        rows = [{"label": r["label"], "value": r.get("number_text", r["value_text"]), "unit": r["unit"],
                 "range": r["range_text"], "flag": r["flag"], "lab_test_key": r["lab_test_key"], "value_num": r["value"]}
                for r in truth["rows"]]
        cases.append(Case(spec.report_id, pdf, "application/pdf", rows, i % 2, "text_pdf", truth,
                          datetime.strptime(spec.collection_date, "%d/%m/%Y").date()))
    return cases


def eka_cases(raw_dir: Path = Path("data/raw/eka"), limit: int | None = None) -> list[Case]:
    labels = [x for x in json.loads(LABELS.read_text(encoding="utf-8")) if x["usable"] and x["pii_ok"]]
    cases = []
    for x in labels[:limit]:
        rows = [{**r, "lab_test_key": None, "value_num": None} for r in x["rows"]]
        printed = x.get("collection_date")  # ISO, or "none printed" (left out of the date check)
        when = date.fromisoformat(printed) if printed and printed != "none printed" else None
        cases.append(Case(x["file"], (raw_dir / x["file"]).read_bytes(), "image/png", rows, 0, x["capture"],
                          collection_date=when))
    return cases
