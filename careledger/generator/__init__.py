"""Synthetic lab reports: fictional lab, fictional patients, values drawn from data/lab_tests.csv,
a SYNTHETIC watermark and a signed QR on every page (design §3, decisions 014, 018, 033)."""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import date, timedelta

from careledger.data import LabTest
from careledger.generator.render import render_pdf  # noqa: F401  (re-export)

LAB_NAME = "CareLedger Test Laboratory — SYNTHETIC"


@dataclass(frozen=True)
class Patient:
    name: str
    sex: str
    age: int


PATIENTS = (Patient("Sushila Devi", "F", 68), Patient("Ramesh Kumar", "M", 72))


@dataclass(frozen=True)
class RowSpec:
    lab_test_key: str
    label: str
    value: float
    value_text: str
    unit: str
    range_text: str
    flag: str


@dataclass(frozen=True)
class ReportSpec:
    report_id: str
    layout: str
    patient: Patient
    collection_date: str
    report_date: str
    rows: tuple[RowSpec, ...] = field(default_factory=tuple)


def indian_grouping(n: int) -> str:
    """1234567 -> '12,34,567' (lakh/crore grouping, as Indian labs print counts)."""
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups + [tail])


def format_value(value: float, decimals: int) -> str:
    if decimals == 0:
        return indian_grouping(int(round(value)))
    return f"{value:.{decimals}f}"


def range_text(a: LabTest) -> str:
    fmt = lambda v: format_value(v, a.decimals if a.decimals else 0)  # noqa: E731
    if a.ref_low is not None and a.ref_high is not None:
        return f"{fmt(a.ref_low)} - {fmt(a.ref_high)}"
    if a.ref_high is not None:
        return f"< {fmt(a.ref_high)}"
    if a.ref_low is not None:
        return f"> {fmt(a.ref_low)}"
    return ""


def flag_for(a: LabTest, value: float) -> str:
    if a.ref_low is not None and value < a.ref_low:
        return "L"
    if a.ref_high is not None and value > a.ref_high:
        return "H"
    return ""


def make_report(rng: random.Random, lab_tests: list[LabTest], layout: str, patient: Patient,
                n_rows: int | None = None) -> ReportSpec:
    n = n_rows if n_rows is not None else rng.randint(min(6, len(lab_tests)), len(lab_tests))
    chosen = rng.sample(lab_tests, n)
    rows = []
    for a in chosen:
        raw = rng.uniform(a.sample_low, a.sample_high)
        value = round(raw, a.decimals) if a.decimals else float(round(raw))
        rows.append(RowSpec(a.key, rng.choice(a.aliases), value, format_value(value, a.decimals), a.unit,
                            range_text(a), flag_for(a, value)))
    collected = date(2025, 1, 1) + timedelta(days=rng.randrange(700))
    return ReportSpec(report_id=f"SYN-{rng.getrandbits(48):012x}", layout=layout, patient=patient,
                      collection_date=collected.strftime("%d/%m/%Y"),
                      report_date=(collected + timedelta(days=1)).strftime("%d/%m/%Y"), rows=tuple(rows))


def ground_truth(spec: ReportSpec) -> dict:
    from careledger.generator.layouts import LAYOUTS

    if spec.layout.startswith("heldout_"):
        from careledger.generator import heldout

        return {"report_id": spec.report_id, "layout": spec.layout, "lab_name": heldout.LAB_NAMES[spec.layout],
                "patient": {"name": spec.patient.name, "sex": spec.patient.sex, "age": spec.patient.age},
                "collection_date": spec.collection_date, "report_date": spec.report_date,
                "rows": [{**r, "page_no": 1} for r in heldout.printed_rows(spec)]}

    per_page = LAYOUTS[spec.layout].rows_per_page
    return {
        "report_id": spec.report_id, "layout": spec.layout, "lab_name": LAB_NAME,
        "patient": {"name": spec.patient.name, "sex": spec.patient.sex, "age": spec.patient.age},
        "collection_date": spec.collection_date, "report_date": spec.report_date,
        "rows": [{"lab_test_key": r.lab_test_key, "label": r.label, "value_text": r.value_text, "value": r.value,
                  "unit": r.unit, "range_text": r.range_text, "flag": r.flag, "page_no": i // per_page + 1}
                 for i, r in enumerate(spec.rows)],
    }


def ground_truth_multi(specs: list[ReportSpec]) -> dict:
    """Ground truth for several reports rendered into one file: rows carry the file's page numbers, and each page
    carries its own header (lab, dates, patient) and the report it belongs to."""
    out = {"reports": [], "rows": [], "page_headers": {}}
    offset = 0
    for s in specs:
        t = ground_truth(s)
        pages = max((r["page_no"] for r in t["rows"]), default=1)
        for r in t["rows"]:
            out["rows"].append({**r, "page_no": r["page_no"] + offset, "report_id": s.report_id})
        for p in range(1, pages + 1):
            out["page_headers"][offset + p] = {"lab_name": t["lab_name"], "collection_date": t["collection_date"],
                                               "report_date": t["report_date"], "patient": t["patient"],
                                               "report_id": s.report_id}
        out["reports"].append(t)
        offset += pages
    first = out["reports"][0]
    return {**out, "lab_name": first["lab_name"], "collection_date": first["collection_date"],
            "report_date": first["report_date"], "patient": first["patient"], "report_id": first["report_id"]}
