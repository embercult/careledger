"""Table read: a deterministic table parser for text-layer pages (decision 007).

It is deliberately independent of model read and of grounding: its own line clustering, its own column bands from
the table header, its own number normalisation, and it never sees the model's word ids. Two independent reads
agreeing is evidence; two reads sharing a bug is not (decision 030).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from statistics import median

from careledger.words import Word

LINE_OVERLAP = 0.6
FLAGS = {"H", "L", "*", "HIGH", "LOW", "HH", "LL"}
_HEADERS = {
    "label": ("test", "investigation", "parameter", "test name"),
    "value": ("result", "value", "observed"),
    "unit": ("unit", "units"),
    "range": ("biological", "reference", "range", "ref.", "normal"),
}
_NUM = re.compile(r"^([<>]=?)?(-?[0-9][0-9,]*(?:\.[0-9]+)?)$")


@dataclass(frozen=True)
class ReadBRow:
    label: str
    value: str
    unit: str
    range: str
    flag: str
    word_ids: list[str] = field(default_factory=list, compare=False)


def _lines(words: list[Word]) -> list[list[Word]]:
    lines: list[list[Word]] = []
    for w in sorted(words, key=lambda w: (w.cy, w.x0)):
        if lines:
            band_top = median(x.y0 for x in lines[-1])
            band_bottom = median(x.y1 for x in lines[-1])
            overlap = min(band_bottom, w.y1) - max(band_top, w.y0)
            smaller = min(band_bottom - band_top, w.y1 - w.y0)
            if smaller > 0 and overlap / smaller >= LINE_OVERLAP:
                lines[-1].append(w)
                continue
        lines.append([w])
    return [sorted(line, key=lambda w: w.x0) for line in lines]


def _header_columns(line: list[Word]) -> dict[str, float] | None:
    cols: dict[str, float] = {}
    for w in line:
        t = w.text.strip().casefold()
        for col, names in _HEADERS.items():
            if col not in cols and t in names:
                cols[col] = w.x0
    return cols if {"label", "value"} <= set(cols) else None


def _cell_of(w: Word, starts: list[tuple[float, str]]) -> str:
    name = starts[0][1]
    for x, col in starts:
        if w.x0 >= x - 15:
            name = col
    return name


def _is_value(text: str) -> bool:
    t = text.strip()
    return bool(_NUM.match(t)) or t.casefold() in {"negative", "positive", "nil", "absent", "present", "trace"}


def parse_table(words: list[Word], *, page_width: int) -> list[ReadBRow]:  # noqa: ARG001 - kept for layouts by width
    rows: list[ReadBRow] = []
    starts: list[tuple[float, str]] | None = None
    for line in _lines(words):
        if starts is None:
            cols = _header_columns(line)
            if cols:
                starts = sorted((x, c) for c, x in cols.items())
            continue
        cells: dict[str, list[Word]] = {"label": [], "value": [], "unit": [], "range": []}
        for w in line:
            cells[_cell_of(w, starts)].append(w)
        value_words = cells["value"]
        flag = ""
        if len(value_words) >= 2 and value_words[-1].text.strip().upper() in FLAGS:
            flag = value_words[-1].text.strip().upper()
            value_words = value_words[:-1]
        value = " ".join(w.text for w in value_words)
        if not cells["label"] or not value or not _is_value(value):
            continue  # section headings, footers, notes
        rows.append(ReadBRow(" ".join(w.text for w in cells["label"]), value,
                             " ".join(w.text for w in cells["unit"]), " ".join(w.text for w in cells["range"]), flag,
                             [w.id for ws in cells.values() for w in ws]))
    return rows


def _norm_text(s: str | None) -> str:
    return " ".join((s or "").replace("\u00b5", "\u03bc").casefold().split())


def _norm_value(s: str | None) -> str:
    t = (s or "").strip().replace("\u2212", "-")
    m = _NUM.match(t)
    return (m.group(1) or "") + m.group(2).replace(",", "") if m else t.casefold()


def _norm_range(s: str | None) -> str:
    t = (s or "").replace("\u2013", "-").replace("\u2014", "-").replace("\u2212", "-")
    return re.sub(r"[\s,]", "", t).casefold()


def _norm_flag(s: str | None) -> str:
    t = (s or "").strip().upper()
    return t[:1] if t[:1] in ("H", "L") else ""


def match_row(model_read_row: dict, rows: list[ReadBRow]) -> ReadBRow | None:
    """Table read's row with model read's label and value (the row model read claims to have read), else None."""
    label = _norm_text(model_read_row.get("label_text") or model_read_row.get("label_raw"))
    same = [r for r in rows if _norm_text(r.label) == label]
    exact = [r for r in same if _norm_value(r.value) == _norm_value(model_read_row.get("value_raw"))]
    return (exact or same or [None])[0]


def agree(model_read_row: dict, rows: list[ReadBRow]) -> tuple[bool, str]:
    """Does table read have the same row: label, value exactly after normalisation, unit, printed range and flag?
    Range and flag matter: they decide whether a value is abnormal, which always goes to a person."""
    r = match_row(model_read_row, rows)
    if r is None:
        return False, f"no row labelled '{model_read_row.get('label_text') or model_read_row.get('label_raw')}' in table read"
    if _norm_value(r.value) != _norm_value(model_read_row.get("value_raw")):
        return False, f"value differs: table read '{r.value}'"
    if _norm_text(model_read_row.get("unit_text") or model_read_row.get("unit_raw")) != _norm_text(r.unit):
        return False, f"unit differs: table read '{r.unit}'"
    if "range_raw" in model_read_row and _norm_range(model_read_row.get("range_raw")) != _norm_range(r.range):
        return False, f"printed range differs: table read '{r.range}'"
    if "flag_raw" in model_read_row and _norm_flag(model_read_row.get("flag_raw")) != _norm_flag(r.flag):
        return False, f"flag differs: table read '{r.flag or 'none'}'"
    return True, ""


def table_header(words: list[Word]) -> tuple[list[str], dict[str, float]] | None:
    """The header line's words and column starts (used for layout fingerprints), or None."""
    for line in _lines(words):
        cols = _header_columns(line)
        if cols:
            return [w.text for w in line], cols
    return None
