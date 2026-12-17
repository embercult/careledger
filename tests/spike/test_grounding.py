import pytest

from spike.grounding import check_row, normalise_token, summarise
from spike.words import Word as W


@pytest.mark.parametrize("raw,expected", [
    ("1,50,000", "150000"), ("13.5g/dL", "13.5"), ("7.2%", "7.2"),
    ("12.5 H", "12.5"), ("<0.01", "<0.01"), ("\u22120.5", "-0.5"), ("Negative", "negative"),
])
def test_normalise_token(raw, expected):
    assert normalise_token(raw) == expected


def _row(label_ids, value_ids, value="13.5", label="Haemoglobin"):
    return {"label_raw": label, "value_raw": value, "unit_raw": "", "label_ids": label_ids,
            "value_ids": value_ids, "unit_ids": []}


def test_correct_row_is_grounded():
    words = {"w1": W("w1", "Haemoglobin", 0, 100, 90, 110), "w2": W("w2", "13.5g/dL", 120, 100, 170, 110)}
    r = check_row(_row(["w1"], ["w2"]), words)
    assert r.label_ok and r.value_ok and r.same_row


def test_wrong_id_counts_as_ungrounded():
    words = {"w1": W("w1", "Haemoglobin", 0, 100, 90, 110), "w2": W("w2", "13.5", 120, 100, 150, 110),
             "w3": W("w3", "14.1", 120, 130, 150, 140)}
    assert check_row(_row(["w1"], ["w3"]), words).value_ok is False


def test_missing_id_counts_as_ungrounded():
    assert check_row(_row(["w9"], ["w2"], label="Hb"), {"w2": W("w2", "13.5", 0, 0, 10, 10)}).label_ok is False


def test_next_row_value_fails_same_row():
    words = {"w1": W("w1", "Haemoglobin", 0, 100, 90, 110), "w3": W("w3", "14.1", 120, 130, 150, 140)}
    assert check_row(_row(["w1"], ["w3"], value="14.1"), words).same_row is False


def test_summarise_rates():
    words = {"w1": W("w1", "Haemoglobin", 0, 100, 90, 110), "w2": W("w2", "13.5", 120, 100, 150, 110)}
    s = summarise([check_row(_row(["w1"], ["w2"]), words), check_row(_row(["w1"], ["w9"]), words)])
    assert s == {"rows": 2, "grounded_rate": 0.5, "value_ok_rate": 0.5, "same_row_rate": 0.5}


# A phone photo tilted ~1.6 degrees (measured on EkaCare eka_002): the unit column, 2550 px right of the
# label, sits 70 px higher. Rows are ~150 px apart.
def _tilted_page(slope=-0.0275, pitch=150, n=6):
    words, rows = {}, []
    for r in range(n):
        y = 1300 + r * pitch
        lab = W(f"l{r}", f"Test{r}", 200, y, 400, y + 80)
        val = W(f"v{r}", f"{r + 1}.5", 1400, y + slope * 1200, 1480, y + slope * 1200 + 80)
        unit = W(f"u{r}", "%", 2750, y + slope * 2550, 2800, y + slope * 2550 + 80)
        words.update({w.id: w for w in (lab, val, unit)})
        rows.append({"label_raw": f"Test{r}", "value_raw": f"{r + 1}.5", "unit_raw": "%",
                     "label_ids": [lab.id], "value_ids": [val.id], "unit_ids": [unit.id]})
    return words, rows


def test_tilted_photo_fails_without_skew_correction():
    words, rows = _tilted_page()
    assert not check_row(rows[0], words).same_row


def test_tilted_photo_passes_with_estimated_skew():
    from spike.grounding import estimate_skew

    words, rows = _tilted_page()
    skew = estimate_skew(rows, words)
    assert abs(skew - (-0.0275)) < 0.002
    assert all(check_row(r, words, skew=skew).same_row for r in rows)


def test_next_row_value_still_fails_after_skew_correction():
    from spike.grounding import estimate_skew

    words, rows = _tilted_page()
    skew = estimate_skew(rows, words)
    wrong = dict(rows[0], value_raw="2.5", value_ids=["v1"])  # value from the row below
    assert not check_row(wrong, words, skew=skew).same_row


def test_skew_estimate_is_clamped_to_two_degrees():
    from spike.grounding import MAX_SKEW, estimate_skew

    words, rows = _tilted_page(slope=-0.2)
    assert estimate_skew(rows, words) == -MAX_SKEW


@pytest.mark.parametrize("cited, claimed", [("4.5-11.0", "4.5"), ("4.5 - 11.0", "4.5"), ("12/08/2026", "12"),
                                            ("12.5.3", "12.5")])
def test_value_is_not_a_prefix_of_a_range_or_date(cited, claimed):
    assert normalise_token(cited) != normalise_token(claimed)


@pytest.mark.parametrize("cited, claimed", [("13.5g/dL", "13.5"), ("12.5 H", "12.5"), ("3700/cumm", "3700"),
                                            ("7.2%", "7.2")])
def test_value_glued_to_unit_or_flag_still_matches(cited, claimed):
    assert normalise_token(cited) == normalise_token(claimed)


def test_skew_needs_at_least_three_rows():
    """With one row the median is that row's own slope: a next-line citation would justify itself."""
    from spike.grounding import estimate_skew

    words, rows = _tilted_page(n=2)
    assert estimate_skew(rows, words) == 0.0


def test_skew_ignores_range_words():
    """Multi-line ranges (interpretation notes) sit on other lines and must not tilt the estimate."""
    from spike.grounding import estimate_skew

    words, rows = _tilted_page(slope=0.0)
    for r, row in enumerate(rows):
        note = W(f"n{r}", "note", 3000, 1300 + r * 150 + 120, 3100, 1300 + r * 150 + 200)  # next line, far right
        words[note.id] = note
        row["range_ids"] = [note.id]
    assert estimate_skew(rows, words) == 0.0
