"""Scoring: what a user would be shown (auto-checked or verified values) against the labelled truth.

Terms are CONTEXT.md's: a critical error is a shown value whose number, unit, test, patient or collection date is
wrong, or which is not on the page; a silent error is a critical error in an auto-checked value; a range error (a
wrong printed range or lab flag) is counted apart."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np

from careledger.grounding import normalise_token

SHOWN = ("auto_checked", "verified")


@dataclass
class ValueOutcome:
    doc_id: str
    routed_status: str  # after routing, before the simulated caregiver
    final_status: str  # after the simulated caregiver
    matched: bool  # extracted value corresponds to a ground-truth row
    value_ok: bool  # model read's value (before review) equals the truth
    shown: bool  # final status is auto_checked or verified
    critical: bool  # shown, and its value/unit/lab_test is wrong or it is not a real row
    table_read: str  # pass | fail | n/a
    image_page: bool
    detail: str = ""
    truth_row: int | None = None  # index of the labelled-truth row it was matched to
    range_error: bool = False  # shown, and its printed range or lab flag differs from the page


@dataclass
class DocOutcome:
    doc_id: str
    slice: str
    capture: str
    truth_rows: int
    report_values: list[ValueOutcome] = field(default_factory=list)
    llm_calls: int = 0
    latency_s: float = 0.0


def norm_label(s: str | None) -> str:
    return " ".join(re.sub(r"[^\w%/.]+", " ", (s or "").casefold()).split())


_GLYPHS = str.maketrans({"\u03bc": "u", "\u00b5": "u", "\u00b3": "3", "\u00b2": "2"})


def same_unit(a: str | None, b: str | None) -> bool:
    """Same printed unit, ignoring case, spacing and glyph variants (μ/µ, ³). 'IU/I' vs 'IU/l' stays different
    (casefold keeps I and l apart): that is a misread letter, which the caregiver is expected to fix."""
    def key(u: str | None) -> str:
        return "".join((u or "").translate(_GLYPHS).split()).replace("^", "").casefold()
    return key(a) == key(b)


def same_value(a: str | None, b: str | None) -> bool:
    x, y = normalise_token(a or ""), normalise_token(b or "")
    if x == y:
        return True
    try:
        return abs(float(x) - float(y)) <= 1e-9 + 1e-6 * abs(float(y))
    except ValueError:
        return False


_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def _range_key(s: str | None) -> tuple | None:
    """'12.0 - 15.5' = '12.0-15.5' = '12.0 to 15.5' = '12 – 15.50'; '<200' = '< 200'. None when nothing is printed."""
    t = (s or "").strip().casefold().replace(" to ", "-").replace("–", "-").replace("—", "-")
    t = re.sub(r"(?<=\d),(?=\d)", "", t)  # 1,50,000 is one number
    if not t:
        return None
    op = next((o for o in ("<=", ">=", "<", ">") if t.startswith(o)), "")
    return op, tuple(float(n) for n in _NUMBER.findall(t))


def _flag_class(flag: str | None, value: str | None, rng: str | None) -> str:
    f = (flag or "").strip().upper()
    if f in ("H", "HI", "HIGH", "↑"):
        return "high"
    if f in ("L", "LO", "LOW", "↓"):
        return "low"
    if f == "*":  # a bare star: high or low by where the value sits against the printed range
        key = _range_key(rng)
        try:
            v = float(normalise_token((value or "").replace(",", "")))
        except ValueError:
            return "flagged"
        nums = key[1] if key else ()
        if key and key[0] in ("", "<", "<=") and nums and v > nums[-1]:
            return "high"
        if key and nums and v < nums[0] and key[0] in ("", ">", ">="):
            return "low"
        return "flagged"
    return "none"


def range_error(shown_range: str | None, shown_flag: str | None, truth_range: str | None, truth_flag: str | None, *,
                value: str | None) -> bool:
    """A range error: the printed range differs (compared as numbers), or the lab flag does (as high / low / none).
    A value outside its range with no flag printed is not one: the flag must match the page, not the arithmetic."""
    truth_key = _range_key(truth_range)
    if truth_key is not None and _range_key(shown_range) != truth_key:
        return True
    return _flag_class(shown_flag, value, shown_range or truth_range) != _flag_class(truth_flag, value, truth_range)


def summarise(docs: list[DocOutcome]) -> dict:
    report_values = [f for d in docs for f in d.report_values]
    shown = [f for f in report_values if f.shown]
    extracted = len(report_values)
    # A truth row counts once however many times it was extracted: a duplicate is an extra, not a hit.
    tp = len({(f.doc_id, f.truth_row) for f in report_values if f.matched and f.value_ok and f.truth_row is not None})
    truth = sum(d.truth_rows for d in docs)
    text_values = [f for f in report_values if not f.image_page]
    return {
        "documents": len(docs), "extracted": extracted, "truth_rows": truth, "shown": len(shown),
        "critical_errors": sum(1 for f in shown if f.critical),
        "review_rate": (sum(1 for f in report_values if f.routed_status == "needs_review") / extracted) if extracted else 0.0,
        "auto_share": (sum(1 for f in report_values if f.routed_status == "auto_checked") / extracted) if extracted else 0.0,
        "auto_checked": sum(1 for f in report_values if f.routed_status == "auto_checked"),
        "auto_critical": sum(1 for f in shown if f.critical and f.routed_status == "auto_checked"),
        "auto_docs": sum(1 for d in docs if any(f.routed_status == "auto_checked" for f in d.report_values)),
        "auto_error_docs": sum(1 for d in docs if any(f.critical and f.routed_status == "auto_checked" for f in d.report_values)),
        "reviewed_shown": sum(1 for f in shown if f.routed_status != "auto_checked"),
        "reviewed_critical": sum(1 for f in shown if f.critical and f.routed_status != "auto_checked"),
        "range_errors": sum(1 for f in shown if f.range_error),
        # matched a real row yet rejected in review: a repeated row (S.I. line, older column) of a row already shown
        "repeated_rows_rejected": sum(1 for f in report_values if f.final_status == "rejected" and f.matched),
        "precision": (tp / extracted) if extracted else 0.0,
        "recall": (tp / truth) if truth else 0.0,
        "ab_agreement": (sum(1 for f in text_values if f.table_read == "pass") / len(text_values)) if text_values else None,
        "llm_calls": sum(d.llm_calls for d in docs),
        "latency_s": sum(d.latency_s for d in docs),
    }


def f1(p: float, r: float) -> float:
    return 2 * p * r / (p + r) if p + r else 0.0


def bootstrap_ci(docs: list[DocOutcome], n: int = 2000, seed: int = 0) -> tuple[float, float]:
    """95 % interval for the critical-error rate among shown values, resampling whole documents (values of one
    report are correlated)."""
    per_doc = np.array([[sum(1 for f in d.report_values if f.shown and f.critical), sum(1 for f in d.report_values if f.shown)]
                        for d in docs], dtype=float)
    if len(per_doc) == 0 or per_doc[:, 1].sum() == 0:
        return 0.0, 0.0
    rng = np.random.default_rng(seed)
    rates = []
    for _ in range(n):
        sample = per_doc[rng.integers(0, len(per_doc), len(per_doc))]
        shown = sample[:, 1].sum()
        rates.append(sample[:, 0].sum() / shown if shown else 0.0)
    return float(np.percentile(rates, 2.5)), float(np.percentile(rates, 97.5))
