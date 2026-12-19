import pytest
from sqlalchemy import text

from careledger.eval.cases import synthetic_cases
from careledger.eval.metrics import DocOutcome, ValueOutcome, bootstrap_ci, summarise
from careledger.eval.report import format_rate, render
from careledger.eval.run import IncompleteRun, run_slice

_rows = iter(range(10**6))


def _report_value(doc, shown=True, critical=False, matched=True, value_ok=True, routed="needs_review", final="verified",
          truth_row=None):
    return ValueOutcome(doc_id=doc, routed_status=routed, final_status=final, matched=matched, value_ok=value_ok,
                       shown=shown, critical=critical, table_read="pass", image_page=False,
                       truth_row=next(_rows) if truth_row is None and matched else truth_row)


def test_missed_rows_count_in_recall_not_errors():
    doc = DocOutcome(doc_id="d1", slice="A", capture="digital", truth_rows=5,
                     report_values=[_report_value("d1") for _ in range(3)], llm_calls=1, latency_s=1.0)
    s = summarise([doc])
    assert s["critical_errors"] == 0 and s["shown"] == 3
    assert s["recall"] == pytest.approx(3 / 5) and s["precision"] == 1.0


def test_a_row_extracted_twice_counts_once_in_recall():
    # Real images: recall came out at 103 % because duplicate extractions of one row were counted twice.
    doc = DocOutcome(doc_id="d1", slice="C", capture="digital", truth_rows=2,
                     report_values=[_report_value("d1", truth_row=0), _report_value("d1", truth_row=0), _report_value("d1", truth_row=1)])
    s = summarise([doc])
    assert s["recall"] == 1.0 and s["precision"] == pytest.approx(2 / 3)


def test_bootstrap_resamples_documents():
    # one bad document with 10 errors and nine clean ones: document resampling gives a wide interval
    docs = [DocOutcome("bad", "A", "digital", 10, [_report_value("bad", critical=True) for _ in range(10)], 1, 1.0)]
    docs += [DocOutcome(f"d{i}", "A", "digital", 10, [_report_value(f"d{i}") for _ in range(10)], 1, 1.0) for i in range(9)]
    lo, hi = bootstrap_ci(docs, n=2000, seed=0)
    assert lo == 0.0 and hi >= 0.15  # value-level resampling would give roughly 0.05-0.16


def test_zero_errors_reported_as_upper_bound():
    assert format_rate(0, 120) == "0 of 120 (≤ 2.5 %, 95 % upper bound 3/N)"
    assert format_rate(3, 100).startswith("3 of 100 (3.0 %")


@pytest.fixture
def eval_settings(settings):
    return settings


def test_caregiver_never_touches_auto_checked(db, settings):
    from careledger.devseed import GroundTruthClient

    cases = synthetic_cases(["basic"], n=5, seed=11, secret=settings.qr_secret)
    outcomes = run_slice(db, settings, cases, client_factory=lambda e, truths: GroundTruthClient(e, truths), slice_name="A")
    auto = [f for d in outcomes for f in d.report_values if f.routed_status == "auto_checked"]
    assert auto, "the later reports should be auto-checked once the layout is trusted"
    assert all(f.final_status == "auto_checked" for f in auto)
    with db.connect() as c:
        touched = c.execute(text("SELECT count(*) FROM audit_events WHERE actor = 'user:Evaluator' AND entity_ref IN "
                                 "(SELECT 'value:' || id FROM report_values WHERE status = 'auto_checked')")).scalar()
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
    assert "| A |" in md and "Silent errors" in md and "Review rate" in md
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


