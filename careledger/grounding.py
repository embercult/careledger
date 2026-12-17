"""Grounding: is each value the model extracted really printed on the page, in that row? (design §7, 030, 038, 041)

Numbers are compared exactly after normalisation, never fuzzily. Labels may differ slightly.

Same-row on photos (decision 048): a photo's tilt changes smoothly down the page (curl, perspective), and
OCR detection boxes under-report tilts of ~1° (eka_002: many boxes say 0° where the row rises 1.1°). So each
row is compared along the slope of its nearest *neighbouring* rows (leave-one-out): a curled page's rows stay
in line, a wrong citation cannot justify itself, and a value taken from the next row is still a full row off.
With fewer than two neighbours, the OCR line angle is the fallback. Text-layer pages compare flat.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from statistics import median

from careledger.words import Word

LABEL_SIMILARITY = 0.8
ROW_OVERLAP = 0.5
_NUMBER = re.compile(r"^([<>]=?)?\s*(-?[0-9][0-9,]*(?:\.[0-9]+)?)")  # ASCII digits only
_MORE_NUMBER = re.compile(r"^\s*[-\u2013\u2212/.]?\s*[0-9]")  # a range, date or version continues the token


def _clean(s: str) -> str:
    return s.strip().replace("\u2212", "-").replace("μ", "µ")


def normalise_token(s: str) -> str:
    """'1,50,000'->'150000', '13.5g/dL'->'13.5', '12.5 H'->'12.5', '<0.01'->'<0.01'; ranges and dates
    ('4.5-11.0', '12/08/2026') and anything that is not a number stay whole, casefolded."""
    t = _clean(s)
    m = _NUMBER.match(t)
    if not m or _MORE_NUMBER.match(t[m.end():]):
        return t.casefold()
    return (m.group(1) or "") + m.group(2).replace(",", "")


def split_value(token: str) -> tuple[str, str]:
    """('13.5g/dL') -> ('13.5', 'g/dL'); a non-number -> ('', token)."""
    t = _clean(token)
    m = _NUMBER.match(t)
    if not m or _MORE_NUMBER.match(t[m.end():]):
        return "", t
    return t[:m.end()].strip(), t[m.end():].strip()


@dataclass
class RowCheck:
    label_ok: bool
    value_ok: bool
    unit_ok: bool
    same_row: bool
    label_text: str | None
    unit_text: str | None
    reasons: list[str] = field(default_factory=list)

    @property
    def grounded(self) -> bool:
        return self.label_ok and self.value_ok and self.same_row


def _cited(ids, words: dict[str, Word]) -> list[Word] | None:
    ids = list(ids or [])
    found = [words.get(i) for i in ids]
    return None if (not ids or any(w is None for w in found)) else found


def _text(ws: list[Word]) -> str:
    return " ".join(w.text for w in ws)


def line_angle(anchor: Word, words: dict[str, Word]) -> float:
    """Median OCR angle of the words whose centre lies inside the anchor's height band (its own line)."""
    near = [w.angle for w in words.values() if anchor.y0 <= w.cy <= anchor.y1]
    return median(near) if near else anchor.angle


MIN_NEIGHBOURS = 2
NEIGHBOURS = 4
MAX_SLOPE_DEG = 3.0


def _own_slope(row: dict, words: dict[str, Word]) -> tuple[float, float] | None:
    """(label centre y, slope in degrees from the label to the right-most cited value/unit word)."""
    label = _cited(row.get("label_ids"), words)
    far = [w for k in ("value_ids", "unit_ids") for w in (_cited(row.get(k), words) or [])]
    if not label or not far:
        return None
    a, b = label[0], max(far, key=lambda w: w.cx)
    if b.cx - a.cx < 50:
        return None
    return a.cy, math.degrees(math.atan2(b.cy - a.cy, b.cx - a.cx))


