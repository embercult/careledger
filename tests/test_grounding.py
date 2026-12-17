import math

import pytest

from careledger.grounding import check_row, normalise_token, row_slopes, split_value
from careledger.words import Word


@pytest.mark.parametrize("raw, expected", [
    ("1,50,000", "150000"), ("13.5g/dL", "13.5"), ("7.2%", "7.2"), ("12.5 H", "12.5"), ("<0.01", "<0.01"),
    ("\u22120.5", "-0.5"), ("Negative", "negative"), ("3700/cumm", "3700")])
def test_glued_unit_and_flag_still_match(raw, expected):
    assert normalise_token(raw) == expected


@pytest.mark.parametrize("cited, claimed", [("4.5-11.0", "4.5"), ("4.5 - 11.0", "4.5"), ("12/08/2026", "12"),
                                            ("12.5.3", "12.5"), ("4.5–11.0", "4.5"), ("12:30", "12"), ("1:80", "1"),
                                            ("4.5—11.0", "4.5"), ("4.5~11.0", "4.5"), ("4.5±0.2", "4.5"),
                                            ("4.5 to 11.0", "4.5"), ("4.5x10^3", "4.5"), ("1.2e5", "1.2"), ("3+", "3")])
def test_value_never_matches_a_range_or_date(cited, claimed):
    assert normalise_token(cited) != normalise_token(claimed)


def test_non_ascii_digits_do_not_match():
    assert normalise_token("١٢") != normalise_token("12")
    assert normalise_token("²") != normalise_token("2")


def test_split_value():
    assert split_value("13.5g/dL") == ("13.5", "g/dL")
    assert split_value("12.5 H") == ("12.5", "H")
    assert split_value("Negative") == ("", "Negative")


def _row(label, value, unit="", lid=("l",), vid=("v",), uid=()):
    return {"label_raw": label, "value_raw": value, "unit_raw": unit, "label_ids": list(lid), "value_ids": list(vid),
            "unit_ids": list(uid)}


def _line(prefix, y, angle_deg, cells, h=40):
    """Words on one printed line tilted by angle_deg (negative = rising to the right), starting at x=200."""
    t = math.tan(math.radians(angle_deg))
    out = {}
    for i, (x, text) in enumerate(cells):
        dy = t * (x - 200)
        out[f"{prefix}{i}"] = Word(f"{prefix}{i}", text, x, y + dy, x + 10 * len(text), y + dy + h, angle=angle_deg)
    return out


def _curled_page(ocr_angle=None):
    """A photo whose tilt changes smoothly down the page (eka_002: -1.4 deg at the top, ~+0.4 at the bottom).
    OCR boxes under-report small tilts, so by default the words carry angle 0 (what RapidOCR really returned)."""
    words, rows = {}, []
    for r in range(10):
        angle = -1.4 + r * (1.8 / 9)
        cells = [(200, f"Test{r}"), (1400, f"{r + 1}.5"), (2750, "%")]
        line = _line(f"r{r}w", 1300 + r * 150, angle, cells)
        if ocr_angle is not None:
            line = {k: Word(w.id, w.text, w.x0, w.y0, w.x1, w.y1, angle=ocr_angle) for k, w in line.items()}
        words.update(line)
        rows.append(_row(f"Test{r}", f"{r + 1}.5", "%", lid=(f"r{r}w0",), vid=(f"r{r}w1",), uid=(f"r{r}w2",)))
    return words, rows


def _check_all(rows, words):
    slopes = row_slopes(rows, words)
    return [check_row(row, words, image_page=True, slope=s) for row, s in zip(rows, slopes)]


def test_curled_page_level_rows_stay_grounded():
    words, rows = _curled_page(ocr_angle=0.0)
    checks = _check_all(rows, words)
    assert all(c.grounded for c in checks), [c.reasons for c in checks]


def test_tilt_matters_without_correction():
    """Sanity: the top rows really are out of line if compared flat."""
    words, rows = _curled_page(ocr_angle=0.0)
    assert not check_row(rows[0], words, image_page=False).same_row


