"""The model comparison: one row per model, failed and incomplete runs shown, never dropped."""
from careledger.eval.metrics import DocOutcome, ValueOutcome
from careledger.eval.models import ModelRun, render_models


def _doc(auto_ok=2, auto_bad=0, review=1, calls=2, latency=6.0, slice_="Known layouts"):
    vals = ([ValueOutcome("d", "auto_checked", "auto_checked", True, True, True, False, "pass", False, truth_row=i)
             for i in range(auto_ok)]
            + [ValueOutcome("d", "auto_checked", "auto_checked", True, False, True, True, "pass", False, truth_row=10 + i)
               for i in range(auto_bad)]
            + [ValueOutcome("d", "needs_review", "verified", True, True, True, False, "pass", False, truth_row=20 + i)
               for i in range(review)])
    return DocOutcome("d", slice_, "digital", truth_rows=auto_ok + auto_bad + review, report_values=vals,
                      llm_calls=calls, latency_s=latency)


def test_one_row_per_model_with_the_comparison_columns():
    md = render_models([
        ModelRun("gemini:gemini-3.5-flash-lite", {"Known layouts": [_doc(), _doc()]}, failed_calls=1),
        ModelRun("nim:qwen/qwen3.5-122b-a10b", {"Known layouts": [_doc(auto_bad=1, latency=20.0)]}, failed_calls=0,
                 ok_calls=2, ok_latency_s=20.0),
    ])
    assert "| gemini:gemini-3.5-flash-lite |" in md and "| nim:qwen/qwen3.5-122b-a10b |" in md
    for col in ("Silent errors", "F1", "Review rate", "Seconds per call", "Failed calls"):
        assert col in md
    qwen = next(line for line in md.splitlines() if line.startswith("| nim:qwen"))
    assert "1 of 3" in qwen and "10.0 s" in qwen  # 20 s over 2 calls


def test_an_incomplete_model_is_reported_with_its_reason():
    md = render_models([ModelRun("openrouter:x/y:free", {}, failed_calls=50, note="rate limited (per day)")])
    row = next(line for line in md.splitlines() if line.startswith("| openrouter:x/y:free |"))
    assert "not completed" in row and "rate limited (per day)" in md


def test_compare_models_runs_each_model_on_the_same_sample(settings, tmp_path, monkeypatch):
    from careledger.devseed import GroundTruthClient
    from careledger.eval import __main__ as main
    from careledger.llm.gemini import NotConfigured

    class Refusing:
        model, schema_version = "refusing", "x"

        def __init__(self, engine):
            self.engine = engine

        def generate_json(self, **kw):  # noqa: ARG002
            raise NotConfigured("refused the key")

    def factory(spec):
        if spec == "gemini:good":
            return lambda engine, truths: GroundTruthClient(engine, truths)
        return lambda engine, truths: Refusing(engine)

    monkeypatch.setattr(main, "_client_factory", factory)
    monkeypatch.setattr(main, "OUT", tmp_path)
    monkeypatch.setattr(main, "eka_cases", lambda: [])
    md = main.compare_models(settings, ["gemini:good", "nim:refusing"], 2, 0, 0)
    good = next(line for line in md.splitlines() if line.startswith("| gemini:good |"))
    assert "| 2 |" in good and "not completed" not in good
    bad = next(line for line in md.splitlines() if line.startswith("| nim:refusing |"))
    assert "not completed" in bad
    assert (tmp_path / "MODELS.md").read_text(encoding="utf-8") == md


def test_no_per_slice_table_when_no_model_answered():
    md = render_models([ModelRun("nim:gone", {}, failed_calls=1, note="410 gone")])
    assert "Per slice" not in md


def test_seconds_per_call_counts_only_calls_that_answered():
    """A model whose failed calls were slow must not look slow, nor one whose failures were instant look fast."""
    run = ModelRun("m", {"Known layouts": [_doc(calls=10, latency=500.0)]}, failed_calls=8, ok_calls=2, ok_latency_s=20.0)
    row = next(line for line in render_models([run]).splitlines() if line.startswith("| m |"))
    assert "| 2 | 10.0 s | 8 |" in row
