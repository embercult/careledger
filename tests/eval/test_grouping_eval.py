from careledger.eval.grouping import run_grouping


def test_grouping_check_on_a_small_set(db, settings):
    res = run_grouping(db, settings, n_per_case=1, seed=5)
    assert res["wrong_patient"] == 0
    assert res["split_ok"] == res["split_total"] == 1  # one two-report PDF became two reports
    assert res["duplicates_suppressed"] == res["duplicates_total"] == 1
    assert res["amendments_linked"] == res["amendments_total"] == 1
    assert res["same_report_asked"] == res["same_report_total"] == 1
    assert res["unknown_parent_asked"] == res["unknown_parent_total"] == 1
    assert res["auto_assigned"] > 0
