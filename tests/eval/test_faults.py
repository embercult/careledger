from careledger.eval.faults import FAULT_KINDS, classify, run_faults


def test_fault_outcome_classification():
    assert classify(routed="auto_checked", value_ok=False) == "escaped"
    assert classify(routed="auto_checked", value_ok=True) == "no_effect"
    assert classify(routed="needs_review", value_ok=False) == "caught"
    assert classify(routed=None, value_ok=False) == "caught"  # the faulted row never became a value


def test_run_faults_small(db, settings):
    results = run_faults(db, settings, n_per_kind=2, seed=21)
    assert {r.kind for r in results} == set(FAULT_KINDS)
    by_kind = {k: [r for r in results if r.kind == k] for k in FAULT_KINDS}
    assert all(r.outcome == "caught" for r in by_kind["model_read_only"]), [r.gates for r in by_kind["model_read_only"]]
    for r in results:
        assert r.outcome in ("caught", "escaped", "no_effect") and r.lab_test_key
        # Every fault must be tested on a trusted layout, or it says nothing about the gates.
        assert r.gates.get("layout_trusted") == "pass", (r.kind, r.gates)


def test_a_fault_on_an_untrusted_layout_is_reported_not_tested():
    assert classify(routed="needs_review", value_ok=False, trusted=False) == "not_tested"


def test_value_word_is_found_on_the_labels_row_not_in_a_range():
    from types import SimpleNamespace as W

    from careledger.devseed import value_word

    words = [W(word_id="a", text="Haemoglobin", x0=0, y0=100, x1=80, y1=110),
             W(word_id="b", text="13.5", x0=200, y0=100, x1=230, y1=110),
             W(word_id="c", text="12.0", x0=400, y0=100, x1=430, y1=110),  # range bound on row 1
             W(word_id="d", text="MCHC", x0=0, y0=130, x1=40, y1=140),
             W(word_id="e", text="12.0", x0=200, y0=130, x1=230, y1=140)]
    assert value_word(words, "MCHC", "12.0", set()).word_id == "e"
    assert value_word(words, "Haemoglobin", "13.5", set()).word_id == "b"
