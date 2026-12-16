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
