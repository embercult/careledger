import pytest
from sqlalchemy import text

from careledger.eval.cases import synthetic_cases
from careledger.eval.metrics import DocOutcome, FactOutcome, bootstrap_ci, summarise
from careledger.eval.report import format_rate, render
from careledger.eval.run import IncompleteRun, run_slice

_rows = iter(range(10**6))


def _fact(doc, shown=True, critical=False, matched=True, value_ok=True, routed="needs_review", final="verified",
          truth_row=None):
    return FactOutcome(doc_id=doc, routed_status=routed, final_status=final, matched=matched, value_ok=value_ok,
                       shown=shown, critical=critical, read_b="pass", image_page=False,
                       truth_row=next(_rows) if truth_row is None and matched else truth_row)


def test_missed_rows_count_in_recall_not_errors():
    doc = DocOutcome(doc_id="d1", slice="A", capture="digital", truth_rows=5,
                     facts=[_fact("d1") for _ in range(3)], llm_calls=1, latency_s=1.0)
    s = summarise([doc])
    assert s["critical_errors"] == 0 and s["shown"] == 3
    assert s["recall"] == pytest.approx(3 / 5) and s["precision"] == 1.0


def test_a_row_extracted_twice_counts_once_in_recall():
    # Real images: recall came out at 103 % because duplicate extractions of one row were counted twice.
    doc = DocOutcome(doc_id="d1", slice="C", capture="digital", truth_rows=2,
                     facts=[_fact("d1", truth_row=0), _fact("d1", truth_row=0), _fact("d1", truth_row=1)])
    s = summarise([doc])
    assert s["recall"] == 1.0 and s["precision"] == pytest.approx(2 / 3)


def test_bootstrap_resamples_documents():
    # one bad document with 10 errors and nine clean ones: document resampling gives a wide interval
    docs = [DocOutcome("bad", "A", "digital", 10, [_fact("bad", critical=True) for _ in range(10)], 1, 1.0)]
    docs += [DocOutcome(f"d{i}", "A", "digital", 10, [_fact(f"d{i}") for _ in range(10)], 1, 1.0) for i in range(9)]
    lo, hi = bootstrap_ci(docs, n=2000, seed=0)
    assert lo == 0.0 and hi >= 0.15  # fact-level resampling would give roughly 0.05-0.16


def test_zero_errors_reported_as_upper_bound():
    assert format_rate(0, 120) == "0 of 120 (≤ 2.5 %, 95 % upper bound 3/N)"
    assert format_rate(3, 100).startswith("3 of 100 (3.0 %")


@pytest.fixture
def eval_settings(settings):
    return settings


def test_reviewer_never_touches_auto_accepted(db, settings):
    from careledger.devseed import GroundTruthClient

    cases = synthetic_cases(["basic"], n=5, seed=11, secret=settings.qr_secret)
    outcomes = run_slice(db, settings, cases, client_factory=lambda e, truths: GroundTruthClient(e, truths), slice_name="A")
    auto = [f for d in outcomes for f in d.facts if f.routed_status == "auto_accepted"]
    assert auto, "the later reports should be auto-accepted once the layout is trusted"
    assert all(f.final_status == "auto_accepted" for f in auto)
    with db.connect() as c:
        touched = c.execute(text("SELECT count(*) FROM audit_events WHERE actor = 'user:Evaluator' AND entity_ref IN "
                                 "(SELECT 'fact:' || id FROM facts WHERE status = 'auto_accepted')")).scalar()
    assert touched == 0


def test_incomplete_run_is_not_reported(db, settings):
    from careledger.llm.gemini import GeminiClient
    from tests.llm.fakes import FakeSdk, quota_error

    cases = synthetic_cases(["basic"], n=1, seed=3, secret=settings.qr_secret)
    sdk = FakeSdk(quota_error(per_day=True, retry_delay=None))
    with pytest.raises(IncompleteRun, match="still waiting.*rate limited \\(per day\\)"):
        run_slice(db, settings, cases, slice_name="A",
                  client_factory=lambda e, truths: GeminiClient(e, model="m", api_key="x", sdk_client=sdk))


def test_end_to_end_small_eval(db, settings):
    from careledger.devseed import GroundTruthClient

    cases = synthetic_cases(["basic", "dense"], n=3, seed=4, secret=settings.qr_secret)
    outcomes = run_slice(db, settings, cases, client_factory=lambda e, truths: GroundTruthClient(e, truths), slice_name="A")
    md = render({"A": outcomes}, meta={"model": "ground-truth stand-in", "labels": "synthetic ground truth"})
    assert "| A |" in md and "Critical errors among shown facts" in md and "Review rate" in md
    s = summarise(outcomes)
    assert s["critical_errors"] == 0 and s["recall"] == 1.0


def test_transient_dead_steps_are_revived_within_budget(db):
    from careledger.eval.run import revive_transient
    from tests.runner.helpers import make_document

    doc = make_document(db)
    with db.begin() as c:
        c.execute(text("INSERT INTO steps (document_id, step, status, attempts, last_error) VALUES "
                       "(:d, 'extract', 'dead', 5, 'Unavailable(\"503 high demand\")')"), {"d": doc})
        c.execute(text("INSERT INTO steps (document_id, step, status, attempts, last_error) VALUES "
                       "(:d, 'route', 'dead', 5, 'ValueError(\"real bug\")')"), {"d": doc})
    budget = {}
    assert revive_transient(db, budget, limit=2, pause_s=0) == 1  # only the 503 step
    with db.connect() as c:
        rows = dict(c.execute(text("SELECT step, status FROM steps")).all())
    assert rows == {"extract": "queued", "route": "dead"}
    with db.begin() as c:
        c.execute(text("UPDATE steps SET status = 'dead', attempts = 5 WHERE step = 'extract'"))
    assert revive_transient(db, budget, limit=2, pause_s=0) == 1
    with db.begin() as c:
        c.execute(text("UPDATE steps SET status = 'dead', attempts = 5 WHERE step = 'extract'"))
    assert revive_transient(db, budget, limit=2, pause_s=0) == 0  # budget spent
