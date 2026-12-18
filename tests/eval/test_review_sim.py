from types import SimpleNamespace

import pytest

from careledger.eval.metrics import same_unit
from careledger.eval.review_sim import decide, match_truth


def _report_value(value, unit_raw, unit_text=None, label="Glucose", lab_test="glucose"):
    return SimpleNamespace(lab_test_key=lab_test, label_text=label, label_raw=label, value_raw=value,
                           unit_raw=unit_raw, unit_text=unit_text)


@pytest.mark.parametrize("a, b", [("mEq /l", "mEq/l"), ("103/μL", "10³/µL"), ("g/dl", "g/dL"), ("m m", "mm")])
def test_same_unit_ignores_spacing_case_and_glyph_variants(a, b):
    assert same_unit(a, b)


@pytest.mark.parametrize("a, b", [("mmol/l", "mEq/l"), ("7p/6", "g/dL"), ("IU/I", "IU/l"), ("mg/dl", "g/dl")])
def test_different_units_stay_different(a, b):
    assert not same_unit(a, b)


def test_match_truth_prefers_the_row_with_the_same_value():
    # A page that prints glucose twice, in mg/dl and in mmol/l.
    truth = [{"lab_test_key": "glucose", "label": "Glucose", "value": "90", "unit": "mg/dl"},
             {"lab_test_key": "glucose", "label": "Glucose", "value": "5.0", "unit": "mmol/l"}]
    assert match_truth(_report_value("5.0", "mmol/l"), truth)["unit"] == "mmol/l"


def test_caregiver_corrects_a_wrong_unit():
    truth = {"value": "13.5", "unit": "g/dL"}
    assert decide(_report_value("13.5", "g/dL", "7p/6"), truth) == ("correct", None, "g/dL")


def test_caregiver_verifies_when_value_and_shown_unit_match():
    assert decide(_report_value("13.5", "g/dL", None), {"value": "13.5", "unit": "g/dl"}) == ("verify", None, None)


def test_caregiver_corrects_value_and_rejects_non_rows():
    assert decide(_report_value("13.8", "g/dL"), {"value": "13.5", "unit": "g/dL"}) == ("correct", "13.5", None)
    assert decide(_report_value("13.8", "g/dL"), None) == ("reject", None, None)


def test_a_second_value_for_an_already_claimed_row_is_rejected_as_duplicate():
    # Real images print each test in conventional and S.I. units; labels keep one line, so the second is a duplicate.
    truth = {"value": "1.60", "unit": "mg/dl"}
    assert decide(_report_value("141.44", "umol/l", label="Creatinine"), truth, claimed=True) == ("duplicate", None, None)


def test_value_fallback_needs_a_similar_label():
    truth = [{"label": "Sodium", "value": "4.0", "unit": "mEq/l"}]
    assert match_truth(_report_value("4.0", "mEq/l", label="Potassium", lab_test=None), truth) is None
    truth = [{"label": "Hemoglobin (Hb)", "value": "12.4", "unit": "g/dl"}]
    assert match_truth(_report_value("12.4", "g/dl", label="Haemoglobin", lab_test=None), truth) is not None
