import math

import pytest

from careledger.grounding import check_row, normalise_token, split_value
from careledger.words import Word


@pytest.mark.parametrize("raw, expected", [
    ("1,50,000", "150000"), ("13.5g/dL", "13.5"), ("7.2%", "7.2"), ("12.5 H", "12.5"), ("<0.01", "<0.01"),
    ("\u22120.5", "-0.5"), ("Negative", "negative"), ("3700/cumm", "3700")])
def test_glued_unit_and_flag_still_match(raw, expected):
    assert normalise_token(raw) == expected


@pytest.mark.parametrize("cited, claimed", [("4.5-11.0", "4.5"), ("4.5 - 11.0", "4.5"), ("12/08/2026", "12"),
                                            ("12.5.3", "12.5"), ("4.5–11.0", "4.5")])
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


def _curled_page():
    """Top rows tilted 1.4 deg, bottom rows level: the eka_002 shape that broke the page-wide skew."""
    words, rows = {}, []
    for r in range(8):
        angle = -1.4 if r < 4 else 0.0
        cells = [(200, f"Test{r}"), (1400, f"{r + 1}.5"), (2750, "%")]
        words.update(_line(f"r{r}w", 1300 + r * 150, angle, cells))
        rows.append(_row(f"Test{r}", f"{r + 1}.5", "%", lid=(f"r{r}w0",), vid=(f"r{r}w1",), uid=(f"r{r}w2",)))
    return words, rows


def test_curled_page_level_rows_stay_grounded():
    words, rows = _curled_page()
    checks = [check_row(row, words, image_page=True) for row in rows]
    assert all(c.grounded for c in checks), [c.reasons for c in checks]


def test_tilt_matters_without_line_angle():
    """Sanity: the top rows really are out of line if compared flat."""
    words, rows = _curled_page()
    assert not check_row(rows[0], words, image_page=False).same_row


def test_next_row_fails_on_tilted_line():
    words, rows = _curled_page()
    wrong = dict(rows[0], value_raw="2.5", value_ids=["r1w1"])
    c = check_row(wrong, words, image_page=True)
    assert not c.grounded and "not_same_row" in c.reasons


def test_single_row_page():
    words = _line("w", 1300, -1.4, [(200, "HbA1c"), (1400, "6.1"), (2750, "%")])
    words.update(_line("n", 1450, -1.4, [(200, "Glucose"), (1400, "98"), (2750, "mg/dL")]))
    ok = _row("HbA1c", "6.1", "%", lid=("w0",), vid=("w1",), uid=("w2",))
    assert check_row(ok, words, image_page=True).grounded
    bad = _row("HbA1c", "98", "%", lid=("w0",), vid=("n1",), uid=("w2",))
    assert not check_row(bad, words, image_page=True).grounded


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
