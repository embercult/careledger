from types import SimpleNamespace

from careledger.patient_match import match_patient, normalise_name
from careledger.words import Word

PATIENTS = [SimpleNamespace(id=1, display_name="Sushila Devi", name_variants=["Sushila Devi", "Mrs. Sushila Devi"]),
            SimpleNamespace(id=2, display_name="Ramesh Kumar", name_variants=["Ramesh Kumar", "Mr. Ramesh Kumar"])]


def _line(y, *texts, x=0):
    out = []
    for t in texts:
        out.append(Word(f"w{y}_{x}", t, x, y, x + 10 * len(t), y + 10))
        x += 10 * len(t) + 8
    return out


def test_title_and_case_are_ignored():
    assert normalise_name("MRS.  SUSHILA   DEVI") == normalise_name("Sushila Devi") == "sushila devi"
    assert normalise_name("Smt. Sushila Devi") == "sushila devi"


def test_grounded_unique_name_is_assigned():
    words = _line(100, "Patient", "Name:", "MRS.", "SUSHILA", "DEVI")
    assert match_patient("Mrs. Sushila Devi", words, PATIENTS) == (1, "header name 'Mrs. Sushila Devi' matches 'Sushila Devi' and is on the page")


def test_ambiguous_or_ungrounded_name_is_not_assigned():
    twins = PATIENTS + [SimpleNamespace(id=3, display_name="Sushila Devi (aunt)", name_variants=["Sushila Devi"])]
    words = _line(100, "Patient", "Name:", "Sushila", "Devi")
    assert match_patient("Sushila Devi", words, twins) == (None, "ambiguous: matches 2 patients")
    assert match_patient("Sushila Devi", _line(100, "Patient", "Name:", "Ramesh", "Kumar"), PATIENTS) == \
        (None, "header name 'Sushila Devi' is not on the page")


def test_unknown_name_is_not_assigned():
    words = _line(100, "Patient", "Name:", "Anita", "Rao")
    assert match_patient("Anita Rao", words, PATIENTS) == (None, "header name 'Anita Rao' matches no patient")
    assert match_patient("", words, PATIENTS) == (None, "no patient name in the header")


def test_name_inside_referred_by_line_does_not_count():
    # The parent's name printed as a referrer (or anywhere but the patient line) does not ground the header name.
    words = _line(100, "Patient", "Name:", "Anita", "Rao") + _line(130, "Referred", "by:", "Ramesh", "Kumar")
    assert match_patient("Ramesh Kumar", words, PATIENTS) == (None, "header name 'Ramesh Kumar' is not on the page")


import pytest


@pytest.mark.parametrize("lines, header", [
    ([("Patient", "Name:", "Anita", "Rao", "Ref.", "By:", "Dr.", "Ramesh", "Kumar")], "Ramesh Kumar"),  # two columns
    ([("Patient", "Name:", "Anita", "Rao"), ("Doctor", "Name:", "Dr.", "Ramesh", "Kumar")], "Ramesh Kumar"),
    ([("Patient", "Name:", "B/O", "Sushila", "Devi")], "Sushila Devi"),  # a newborn's report
    ([("Patient", "Name:", "Sushila", "Devi", "Sharma")], "Sushila Devi"),  # header read truncated
    ([("Name:", "Master", "Ramesh", "Kumar", "Age:", "4")], "Ramesh Kumar"),  # a grandchild
])
def test_name_must_be_the_whole_patient_field(lines, header):
    words = [w for i, line in enumerate(lines) for w in _line(100 + 30 * i, *line)]
    assert match_patient(header, words, PATIENTS)[0] is None


def test_patient_field_ends_at_the_next_label():
    words = _line(100, "Patient", "Name:", "Mrs.", "Sushila", "Devi", "Age/Sex:", "68", "Y/F")
    assert match_patient("Sushila Devi", words, PATIENTS)[0] == 1
