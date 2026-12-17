"""Grounding: is each value the model extracted really printed on the page, in that row? (design §7, 030, 038, 041)

Numbers are compared exactly after normalisation, never fuzzily. Labels may differ slightly. Same-row is
checked along the printed line's own angle, measured from OCR word boxes around the label — never from the
model's citations — so a curled photo's level rows stay level and a next-row citation still fails.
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


def _overlap_along(anchor: Word, w: Word, angle_deg: float) -> float:
    shift = math.tan(math.radians(angle_deg)) * (w.cx - anchor.cx)  # where the anchor's line is at w's x
    top, bottom = w.y0 - shift, w.y1 - shift
    overlap = min(anchor.y1, bottom) - max(anchor.y0, top)
    smaller = min(anchor.y1 - anchor.y0, w.y1 - w.y0)
    return max(0.0, overlap) / smaller if smaller > 0 else 0.0


def check_row(row: dict, words: dict[str, Word], *, image_page: bool) -> RowCheck:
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
    angle = line_angle(anchor, words) if image_page else 0.0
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
