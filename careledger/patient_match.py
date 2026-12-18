"""Choosing the patient from the report's own header (design §6, decision 063).

A wrong patient is a critical error, so a report is assigned automatically only when all three hold:
the header name read by the model normalises to exactly one patient's name variant; the page prints exactly that
name as the whole patient field — the words right after a 'Patient Name' / 'Patient' / 'Name' label (not 'Doctor
Name', 'Ref. By' …), up to the next label — so a referrer, a 'B/O' (baby of) prefix, a longer name or a child
('Master', 'Baby') never matches; and no other patient matches. Otherwise a person is asked.
"""
from __future__ import annotations

import re

# Adult courtesy titles only: 'Master' and 'Baby' mark a child, so they stay part of the name (and never match).
TITLES = {"mr", "mrs", "ms", "miss", "smt", "shri", "dr"}
LABEL = re.compile(r"^(patient'?s?|name|pt\.?)[:.]?$", re.IGNORECASE)
NOT_PATIENT = {"doctor", "doctor's", "dr", "dr.", "ref", "ref.", "referred", "referring", "consultant", "lab", "father's",
               "husband's", "mother's", "guardian", "collected", "by"}
FIELD_END = {"age", "sex", "gender", "age/sex", "ref", "ref.", "referred", "uhid", "date", "dob", "sample", "collected",
             "reported", "id", "mrn", "ipd", "opd", "lab", "doctor", "consultant", "mobile", "phone", "bill", "visit"}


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


def _patient_fields(words) -> list[str]:
    """The text after each patient-name label on the page, up to the next label or the end of the line."""
    out = []
    for line in _lines(words):
        toks = [w.text for w in line]
        for i, t in enumerate(toks):
            if not LABEL.match(t) or (i and toks[i - 1].casefold().rstrip(":") in NOT_PATIENT):
                continue
            j = i + 1
            if t.casefold().startswith("patient") and j < len(toks) and LABEL.match(toks[j]) and not t.endswith(":"):
                j += 1  # 'Patient Name:'
            if j < len(toks) and toks[j] in (":", "-"):
                j += 1
            field = []
            for tok in toks[j:]:
                if tok.endswith(":") and field or tok.casefold().rstrip(":.") in FIELD_END:
                    break
                field.append(tok)
            if field:
                out.append(" ".join(field))
    return out


def _on_patient_line(name: str, words) -> bool:
    return any(normalise_name(field) == name for field in _patient_fields(words))


def match_patient(header_name: str | None, page_words, patients) -> tuple[int | None, str]:
    name = normalise_name(header_name)
    if not name:
        return None, "no patient name in the header"
    hits = [p for p in patients if any(normalise_name(v) == name for v in (p.name_variants or [p.display_name]))]
    if not hits:
        return None, f"header name '{header_name}' matches no patient"
    if len(hits) > 1:
        return None, f"ambiguous: matches {len(hits)} patients"
    if not _on_patient_line(name, page_words):
        return None, f"header name '{header_name}' is not on the page"
    return hits[0].id, f"header name '{header_name}' matches '{hits[0].display_name}' and is on the page"
