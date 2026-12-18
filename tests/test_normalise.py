import pytest

from careledger.data import load_lab_tests
from careledger.normalise import load_units, normalise

A, U = load_lab_tests(), load_units()


def test_all_verified_codes_have_names():
    verified = [a for a in A if a.loinc_verified]
    assert verified, "no lab_test verified"
    assert all(a.loinc_name for a in verified)


@pytest.mark.parametrize("label, key", [("Blood Urea", "urea"), ("UREA", "urea"), ("Urea *", "urea"),
                                        ("Glycosylated Hemoglobin (HbA1c)", "hba1c"), ("  hba1c ", "hba1c")])
def test_alias_exact_match(label, key):
    n = normalise(label, "32", "mg/dL" if key == "urea" else "%", A, U)
    assert n.lab_test_key == key


def test_alias_exact_match_only():
    n = normalise("Blood Urea Nitrogen", "15", "mg/dL", A, U)
    assert n.lab_test_key is None and "unknown_lab_test" in n.reasons
    assert any(r.startswith("suggest:") for r in n.reasons)  # a suggestion, never a mapping


def test_unit_aliases_and_factors():
    n = normalise("Platelet Count", "2,50,000", "/cumm", A, U)
    assert n.unit_canonical == "lakhs/cumm" and n.value_canonical == pytest.approx(2.5)
    n = normalise("Haemoglobin", "13.5", "gm/dl", A, U)
    assert n.unit_canonical == "g/dL" and n.value_canonical == 13.5


def test_unknown_unit_fails():
    n = normalise("Glucose Fasting", "5.6", "mmol/L", A, U)
    assert "unknown_unit" in n.reasons and n.unit_canonical is None


def test_value_types():
    assert normalise("TSH", "<0.01", "µIU/mL", A, U).value_type == "censored"
    assert normalise("Urea", "Negative", "", A, U).value_type == "qualitative"
    assert normalise("Urea", "4.5-11.0", "mg/dL", A, U).value_type == "range"
    n = normalise("Urea", "32", "mg/dL", A, U)
    assert n.value_type == "numeric" and n.value_num == 32.0 and n.loinc == "3091-6"


def test_unverified_code_is_not_used(monkeypatch):
    from dataclasses import replace

    unverified = [replace(a, loinc_verified=False) if a.key == "urea" else a for a in A]
    n = normalise("Urea", "32", "mg/dL", unverified, U)
    assert n.loinc is None and "loinc_unverified" in n.reasons


def test_mg_dl_is_not_valid_for_every_lab_test():
    assert "unknown_unit" in normalise("Haemoglobin", "13.5", "mg/dL", A, U).reasons
    assert "unknown_unit" in normalise("TSH", "2.5", "mg/dl", A, U).reasons
    assert normalise("Urea", "32", "mg/dl", A, U).unit_canonical == "mg/dL"