def test_auto_checked_value_is_judged_as_routed_even_if_review_later_fixes_it():
    # A correction elsewhere revokes trust and sends auto-checked values back to review, where the simulated
    # caregiver would fix them; the error a user saw while it was auto-checked must still count.
    from types import SimpleNamespace

    from careledger.eval.run import score_values

    truth = [{"lab_test_key": "ldl", "label": "LDL", "value": "156", "unit": "mg/dL"}]
    wrong = SimpleNamespace(id=1, replaces=None, status="replaced", lab_test_key="ldl", label_text="LDL",
                            label_raw="LDL", value_raw="256", unit_text="mg/dL", unit_raw="mg/dL", gates={},
                            word_source="text_layer")
    fixed = SimpleNamespace(**{**vars(wrong), "id": 2, "replaces": 1, "status": "verified", "value_raw": "156"})
    [out] = score_values([wrong, fixed], truth, routed={1: wrong.__class__(**{**vars(wrong), "status": "auto_checked"})},
                        doc_id="d")
    assert out.routed_status == "auto_checked" and out.shown and out.critical


def test_headline_bounds_silent_errors_by_report_and_gives_reviewed_values_no_bound():
    docs = [DocOutcome(doc_id=f"d{i}", slice="A", capture="digital", truth_rows=2,
                       report_values=[_report_value(f"d{i}", routed="auto_checked", final="auto_checked"), _report_value(f"d{i}")])
            for i in range(30)]
    docs.append(DocOutcome(doc_id="x", slice="A", capture="digital", truth_rows=1,
                           report_values=[_report_value("x", final="rejected", shown=False)]))  # a duplicate rejected in review
    md = render({"A": docs}, meta={"model": "m", "labels": "l"})
    assert "0 silent errors in 30 auto-checked values; across 30 reports, at most 10 % of reports would have one (95 %)" in md
    assert "| A | 30 | 0 | 0 | 1 |" in md  # reviewed: shown, wrong, range errors, repeated rows rejected — no bound


def test_a_value_shown_under_the_wrong_patient_is_critical():
    from types import SimpleNamespace

    from careledger.eval.run import score_values

    truth = [{"lab_test_key": "ldl", "label": "LDL", "value": "156", "unit": "mg/dL"}]
    report_value = SimpleNamespace(id=1, report_id="r", replaces=None, status="verified", lab_test_key="ldl", label_text="LDL",
                           label_raw="LDL", value_raw="156", unit_text="mg/dL", unit_raw="mg/dL", gates={},
                           word_source="text_layer")
    [out] = score_values([report_value], truth, routed={}, doc_id="d", wrong_patient={"r"})
    assert out.critical and out.detail == "shown under the wrong patient"


def test_an_incomplete_run_does_not_overwrite_the_published_results():
    from careledger.eval.__main__ import results_name

    assert results_name(wanted=["A", "B", "C", "G"], reported=["A", "B", "C"]) == "RESULTS.md"
    assert results_name(wanted=["A", "B", "C", "G"], reported=[]) == "RESULTS.partial.md"
    assert results_name(wanted=["A", "C"], reported=["A"]) == "RESULTS.partial.md"
    assert results_name(wanted=["G"], reported=[]) == "RESULTS.md"  # nothing needing Gemini was asked for


def test_simulated_caregiver_answers_same_report_before_deciding_values(db, settings):
    from careledger.devseed import seed
    from careledger.eval.review_sim import review_report
    from careledger.users import seed_users

    seed_users(db, "pw")
    a, b = seed(db, settings, n=2, seed=37)
    with db.begin() as c:
        ra = c.execute(text("SELECT id FROM reports WHERE document_id = :d"), {"d": a["document_id"]}).scalar()
        rb = c.execute(text("SELECT id FROM reports WHERE document_id = :d"), {"d": b["document_id"]}).scalar()
        c.execute(text("INSERT INTO review_queue (kind, report_id, other_report_id, reason) "
                       "VALUES ('grouping', :b, :a, 'same_report: test')"), {"a": ra, "b": rb})
        patient = c.execute(text("SELECT patient_id FROM reports WHERE id = :b"), {"b": rb}).scalar() or 1
    review_report(db, rb, [], patient, 1)  # each eval case is its own report: the answer is "different"
    with db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM review_queue WHERE report_id = :b AND resolved_at IS NULL"),
                         {"b": rb}).scalar() == 0
