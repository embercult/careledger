"""Spike: check that each value the model extracted is really printed on the page, in the right row.

Numbers are compared exactly after normalisation (never fuzzily: "1.0" vs "10" must fail).
Labels may differ slightly (OCR noise, wrapped names), so they use a similarity threshold.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from statistics import median

from spike.words import Word

_NUMBER = re.compile(r"^([<>]=?)?\s*(-?\d[\d,]*(?:\.\d+)?)")
# After the number only a unit or flag may follow; another number (range "4.5-11.0", date "12/08", "12.5.3")
# means the token is not this value.
_MORE_NUMBER = re.compile(r"^\s*[-\u2013\u2212/.]?\s*\d")
LABEL_SIMILARITY = 0.8
ROW_OVERLAP = 0.5
MIN_SKEW_ROWS = 3  # fewer rows and the median is just the rows' own (possibly wrong) slope
MAX_SKEW = 0.035  # ~2 degrees; a one-row-off citation needs a far steeper slope (~150 px over ~2500 px)


def normalise_token(s: str) -> str:
    """'1,50,000'->'150000', '13.5g/dL'->'13.5', '12.5 H'->'12.5', '<0.01'->'<0.01', words -> casefold."""
    t = s.strip().replace("−", "-").replace("μ", "µ")
    m = _NUMBER.match(t)
    if not m:
        return t.casefold()
    if _MORE_NUMBER.match(t[m.end():]):
        return t.casefold()
    comparator, number = m.group(1) or "", m.group(2).replace(",", "")
    return comparator + number


@dataclass
class RowResult:
    label_ok: bool
    value_ok: bool
    unit_ok: bool
    same_row: bool

    @property
    def grounded(self) -> bool:
        return self.label_ok and self.value_ok and self.same_row


def _cited(ids: list[str], words_by_id: dict[str, Word]) -> list[Word] | None:
    found = [words_by_id.get(i) for i in ids]
    return None if (not ids or any(w is None for w in found)) else found  # type: ignore[return-value]


def _text(words: list[Word]) -> str:
    return " ".join(w.text for w in words)


def _vertical_overlap(a: Word, b: Word, skew: float = 0.0) -> float:
    """Overlap of b with a, after moving b back onto a's row along the page tilt (dy = skew * dx)."""
    shift = skew * (b.x0 - a.x0)
    overlap = min(a.y1, b.y1 - shift) - max(a.y0, b.y0 - shift)
    smaller = min(a.y1 - a.y0, b.y1 - b.y0)
    return max(0.0, overlap) / smaller if smaller > 0 else 0.0


def estimate_skew(rows: list[dict], words_by_id: dict[str, Word]) -> float:
    """Page tilt as the median label-to-furthest-cited-word slope over all rows, clamped to +-MAX_SKEW.

    The median tolerates a minority of wrong citations; the clamp stops a wrong majority from bending
    rows far enough to make a next-row citation look aligned. A production pipeline should deskew from
    the OCR line angles instead (no dependence on the model's citations).
    """
    slopes = []
    for row in rows:
        label = _cited(row.get("label_ids") or [], words_by_id)
        others = [w for k in ("value_ids", "unit_ids")  # ranges can span lines
                  for w in (_cited(row.get(k) or [], words_by_id) or [])]
        if not label or not others:
            continue
        far = max(others, key=lambda w: w.x0)
        dx = far.x0 - label[0].x0
        if dx > 0:
            slopes.append(((far.y0 + far.y1) - (label[0].y0 + label[0].y1)) / 2 / dx)
    if len(slopes) < MIN_SKEW_ROWS:
        return 0.0
    return max(-MAX_SKEW, min(MAX_SKEW, median(slopes)))


def check_row(row: dict, words_by_id: dict[str, Word], skew: float = 0.0) -> RowResult:
    label = _cited(row.get("label_ids") or [], words_by_id)
    value = _cited(row.get("value_ids") or [], words_by_id)
    unit_ids = row.get("unit_ids") or []
    unit = _cited(unit_ids, words_by_id) if unit_ids else []

    label_ok = label is not None and SequenceMatcher(
        None, _text(label).casefold(), (row.get("label_raw") or "").casefold()).ratio() >= LABEL_SIMILARITY
    value_ok = value is not None and normalise_token(_text(value)) == normalise_token(row.get("value_raw") or "")
    unit_raw = (row.get("unit_raw") or "").strip()
    if unit is None:
        unit_ok = False
    elif not unit:
        unit_ok = True  # no unit cited (e.g. glued into the value, or none printed)
    else:
        unit_ok = unit_raw.casefold() in _text(unit).casefold()

    anchors = [ws[0] for ws in (label, value, unit) if ws]
    same_row = (label is not None and value is not None
                and all(_vertical_overlap(anchors[0], w, skew) >= ROW_OVERLAP for w in anchors[1:]))
    return RowResult(label_ok, value_ok, unit_ok, same_row)


def summarise(rows: list[RowResult]) -> dict:
    n = len(rows)
    rate = (lambda k: round(sum(1 for r in rows if k(r)) / n, 4)) if n else (lambda k: 0.0)
    return {
        "rows": n,
        "grounded_rate": rate(lambda r: r.grounded),
        "value_ok_rate": rate(lambda r: r.value_ok),
        "same_row_rate": rate(lambda r: r.same_row),
    }
