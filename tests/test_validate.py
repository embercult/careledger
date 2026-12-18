from datetime import date

import pytest

from careledger.data import load_lab_tests
from careledger.normalise import load_units, normalise
from careledger.validate import abnormal, date_ok, flag_consistent, parse_range, plausible

A = {a.key: a for a in load_lab_tests()}
U = load_units()


def test_implausible_value_fails():
    n = normalise("HbA1c", "62", "%", list(A.values()), U)  # a misread 6.2
    assert plausible(n, A["hba1c"]).result == "fail"
    assert plausible(normalise("HbA1c", "6.2", "%", list(A.values()), U), A["hba1c"]).result == "pass"
    assert plausible(normalise("TSH", "<0.01", "µIU/mL", list(A.values()), U), A["tsh"]).result == "n/a"


@pytest.mark.parametrize("text, expected", [("12.0 - 16.0", (12.0, 16.0)), ("< 200", (None, 200.0)),
                                            ("> 40", (40.0, None)), ("4,000 - 11,000", (4000.0, 11000.0)),
                                            ("", None), ("see note", None)])
def test_parse_range(text, expected):
    assert parse_range(text) == expected


@pytest.mark.parametrize("value, flag, rng, result", [
    (13.0, "", "12.0 - 16.0", "pass"), (10.8, "L", "12.0 - 16.0", "pass"), (17.2, "H", "12.0 - 16.0", "pass"),
    (13.0, "H", "12.0 - 16.0", "fail"), (210, "", "< 200", "fail"), (35, "L", "> 40", "pass"),
    (13.0, "", "", "n/a")])
def test_flag_consistency(value, flag, rng, result):
    assert flag_consistent(value, flag, rng).result == result


def test_unflagged_abnormal_fails():
    c = flag_consistent(210, "", "< 200")
    assert c.result == "fail" and "unflagged" in c.detail


def test_abnormal():
    assert abnormal(210, "< 200", "") and abnormal(13, "12 - 16", "H") and not abnormal(13, "12 - 16", "")


def test_dates():
    assert date_ok(date(2026, 2, 15), date(2026, 2, 16)).result == "pass"
    assert date_ok(date(2026, 2, 17), date(2026, 2, 16)).result == "fail"
    assert date_ok(date(2099, 1, 1), None).result == "fail"
    assert date_ok(date(1985, 1, 1), None).result == "fail"
    assert date_ok(None, None).result == "fail"


def test_value_on_strict_bound_is_abnormal():
    from careledger.validate import abnormal, flag_consistent

    assert abnormal(200, "<200", None) and flag_consistent(200, "", "<200").result == "fail"
    assert not abnormal(200, "<=200", None) and flag_consistent(200, "", "<=200").result == "pass"
    assert abnormal(5, ">5", None) and not abnormal(5, ">=5", None)
    assert not abnormal(12.0, "12.0 - 15.5", None)  # a printed interval includes its ends
