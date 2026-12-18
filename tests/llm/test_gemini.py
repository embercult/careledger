from datetime import timedelta

import httpx
import httpx2
import pytest
from google.genai import errors
from sqlalchemy import select, text

from careledger import schema
from careledger.llm.gemini import (BadJson, Blocked, GeminiClient, RateLimited, SourceNotApproved, TimedOut, Truncated,
                                   Unavailable)
from careledger.llm.model_read import READ_A_SCHEMA, build_prompt
from careledger.words import Word
from tests.llm.fakes import FakeSdk, quota_error, response
from tests.runner.helpers import make_document

GOOD = {"doc_type": "lab_report", "rows": []}
PNG = b"\x89PNG fake page"


def _client(db, sdk, model="m1"):
    return GeminiClient(db, model=model, api_key="test", sdk_client=sdk)


def _call(client, doc, prompt="p", image=PNG, page=1):
    return client.generate_json(document_id=doc, page_no=page, image_png=image, prompt=prompt, schema=READ_A_SCHEMA,
                                step_attempt_id=None)


def _calls(db):
    with db.connect() as c:
        return c.execute(select(schema.llm_calls).order_by(schema.llm_calls.c.id)).all()


def test_unapproved_source_never_called(db):
    doc = make_document(db)
    with db.begin() as c:
        c.execute(text("UPDATE documents SET source_ok = false, source = 'none' WHERE id = :id"), {"id": doc})
    sdk = FakeSdk(response(GOOD))
    with pytest.raises(SourceNotApproved):
        _call(_client(db, sdk), doc)
    assert sdk.calls == 0


def test_cache_hit_skips_call(db):
    doc = make_document(db)
    sdk = FakeSdk(response(GOOD))
    client = _client(db, sdk)
    assert _call(client, doc) == GOOD
    assert _call(client, doc) == GOOD
    assert sdk.calls == 1
    assert [c.cache_hit for c in _calls(db)] == [False, True]


def test_cache_key_changes_with_prompt_model_image(db):
    doc = make_document(db)
    sdk = FakeSdk(*[response(GOOD) for _ in range(4)])
    _call(_client(db, sdk), doc)
    _call(_client(db, sdk), doc, prompt="other")
    _call(_client(db, sdk, model="m2"), doc)
    _call(_client(db, sdk), doc, image=b"\x89PNG other")
    assert sdk.calls == 4


def test_request_settings(db):
    doc = make_document(db)
    sdk = FakeSdk(response(GOOD))
    _call(_client(db, sdk), doc)
    cfg = sdk.kwargs[0]["config"]
    assert cfg.temperature == 0 and cfg.response_mime_type == "application/json"
    assert cfg.response_json_schema == READ_A_SCHEMA and cfg.http_options.timeout == 180_000


@pytest.mark.parametrize("item, expected, check", [
    (quota_error(per_day=False), RateLimited, lambda e: not e.per_day and e.retry_after == timedelta(seconds=37)),
    (quota_error(per_day=False, retry_delay=None), RateLimited, lambda e: e.retry_after == timedelta(seconds=60)),
    (quota_error(per_day=True), RateLimited, lambda e: e.per_day and timedelta(0) < e.retry_after <= timedelta(hours=25)),
    (errors.ServerError(503, {"error": {"code": 503, "message": "high demand", "status": "UNAVAILABLE"}}), Unavailable, None),
    (httpx2.ReadTimeout("stuck"), TimedOut, None),
    (httpx.ReadTimeout("stuck"), TimedOut, None),
    (response('{"rows": [', finish="MAX_TOKENS"), Truncated, lambda e: e.finish_reason == "MAX_TOKENS"),
    (response("", finish="SAFETY"), Blocked, None),
    (response("not json at all"), BadJson, None),
])
def test_error_taxonomy(db, item, expected, check):
    doc = make_document(db)
    with pytest.raises(expected) as info:
        _call(_client(db, FakeSdk(item)), doc)
    if check:
        assert check(info.value)


def test_failures_are_not_cached(db):
    doc = make_document(db)
    sdk = FakeSdk(response('{"rows": [', finish="MAX_TOKENS"), response(GOOD))
    client = _client(db, sdk)
    with pytest.raises(Truncated):
        _call(client, doc)
    assert _call(client, doc) == GOOD and sdk.calls == 2


def test_every_call_logged(db):
    doc = make_document(db)
    sdk = FakeSdk(errors.ServerError(503, {"error": {"code": 503, "message": "x", "status": "UNAVAILABLE"}}), response(GOOD))
    client = _client(db, sdk)
    with pytest.raises(Unavailable):
        _call(client, doc)
    _call(client, doc)
    calls = _calls(db)
    assert [c.outcome for c in calls] == ["unavailable", "ok"] and calls[1].input_tokens == 1000
    assert all(c.model == "m1" and c.document_id == doc for c in calls)


def test_retry_prompt_lists_reasons():
    words = [Word("w0", "Haemoglobin", 0, 0, 1, 1), Word("w17", "gm/md", 0, 0, 1, 1)]
    first = build_prompt(words, None)
    assert "[w0] Haemoglobin" in first and "DATA" in first and "previous answer" not in first
    retry = build_prompt(words, [{"row": 0, "label": "Haemoglobin", "reasons": ["value_mismatch"], "cited": "w17 'gm/md'"}])
    assert "previous answer" in retry and "value_mismatch" in retry and "w17 'gm/md'" in retry


def test_unapproved_source_never_reads_the_cache(db):
    doc = make_document(db)
    sdk = FakeSdk(response(GOOD))
    client = _client(db, sdk)
    _call(client, doc)  # cached while approved
    with db.begin() as c:
        c.execute(text("UPDATE documents SET source_ok = false WHERE id = :id"), {"id": doc})
    with pytest.raises(SourceNotApproved):
        _call(client, doc)
    assert sdk.calls == 1


def test_model_read_schema_id_is_in_the_cache_key():
    # Step 9 renamed the schema id; an answer cached under the old id must be a miss, never a wrong hit.
    from careledger.llm.gemini import GeminiClient

    a = GeminiClient(None, model="m", api_key="x", sdk_client=object())
    b = GeminiClient(None, model="m", api_key="x", sdk_client=object(), schema_version="read_a/1")  # vocabulary: old name on purpose
    assert a.schema_version == "model_read/2"
    assert a._cache_key("d", 1, b"png", "p") != b._cache_key("d", 1, b"png", "p")
