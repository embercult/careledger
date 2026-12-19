"""The evaluation's terms (CONTEXT.md, "How the system is judged") as code: step 10's grill of the evaluation."""
from datetime import date
from types import SimpleNamespace

import pytest

from careledger.eval.metrics import DocOutcome, ValueOutcome, range_error, summarise
from careledger.eval.report import format_silent, render
from careledger.eval.run import score_values

TRUTH = [{"lab_test_key": "ldl", "label": "LDL", "value": "156", "unit": "mg/dL", "range": "0 - 130", "flag": "H"}]


def _row(**kw):
    base = dict(id=1, report_id="r", replaces=None, status="verified", lab_test_key="ldl", label_text="LDL",
                label_raw="LDL", value_raw="156", unit_text="mg/dL", unit_raw="mg/dL", range_raw="0 - 130",
                flag_raw="H", gates={}, word_source="text_layer", collection_date=date(2026, 8, 12))
    return SimpleNamespace(**{**base, **kw})


def test_eval_counts_wrong_collection_date_as_critical():
    [ok] = score_values([_row()], TRUTH, routed={}, doc_id="d", truth_date=date(2026, 8, 12))
    [bad] = score_values([_row(collection_date=date(2026, 12, 8))], TRUTH, routed={}, doc_id="d",
                         truth_date=date(2026, 8, 12))
    assert not ok.critical and bad.critical and "collection date" in bad.detail
    [unknown] = score_values([_row(collection_date=None)], TRUTH, routed={}, doc_id="d", truth_date=None)
    assert not unknown.critical  # no printed date in the labels: the date is not judged


@pytest.mark.parametrize("shown,truth", [("12.0 - 15.5", "12.0-15.5"), ("12.0 to 15.5", "12.0 - 15.5"),
                                         ("12 - 15.50", "12.0 – 15.5"), ("<200", "< 200")])
def test_ranges_compare_as_numbers(shown, truth):
    assert not range_error(shown, "", truth, "", value="13")


@pytest.mark.parametrize("shown_flag,truth_flag,err", [("H", "↑", False), ("*", "H", False), ("HIGH", "H", False),
                                                       ("", "H", True), ("L", "H", True), ("", "", False)])
def test_flags_compare_as_high_low_none(shown_flag, truth_flag, err):
    assert range_error("0 - 130", shown_flag, "0 - 130", truth_flag, value="156") is err


def test_out_of_range_with_no_printed_flag_is_not_a_range_error():
    assert not range_error("0 - 130", "", "0 - 130", "", value="156")
    assert range_error("0 - 100", "H", "0 - 130", "H", value="156")  # a different printed range is


def _v(doc, routed="needs_review", final="verified", critical=False, range_err=False):
    return ValueOutcome(doc_id=doc, routed_status=routed, final_status=final, matched=True, value_ok=True,
                        shown=final in ("verified", "auto_checked"), critical=critical, table_read="pass",
                        image_page=False, range_error=range_err)


def test_headline_is_silent_errors_with_plain_bound():
    assert format_silent(0, 124, 0, 20) == ("0 silent errors in 124 auto-checked values; across 20 reports, at most "
                                            "15 % of reports would have one (95 %)")
    assert format_silent(2, 124, 1, 20).startswith("2 silent errors in 124 auto-checked values, on 1 of 20 reports")
    assert format_silent(0, 0, 0, 0) == "nothing auto-checked"


def test_slice_names():
    from careledger.eval.__main__ import SLICES

    assert SLICES == {"A": "Known layouts", "B": "New layouts", "C": "Real images", "G": "Grouping check"}


def test_fault_outcomes_use_no_effect():
    from careledger.eval.faults import FAULT_NAMES, classify

    assert classify(routed="auto_checked", value_ok=True) == "no_effect"
    assert FAULT_NAMES["word_decimal"] == "Page text has a moved decimal point"
    assert set(FAULT_NAMES) == {"model_read_only", "word_digit", "word_decimal", "both_reads_shift"}


def test_repeated_rows_rejected_and_range_errors_are_counted():
    doc = DocOutcome("d", "Known layouts", "text_pdf", 3, [_v("d"), _v("d", final="rejected"), _v("d", range_err=True)])
    s = summarise([doc])
    assert s["repeated_rows_rejected"] == 1 and s["range_errors"] == 1
    md = render({"Known layouts": [doc]}, meta={"model": "m", "labels": "l"})
    assert "Repeated rows rejected" in md and "Range errors" in md and "Duplicates rejected" not in md


def test_review_rate_and_auto_check_share_measured_before_caregiver():
    doc = DocOutcome("d", "Known layouts", "text_pdf", 4,
                     [_v("d", routed="auto_checked", final="auto_checked"), _v("d", routed="auto_checked", final="auto_checked"),
                      _v("d", routed="needs_review", final="verified"), _v("d", routed="already_shown", final="already_shown")])
    s = summarise([doc])
    assert s["review_rate"] == 0.25 and s["auto_share"] == 0.5


def test_results_state_the_simulated_caregiver_and_explain_accuracy():
    md = render({"Known layouts": [DocOutcome("d", "Known layouts", "text_pdf", 1, [_v("d")])]},
                meta={"model": "m", "labels": "l"})
    assert "simulated caregiver" in md.lower() and "of what it read, how much was right" in md


def test_flash_sample_off_by_default():
    import argparse

    from careledger.eval.__main__ import parser

    assert parser().parse_args([]).flash_sample == 0 and isinstance(parser(), argparse.ArgumentParser)


def test_indian_number_grouping_does_not_split_a_range():
    from careledger.eval.metrics import _range_key

    assert not range_error("1,50,000 - 4,10,000", "*", "1,50,000 - 4,10,000", "H", value="5,00,000")  # both high

    assert _range_key("1,50,000 - 4,10,000") == ("", (150000.0, 410000.0))
