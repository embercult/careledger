from sqlalchemy import text

from careledger.devseed import GroundTruthClient
from careledger.eval.cases import synthetic_cases
from careledger.eval.variance import compare, render_variance, run_variance


def test_compare_counts_values_that_differ_between_runs():
    a = {"r1": [("hb", "12.4", "g/dl"), ("urea", "30", "mg/dl")], "r2": [("tsh", "2.1", "uiu/ml")]}
    b = {"r1": [("hb", "12.4", "g/dl"), ("urea", "31", "mg/dl")], "r2": [("tsh", "2.1", "uiu/ml")]}
    assert compare(a, b) == {"pages": 2, "values": 3, "changed": 1}
    assert compare(a, a)["changed"] == 0


class Nudged(GroundTruthClient):
    """The second run's model reads one value differently, as a non-repeatable model might."""

    def generate_json(self, **kw):
        out = super().generate_json(**kw)
        first = Nudged.__dict__.get("first") or kw["document_id"]
        Nudged.first = first
        if out["rows"] and kw["document_id"] == first and kw["page_no"] == 1:  # the same misread on the re-ask too
            out["rows"][0] = {**out["rows"][0], "value_raw": out["rows"][0]["value_raw"] + "9"}
        return out


def _empty(db):
    with db.begin() as c:
        c.execute(text("SET LOCAL session_replication_role = replica"))
        c.execute(text("TRUNCATE documents, pages, words, reports, report_pages, report_values, review_queue, steps, "
                       "step_attempts, llm_calls, llm_cache, audit_events, layouts CASCADE"))


def test_variance_counts_changed_values_between_two_uncached_runs(db, settings):
    cases = synthetic_cases(["basic"], n=2, seed=8, secret=settings.qr_secret)

    def fresh():
        _empty(db)  # each run starts on an empty database, so no cached answer is reused
        return db, settings

    Nudged.first = None
    out = run_variance(fresh, cases, factories=[lambda e, t: GroundTruthClient(e, t), lambda e, t: Nudged(e, t)])
    assert out["changed"] == 1 and out["values"] > 5
    assert "1 of" in render_variance(out) and "two runs" in render_variance(out)
