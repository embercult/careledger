from types import SimpleNamespace

import pytest

from careledger.eval.metrics import same_unit
from careledger.eval.review_sim import decide, match_truth


def _fact(value, unit_raw, unit_text=None, label="Glucose", analyte="glucose"):
    return SimpleNamespace(analyte_key=analyte, label_text=label, label_raw=label, value_raw=value,
                           unit_raw=unit_raw, unit_text=unit_text)


@pytest.mark.parametrize("a, b", [("mEq /l", "mEq/l"), ("103/μL", "10³/µL"), ("g/dl", "g/dL"), ("m m", "mm")])
def test_same_unit_ignores_spacing_case_and_glyph_variants(a, b):
    assert same_unit(a, b)


@pytest.mark.parametrize("a, b", [("mmol/l", "mEq/l"), ("7p/6", "g/dL"), ("IU/I", "IU/l"), ("mg/dl", "g/dl")])
def test_different_units_stay_different(a, b):
    assert not same_unit(a, b)


def test_match_truth_prefers_the_row_with_the_same_value():
    # A page that prints glucose twice, in mg/dl and in mmol/l.
    truth = [{"analyte_key": "glucose", "label": "Glucose", "value": "90", "unit": "mg/dl"},
             {"analyte_key": "glucose", "label": "Glucose", "value": "5.0", "unit": "mmol/l"}]
    assert match_truth(_fact("5.0", "mmol/l"), truth)["unit"] == "mmol/l"


def test_reviewer_corrects_a_wrong_unit():
    truth = {"value": "13.5", "unit": "g/dL"}
    assert decide(_fact("13.5", "g/dL", "7p/6"), truth) == ("correct", None, "g/dL")


def test_reviewer_verifies_when_value_and_shown_unit_match():
    assert decide(_fact("13.5", "g/dL", None), {"value": "13.5", "unit": "g/dl"}) == ("verify", None, None)


def test_reviewer_corrects_value_and_rejects_non_rows():
    assert decide(_fact("13.8", "g/dL"), {"value": "13.5", "unit": "g/dL"}) == ("correct", "13.5", None)
    assert decide(_fact("13.8", "g/dL"), None) == ("reject", None, None)