def test_next_row_fails_on_tilted_line():
    words, rows = _curled_page(ocr_angle=0.0)
    rows[0] = dict(rows[0], value_raw="2.5", value_ids=["r1w1"])
    checks = _check_all(rows, words)
    assert not checks[0].grounded and "not_same_row" in checks[0].reasons
    assert all(c.grounded for c in checks[1:])


def test_a_wrong_row_cannot_justify_itself():
    """Leave-one-out: a row's slope comes from its neighbours, never from its own citation."""
    words, rows = _curled_page(ocr_angle=0.0)
    slopes_before = row_slopes(rows, words)
    rows[5] = dict(rows[5], value_raw="7.5", value_ids=["r6w1"])
    assert row_slopes(rows, words)[5] == slopes_before[5]


def test_single_row_page():
    """OCR boxes report ~0 deg for real ~1 deg tilts, and one row has no neighbours: a correct but tilted row
    cannot be shown to be on its line, so it goes to review (safe); a next-line citation never grounds."""
    words = _line("w", 1300, -1.4, [(200, "HbA1c"), (1400, "6.1"), (2750, "%")])
    words.update(_line("n", 1450, -1.4, [(200, "Glucose"), (1400, "98"), (2750, "mg/dL")]))
    words = {k: Word(w.id, w.text, w.x0, w.y0, w.x1, w.y1, angle=0.0) for k, w in words.items()}
    bad = _row("HbA1c", "98", "%", lid=("w0",), vid=("n1",), uid=("w2",))
    assert not check_row(bad, words, image_page=True).grounded
    level = _line("z", 1300, 0.0, [(200, "HbA1c"), (1400, "6.1"), (2750, "%")])
    assert check_row(_row("HbA1c", "6.1", "%", lid=("z0",), vid=("z1",), uid=("z2",)), level, image_page=True).grounded


def test_dense_text_layer_rows_27px_apart():
    words = {}
    for r in range(45):
        words.update(_line(f"r{r}w", 300 + r * 27, 0.0, [(200, f"T{r}"), (900, f"{r}.1"), (1200, "mg/dL")], h=20))
    for r in range(44):
        wrong = _row(f"T{r}", f"{r + 1}.1", lid=(f"r{r}w0",), vid=(f"r{r + 1}w1",))
        assert not check_row(wrong, words, image_page=False).grounded, r
        right = _row(f"T{r}", f"{r}.1", lid=(f"r{r}w0",), vid=(f"r{r}w1",))
        assert check_row(right, words, image_page=False).grounded, r


def test_unit_disagreement_reported_not_grounding():
    words = _line("w", 500, 0.0, [(200, "Haemoglobin"), (900, "12.4"), (1300, "gm/md")])
    row = _row("Haemoglobin", "12.4", "gm/dl", lid=("w0",), vid=("w1",), uid=("w2",))
    c = check_row(row, words, image_page=False)
    assert c.grounded and not c.unit_ok and c.unit_text == "gm/md" and "unit_mismatch" in c.reasons


def test_label_text_comes_from_cited_words():
    words = _line("w", 500, 0.0, [(200, "Haemoglobin"), (900, "12.4")])
    row = _row("Haemoglobin\nMethod: Non Cyanmeth Hb", "12.4", lid=("w0",), vid=("w1",))
    c = check_row(row, words, image_page=False)
    assert c.grounded and c.label_text == "Haemoglobin"


def test_reasons_codes():
    words = _line("w", 500, 0.0, [(200, "Urea"), (900, "32")])
    assert check_row(_row("Urea", "32", lid=("w0",), vid=("nope",)), words, image_page=False).reasons == ["missing_id"]
    assert "value_mismatch" in check_row(_row("Urea", "33", lid=("w0",), vid=("w1",)), words, image_page=False).reasons
    assert "label_mismatch" in check_row(_row("Creatinine", "32", lid=("w0",), vid=("w1",)), words, image_page=False).reasons


