"""Choosing the parent from the report's own header (design §6, decision 063).

A wrong parent is a critical error, so a report is assigned automatically only when all three hold:
the header name read by the model normalises to exactly one parent's name variant; the same name is printed on
the page's patient line (a line that also carries a 'Patient' or 'Name' label), so it is grounded, not invented or
taken from a 'Referred by' line; and no other parent matches. Otherwise a person is asked.
"""
from __future__ import annotations

import re

TITLES = {"mr", "mrs", "ms", "miss", "smt", "shri", "sri", "dr", "master", "baby", "late", "kum"}
PATIENT_LINE = re.compile(r"\b(patient|name)\b", re.IGNORECASE)


def normalise_name(s: str | None) -> str:
    tokens = re.sub(r"[^\w\s]", " ", (s or "").casefold()).split()
    return " ".join(t for t in tokens if t not in TITLES)


def _lines(words) -> list[list]:
    """Group words into lines by vertical overlap of their centres (enough for header lines)."""
    lines: list[list] = []
    for w in sorted(words, key=lambda w: ((w.y0 + w.y1) / 2, w.x0)):
        cy = (w.y0 + w.y1) / 2
        for line in lines:
            ref = line[0]
            if abs((ref.y0 + ref.y1) / 2 - cy) <= 0.5 * (ref.y1 - ref.y0):
                line.append(w)
                break
        else:
            lines.append([w])
    return [sorted(line, key=lambda w: w.x0) for line in lines]


def _on_patient_line(name: str, words) -> bool:
    for line in _lines(words):
        text = " ".join(w.text for w in line)
        if PATIENT_LINE.search(text) and f" {name} " in f" {normalise_name(text)} ":
            return True
    return False


def match_patient(header_name: str | None, page_words, patients) -> tuple[int | None, str]:
    name = normalise_name(header_name)
    if not name:
        return None, "no patient name in the header"
    hits = [p for p in patients if any(normalise_name(v) == name for v in (p.name_variants or [p.display_name]))]
    if not hits:
        return None, f"header name '{header_name}' matches no parent"
    if len(hits) > 1:
        return None, f"ambiguous: matches {len(hits)} parents"
    if not _on_patient_line(name, page_words):
        return None, f"header name '{header_name}' is not on the page"
    return hits[0].id, f"header name '{header_name}' matches '{hits[0].display_name}' and is on the page"
