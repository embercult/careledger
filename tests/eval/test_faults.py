from careledger.eval.faults import FAULT_KINDS, classify, run_faults


def test_fault_outcome_classification():
    assert classify(routed="auto_accepted", value_ok=False) == "escaped"
    assert classify(routed="auto_accepted", value_ok=True) == "harmless"
    assert classify(routed="needs_review", value_ok=False) == "caught"
    assert classify(routed=None, value_ok=False) == "caught"  # the faulted row never became a fact


def test_run_faults_small(db, settings):
    results = run_faults(db, settings, n_per_kind=2, seed=21)
    assert {r.kind for r in results} == set(FAULT_KINDS)
    by_kind = {k: [r for r in results if r.kind == k] for k in FAULT_KINDS}
    assert all(r.outcome == "caught" for r in by_kind["read_a_only"]), [r.gates for r in by_kind["read_a_only"]]
    for r in results:
        assert r.outcome in ("caught", "escaped", "harmless") and r.analyte_key