def row_slopes(rows: list[dict], words: dict[str, Word]) -> list[float | None]:
    """For each row, the median slope of its NEIGHBOURS nearest rows (by label height), excluding itself;
    None when fewer than MIN_NEIGHBOURS rows are usable. Clamped to ±MAX_SLOPE_DEG."""
    own = [_own_slope(r, words) for r in rows]
    out: list[float | None] = []
    for i, mine in enumerate(own):
        others = [(o[0], o[1]) for j, o in enumerate(own) if j != i and o is not None]
        if mine is None:
            label = _cited(rows[i].get("label_ids"), words)
            y = label[0].cy if label else None
        else:
            y = mine[0]
        if y is None or len(others) < MIN_NEIGHBOURS:
            out.append(None)
            continue
        nearest = sorted(others, key=lambda o: abs(o[0] - y))[:NEIGHBOURS]
        out.append(max(-MAX_SLOPE_DEG, min(MAX_SLOPE_DEG, _slope_at(nearest, y))))
    return out


def _slope_at(points: list[tuple[float, float]], y: float) -> float:
    """Slope at height y from neighbours' (y, slope): a straight-line fit when they spread over height (so a
    top or bottom row, whose neighbours all lie on one side, gets the trend rather than their median)."""
    if len(points) < 3:
        return median(s for _, s in points)
    ys, ss = [p[0] for p in points], [p[1] for p in points]
    my, ms = sum(ys) / len(ys), sum(ss) / len(ss)
    var = sum((v - my) ** 2 for v in ys)
    if var == 0:
        return ms
    k = sum((v - my) * (t - ms) for v, t in zip(ys, ss)) / var
    return ms + k * (y - my)


def _overlap_along(anchor: Word, w: Word, angle_deg: float) -> float:
    shift = math.tan(math.radians(angle_deg)) * (w.cx - anchor.cx)  # where the anchor's line is at w's x
    top, bottom = w.y0 - shift, w.y1 - shift
    overlap = min(anchor.y1, bottom) - max(anchor.y0, top)
    smaller = min(anchor.y1 - anchor.y0, w.y1 - w.y0)
    return max(0.0, overlap) / smaller if smaller > 0 else 0.0


def check_row(row: dict, words: dict[str, Word], *, image_page: bool, slope: float | None = None) -> RowCheck:
    """`slope` (degrees) comes from row_slopes() for photo pages; without it, the OCR line angle is used."""
    reasons: list[str] = []
    label = _cited(row.get("label_ids"), words)
    value = _cited(row.get("value_ids"), words)
    unit_ids = row.get("unit_ids") or []
    unit = _cited(unit_ids, words) if unit_ids else []
    if label is None or value is None or unit is None:
        reasons.append("missing_id")
        return RowCheck(False, False, False, False, _text(label) if label else None,
                        _text(unit) if unit else None, reasons)

    label_text, label_raw = _text(label), (row.get("label_raw") or "")
    label_ok = (SequenceMatcher(None, label_text.casefold(), label_raw.casefold()).ratio() >= LABEL_SIMILARITY
                or (len(label_text) >= 3 and label_text.casefold() in label_raw.casefold()))
    value_ok = normalise_token(_text(value)) == normalise_token(row.get("value_raw") or "")

    unit_raw = (row.get("unit_raw") or "").strip()
    if unit:
        unit_text = _text(unit)
        unit_ok = unit_text.casefold() == unit_raw.casefold()
    else:
        unit_text = split_value(_text(value))[1] or None  # glued into the value, e.g. 13.5g/dL
        unit_ok = not unit_raw or (unit_text or "").casefold() == unit_raw.casefold()

    anchor = label[0]
    angle = (slope if slope is not None else line_angle(anchor, words)) if image_page else 0.0
    same_row = all(_overlap_along(anchor, w, angle) >= ROW_OVERLAP for w in [*value, *unit])

    if not label_ok:
        reasons.append("label_mismatch")
    if not value_ok:
        reasons.append("value_mismatch")
    if not unit_ok:
        reasons.append("unit_mismatch")
    if not same_row:
        reasons.append("not_same_row")
    return RowCheck(label_ok, value_ok, unit_ok, same_row, label_text, unit_text, reasons)
