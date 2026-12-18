"""Normalisation: printed label → lab_test (exact alias only) → verified LOINC; value type; unit → canonical unit.

Fuzzy label matches are only suggestions, recorded as `suggest:<key>` reasons and never used (design §7).
Units come from a hand-written table (data/units.csv); anything not in it fails the unit gate rather than being
guessed. Only LOINC codes marked verified are used.
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from difflib import get_close_matches
from pathlib import Path

from careledger.data import LabTest
from careledger.grounding import normalise_token

UNITS_CSV = Path(__file__).resolve().parents[1] / "data" / "units.csv"
QUALITATIVE = {"negative", "positive", "nil", "absent", "present", "trace", "normal", "reactive", "non reactive"}


@dataclass(frozen=True)
class Normalised:
    lab_test_key: str | None
    loinc: str | None
    value_type: str  # numeric | censored | qualitative | range | unknown
    value_num: float | None
    unit_canonical: str | None
    value_canonical: float | None
    reasons: list[str] = field(default_factory=list)


def _unit_key(u: str) -> str:
    return re.sub(r"\s+", "", (u or "").replace("μ", "µ").casefold())


def load_units(path: Path = UNITS_CSV) -> dict[tuple[str, str], tuple[float, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return {(r["lab_test_key"], _unit_key(r["unit_printed"])): (float(r["factor"]), r["canonical_unit"])
                for r in csv.DictReader(f)}


def _label_key(label: str) -> str:
    t = (label or "").splitlines()[0] if (label or "").strip() else ""
    return " ".join(t.replace("*", " ").rstrip(":").casefold().split())


def _value(value_raw: str) -> tuple[str, float | None]:
    v = (value_raw or "").strip()
    if v.casefold() in QUALITATIVE:
        return "qualitative", None
    token = normalise_token(v)
    if token.startswith(("<", ">")):
        return "censored", None
    try:
        return "numeric", float(token)
    except ValueError:
        return ("range" if re.match(r"^[0-9.,]+\s*[-–]\s*[0-9.,]+$", v) else "unknown"), None


def normalise(label_text: str, value_raw: str, unit_text: str | None, lab_tests: list[LabTest],
              units: dict[tuple[str, str], tuple[float, str]]) -> Normalised:
    reasons: list[str] = []
    key = _label_key(label_text)
    by_alias = {_label_key(alias): a for a in lab_tests for alias in (*a.aliases, a.display_name)}
    lab_test = by_alias.get(key)
    vtype, num = _value(value_raw)
    if lab_test is None:
        reasons.append("unknown_lab_test")
        reasons += [f"suggest:{by_alias[m].key}" for m in get_close_matches(key, list(by_alias), n=3, cutoff=0.6)]
        return Normalised(None, None, vtype, num, None, None, reasons)
    loinc = lab_test.loinc if lab_test.loinc_verified else None
    if loinc is None:
        reasons.append("loinc_unverified")
    conv = units.get((lab_test.key, _unit_key(unit_text or "")))
    if conv is not None and conv[1] != lab_test.unit:
        conv = None  # a unit of another kind for this lab_test (e.g. mg/dL for haemoglobin) is never valid
    if conv is None:
        reasons.append("unknown_unit")
        return Normalised(lab_test.key, loinc, vtype, num, None, None, reasons)
    factor, canonical = conv
    value_canonical = round(num * factor, 6) if num is not None else None
    return Normalised(lab_test.key, loinc, vtype, num, canonical, value_canonical, reasons)
