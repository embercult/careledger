"""Validators (design §5 step 8): plausibility, the printed flag against the printed range, dates."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from careledger.data import LabTest
from careledger.normalise import Normalised

_NUM = r"([0-9][0-9,]*(?:\.[0-9]+)?)"


@dataclass(frozen=True)
class Check:
    result: str  # pass | fail | n/a
    detail: str = ""

    def as_gate(self) -> dict:
        return {"result": self.result, "detail": self.detail}


def _f(s: str) -> float:
    return float(s.replace(",", ""))


def parse_range(text: str | None) -> tuple[float | None, float | None] | None:
    t = (text or "").strip()
    if m := re.fullmatch(rf"{_NUM}\s*[-–]\s*{_NUM}", t):
        return _f(m.group(1)), _f(m.group(2))
    if m := re.fullmatch(rf"<=?\s*{_NUM}", t):
        return None, _f(m.group(1))
    if m := re.fullmatch(rf">=?\s*{_NUM}", t):
        return _f(m.group(1)), None
    return None


def _outside(value: float, rng: tuple[float | None, float | None]) -> str:
    low, high = rng
    if low is not None and value < low:
        return "L"
    if high is not None and value > high:
        return "H"
    return ""


def plausible(n: Normalised, lab_test: LabTest | None) -> Check:
    if n.value_canonical is None or lab_test is None:
        return Check("n/a", "not a number in a known unit")
    lo, hi = lab_test.plausible_low, lab_test.plausible_high
    if (lo is not None and n.value_canonical < lo) or (hi is not None and n.value_canonical > hi):
        return Check("fail", f"{n.value_canonical} {n.unit_canonical} is outside {lo}–{hi}: probably a misread")
    return Check("pass")


def flag_consistent(value: float | None, flag_raw: str | None, range_raw: str | None) -> Check:
    rng = parse_range(range_raw)
    if value is None or rng is None:
        return Check("n/a", "no numeric value or printed range")
    expected = _outside(value, rng)
    printed = (flag_raw or "").strip().upper()[:1]
    printed = printed if printed in ("H", "L") else ""
    if expected == printed:
        return Check("pass")
    if expected and not printed:
        return Check("fail", f"unflagged abnormal: {value} is outside {range_raw}")
    return Check("fail", f"printed flag '{flag_raw}' but {value} against {range_raw} gives '{expected or 'normal'}'")


def abnormal(value: float | None, range_raw: str | None, flag_raw: str | None) -> bool:
    if (flag_raw or "").strip():
        return True
    rng = parse_range(range_raw)
    return value is not None and rng is not None and bool(_outside(value, rng))


def date_ok(collection: date | None, report: date | None, today: date | None = None) -> Check:
    today = today or date.today()
    if collection is None:
        return Check("fail", "no collection date")
    if collection.year < 1990 or collection > today:
        return Check("fail", f"collection date {collection} is not plausible")
    if report is not None and report < collection:
        return Check("fail", "report date is before collection date")
    return Check("pass")
