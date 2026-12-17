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
# What may follow a number for it to still be a plain value: nothing, a unit, a flag. Another number joined by
# punctuation (4.5-11.0, 12/08, 12:30, 1:80, 4.5±0.2, 4.5x10^3, 1.2e5, 4.5 to 11.0) or a trailing '+' (3+, a
# dipstick grade) means the token is something else.
_MORE_NUMBER = re.compile(r"^(?:\s*[-\u2010-\u2015\u2212/.:~±x×*^eE]\s*[0-9]|\s*to\s+[0-9]|\s*\+)", re.IGNORECASE)
_RANGE_JOINERS = {"-", "\u2013", "\u2014", "\u2212", "~", "to", "±"}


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


def _label_ok(cited: str, claimed: str) -> bool:
    """Similar enough, or the cited words cover most of the model's label (its first line; models append
    'Method: ...' lines). A generic word like 'Count' must not stand for 'WBC Count'."""
    if SequenceMatcher(None, cited.casefold(), claimed.casefold()).ratio() >= LABEL_SIMILARITY:
        return True
    first_line = claimed.splitlines()[0] if claimed.strip() else ""
    cited_tokens = set(re.findall(r"\w+", cited.casefold()))
    claimed_tokens = re.findall(r"\w+", first_line.casefold())
    if not claimed_tokens or not cited_tokens:
        return False
    covered = sum(1 for t in claimed_tokens if t in cited_tokens) / len(claimed_tokens)
    return covered >= 0.8 and SequenceMatcher(None, cited.casefold(), first_line.casefold()).ratio() >= LABEL_SIMILARITY


def _continues_as_range(last: Word, words: dict[str, Word]) -> bool:
    """OCR often splits '4.5 - 11.0' into words; the low end alone is not the value."""
    h = last.y1 - last.y0
    after = [w for w in words.values()
             if w.x0 >= last.x1 - 1 and w.x0 - last.x1 <= 1.2 * h and abs(w.cy - last.cy) <= h / 2 and w is not last]
    if not after:
        return False
    nxt = min(after, key=lambda w: w.x0)
    t = nxt.text.strip().casefold()
    return t in _RANGE_JOINERS or bool(re.match(r"^[-\u2013\u2014\u2212~±][0-9]", t))


def row_pitch(ref: Word, words: dict[str, Word]) -> float:
    """Typical vertical distance between entries in `ref`'s column, from OCR words only (never from the model's
    citations). Called with the cited value: what a value can be confused with is another row's value, and
    label columns can hold extra lines (e.g. 'Method: ...' under each test name)."""
    h = ref.y1 - ref.y0
    column = sorted(w.cy for w in words.values() if abs(w.cx - ref.cx) <= max(60.0, 1.5 * h))
    gaps = [b - a for a, b in zip(column, column[1:]) if b - a > 0.5 * h]
    if not gaps:
        return 2 * h
    near = sorted(gaps)[: max(1, len(gaps) // 2 + 1)]  # rows, not section gaps: the smaller half
    return median(near)


def _bound_by_pitch(angle_deg: float, anchor: Word, cited: list[Word], words: dict[str, Word]) -> float:
    """A slope may move a cited word by less than half a row. Beyond that, 'tilted page' and 'value from the
    next row' look the same, so the row has to go to a person (decision 048, after the step 2a review)."""
    if not cited:
        return angle_deg
    dx = max(abs(w.cx - anchor.cx) for w in cited)
    if dx < 1:
        return angle_deg
    limit = math.degrees(math.atan(0.5 * row_pitch(cited[0], words) / dx))
    return max(-limit, min(limit, angle_deg))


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
    label_ok = _label_ok(label_text, label_raw)
    value_ok = normalise_token(_text(value)) == normalise_token(row.get("value_raw") or "")
    value_is_range = value_ok and _continues_as_range(value[-1], words)

    unit_raw = (row.get("unit_raw") or "").strip()
    if unit:
        unit_text = _text(unit)
        unit_ok = unit_text.casefold() == unit_raw.casefold()
    else:
        # Glued into the value, e.g. 13.5g/dL. Only when the model also read a unit: otherwise what follows the
        # number is a flag ('11.3*') or the value itself ('POSITIVE'), not a unit.
        unit_text = (split_value(_text(value))[1] or None) if unit_raw else None
        unit_ok = not unit_raw or (unit_text or "").casefold() == unit_raw.casefold()

    anchor = label[0]
    angle = 0.0
    if image_page:
        angle = slope if slope is not None else line_angle(anchor, words)
        angle = _bound_by_pitch(angle, anchor, [*value, *unit], words)
    same_row = all(_overlap_along(anchor, w, angle) >= ROW_OVERLAP for w in [*value, *unit])
    if image_page and same_row:
        # On photos the slope is estimated, so also demand a clear margin: after the tilt correction each cited
        # word's centre must lie within a quarter of a row of the label's line (pitch from OCR words only).
        margin = 0.25 * row_pitch(value[0], words)
        t = math.tan(math.radians(angle))
        same_row = all(abs((w.cy - t * (w.cx - anchor.cx)) - anchor.cy) <= margin for w in [*value, *unit])

    if not label_ok:
        reasons.append("label_mismatch")
    if not value_ok:
        reasons.append("value_mismatch")
    if value_is_range:
        reasons.append("value_is_range")
        value_ok = False
    if not unit_ok:
        reasons.append("unit_mismatch")
    if not same_row:
        reasons.append("not_same_row")
    return RowCheck(label_ok, value_ok, unit_ok, same_row, label_text, unit_text, reasons)
