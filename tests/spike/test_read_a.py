from types import SimpleNamespace

import pytest
from google.genai import errors

from spike.read_a import read_page
from spike.run_read_a import run_pages
from spike.words import Word

IMG = "spike/out/pages/synth_basic_p1.png"
WORDS = [Word("w0", "Haemoglobin", 0, 100, 90, 110), Word("w1", "13.5g/dL", 120, 100, 170, 110)]


def _response(text: str, finish: str):
    return SimpleNamespace(
        text=text,
        candidates=[SimpleNamespace(finish_reason=SimpleNamespace(name=finish))],
        usage_metadata=SimpleNamespace(prompt_token_count=1000, candidates_token_count=200),
    )


class FakeClient:
    def __init__(self, response=None, error=None):
        self.calls = 0
        self.models = self
        self._response, self._error = response, error

    def generate_content(self, **kwargs):
        self.calls += 1
        if self._error:
            raise self._error
        return self._response


@pytest.fixture
def fake_client_max_tokens():
    return FakeClient(_response('{"rows": [{"label_raw": "Haem', "MAX_TOKENS"))


@pytest.fixture
def fake_client_429():
    err = errors.ClientError(429, {"error": {"code": 429, "message": "quota", "status": "RESOURCE_EXHAUSTED"}})
    return FakeClient(error=err)


def test_unapproved_source_raises():
    with pytest.raises(ValueError):
        read_page(IMG, WORDS, source_ok=False, client=FakeClient(), model="m")


def test_truncated_response_marked_failed(fake_client_max_tokens):
    result = read_page(IMG, WORDS, True, client=fake_client_max_tokens, model="m")
    assert result.ok is False and result.finish_reason == "MAX_TOKENS" and result.data is None


def test_complete_response_parsed():
    client = FakeClient(_response('{"doc_type": "lab_report", "rows": []}', "STOP"))
    result = read_page(IMG, WORDS, True, client=client, model="m")
    assert result.ok and result.data["doc_type"] == "lab_report" and result.input_tokens == 1000


def test_rate_limit_stops_run(fake_client_429):
    summary = run_pages([(IMG, WORDS), (IMG, WORDS)], fake_client_429, model="m")
    assert summary.stopped_on_429 is True and summary.calls_made == 1


class FlakyClient(FakeClient):
    """Raises 503 for the first `failures` calls, then returns a good response."""

    def __init__(self, failures: int):
        super().__init__(_response('{"doc_type": "lab_report", "rows": []}', "STOP"))
        self.failures = failures

    def generate_content(self, **kwargs):
        self.calls += 1
        if self.calls <= self.failures:
            raise errors.ServerError(503, {"error": {"code": 503, "message": "high demand", "status": "UNAVAILABLE"}})
        return self._response


def test_503_retried_then_succeeds():
    client = FlakyClient(failures=2)
    summary = run_pages([(IMG, WORDS)], client, model="m", sleep=lambda s: None)
    assert client.calls == 3 and summary.results[0]["result"].ok


def test_503_exhausted_records_error_and_continues():
    client = FlakyClient(failures=99)
    summary = run_pages([(IMG, WORDS), (IMG, WORDS)], client, model="m", sleep=lambda s: None)
    assert len(summary.results) == 2 and all(r["result"] is None for r in summary.results)
    assert summary.stopped_on_429 is False


class RecordingClient(FakeClient):
    def generate_content(self, **kwargs):
        self.kwargs = kwargs
        return super().generate_content(**kwargs)


def test_request_has_a_timeout():
    """Without a timeout one stuck call hung the spike run for 8 hours."""
    client = RecordingClient(_response('{"doc_type": "lab_report", "rows": []}', "STOP"))
    read_page(IMG, WORDS, True, client=client, model="m")
    timeout_ms = client.kwargs["config"].http_options.timeout
    assert timeout_ms is not None and 0 < timeout_ms <= 300_000


@pytest.mark.parametrize("module", ["httpx", "httpx2"])  # google-genai 3.11 uses httpx2 by default
def test_timeout_is_retried_then_recorded_and_run_continues(module):
    import importlib

    client = FakeClient(error=importlib.import_module(module).ReadTimeout("stuck"))
    summary = run_pages([(IMG, WORDS), (IMG, WORDS)], client, model="m", sleep=lambda s: None)
    assert client.calls == 8  # 4 attempts per page, both pages tried
    assert [r["result"] for r in summary.results] == [None, None]
    assert "timeout" in summary.results[0]["error"].lower()


def test_every_logged_call_names_model_and_time(tmp_path):
    import json

    log = tmp_path / "calls.jsonl"
    ok = FakeClient(_response('{"doc_type": "lab_report", "rows": []}', "STOP"))
    run_pages([(IMG, WORDS)], ok, model="m-ok", log_path=log)
    busy = FakeClient(error=errors.ServerError(503, {"error": {"code": 503, "message": "x", "status": "UNAVAILABLE"}}))
    run_pages([(IMG, WORDS)], busy, model="m-busy", log_path=log, sleep=lambda s: None)
    entries = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert len(entries) == 5  # 1 success + 4 failed attempts
    assert {e["model"] for e in entries} == {"m-ok", "m-busy"}
    assert all(e["ts"].startswith("20") for e in entries)