def _table(n, pitch, h, xs, tilt):
    t = math.tan(math.radians(tilt))
    words, rows = {}, []
    for r in range(n):
        for i, (x, txt) in enumerate(zip(xs, (f"Test{r}", f"{r}.1", "mg/dL"))):
            y = 300 + r * pitch + t * (x - xs[0])
            words[f"r{r}w{i}"] = Word(f"r{r}w{i}", txt, x, y, x + 10 * len(txt), y + h)
        rows.append(_row(f"Test{r}", f"{r}.1", "mg/dL", lid=(f"r{r}w0",), vid=(f"r{r}w1",), uid=(f"r{r}w2",)))
    return words, rows


def _shift_all(rows):
    return [dict(r, value_raw=rows[i + 1]["value_raw"], value_ids=rows[i + 1]["value_ids"],
                 unit_ids=rows[i + 1]["unit_ids"]) for i, r in enumerate(rows[:-1])]


@pytest.mark.parametrize("n, pitch, h, xs, tilt", [
    (45, 27, 20, (200, 900, 1200), 0.0), (45, 27, 20, (200, 900, 1200), -1.2),
    (25, 50, 30, (200, 900, 1300), -1.2), (14, 150, 80, (300, 1450, 2750), -1.2),
    (14, 150, 80, (300, 1100, 1900), -1.2)])
def test_every_row_shifted_by_one_never_grounds(n, pitch, h, xs, tilt):
    """The classic table-reading failure: every value taken from the next row. Neighbours then agree on a bent
    slope, so the slope may only move a cited word by less than half a row (pitch measured from OCR words)."""
    words, rows = _table(n, pitch, h, xs, tilt)
    shifted = _shift_all(rows)
    checks = _check_all(shifted, words)
    assert sum(c.grounded for c in checks) == 0


def test_correct_tilted_table_with_room_still_grounds():
    words, rows = _table(14, 150, 80, (300, 1450, 2750), -1.2)
    assert all(c.grounded for c in _check_all(rows, words))


def test_ocr_split_range_low_end_not_grounded():
    words = {"l": Word("l", "WBC", 200, 500, 300, 540), "a": Word("a", "4.5", 1500, 500, 1560, 540),
             "b": Word("b", "-", 1570, 500, 1580, 540), "c": Word("c", "11.0", 1590, 500, 1660, 540)}
    c = check_row(_row("WBC", "4.5", lid=("l",), vid=("a",)), words, image_page=False)
    assert not c.grounded and "value_is_range" in c.reasons
    words["b"] = Word("b", "to", 1570, 500, 1590, 540)
    assert not check_row(_row("WBC", "4.5", lid=("l",), vid=("a",)), words, image_page=False).grounded


def test_generic_label_word_does_not_ground():
    w = {"l": Word("l", "Count", 200, 500, 300, 540), "v": Word("v", "4.50", 900, 500, 960, 540)}
    c = check_row(_row("WBC Count", "4.50", lid=("l",), vid=("v",)), w, image_page=False)
    assert not c.grounded and "label_mismatch" in c.reasons


@pytest.mark.parametrize("cited, claimed", [("11.3*", "11.3*"), ("POSITIVE", "POSITIVE"), ("90*", "90*")])
def test_flag_or_word_value_is_not_read_as_a_unit(cited, claimed):
    # Real lab images: '11.3*' and 'POSITIVE' were shown with the unit '*' / 'POSITIVE'.
    words = {"w1": Word("w1", "Haemoglobin", 0, 100, 90, 110), "w2": Word("w2", cited, 120, 100, 170, 110)}
    r = check_row({"label_raw": "Haemoglobin", "value_raw": claimed, "unit_raw": "", "label_ids": ["w1"],
                   "value_ids": ["w2"], "unit_ids": []}, words, image_page=False)
    assert r.unit_text is None and r.unit_ok
