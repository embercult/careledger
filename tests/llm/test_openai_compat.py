"""The OpenAI-compatible client (NVIDIA NIM, OpenRouter, Mistral): same order and error taxonomy as Gemini."""
import base64
import json
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select, text

from careledger import schema
from careledger.llm.gemini import (BadJson, Blocked, NotConfigured, RateLimited, SourceNotApproved, TimedOut,
                                   Truncated, Unavailable)
from careledger.llm.model_read import READ_A_SCHEMA
from careledger.llm.openai_compat import OpenAICompatClient
from tests.runner.helpers import make_document

GOOD = {"doc_type": "lab_report", "rows": []}
PNG = b"\x89PNG fake page"
BASE = "https://example.test/v1"


def completion(content: str, finish: str = "stop", prompt_tokens: int = 900, completion_tokens: int = 200):
    return {"choices": [{"message": {"role": "assistant", "content": content}, "finish_reason": finish}],
            "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens}}


class Script:
    """A scripted HTTP server: each request gets the next item (a response or an exception)."""

    def __init__(self, *items):
        self.items, self.requests = list(items), []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        item = self.items.pop(0)
        if isinstance(item, BaseException):
            raise item
        if isinstance(item, httpx.Response):
            return item
        return httpx.Response(200, json=item)


def _client(db, script, model="vendor/vision-1", json_mode="json_schema", base_url=BASE, api_key="test"):
    http = httpx.Client(transport=httpx.MockTransport(script))
    return OpenAICompatClient(db, model=model, base_url=base_url, api_key=api_key, json_mode=json_mode,
                              http_client=http)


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
    script = Script(completion(json.dumps(GOOD)))
    with pytest.raises(SourceNotApproved):
        _call(_client(db, script), doc)
    assert script.requests == []


def test_request_shape(db):
    doc = make_document(db)
    script = Script(completion(json.dumps(GOOD)))
    assert _call(_client(db, script), doc, prompt="read this") == GOOD
    req = script.requests[0]
    assert str(req.url) == f"{BASE}/chat/completions"
    assert req.headers["authorization"] == "Bearer test"
    body = json.loads(req.content)
    assert body["model"] == "vendor/vision-1" and body["temperature"] == 0
    assert body["response_format"]["type"] == "json_schema"
    assert body["response_format"]["json_schema"]["schema"] == READ_A_SCHEMA
    parts = body["messages"][0]["content"]
    image = next(p for p in parts if p["type"] == "image_url")["image_url"]["url"]
    assert image == "data:image/png;base64," + base64.b64encode(PNG).decode()
    assert next(p for p in parts if p["type"] == "text")["text"].startswith("read this")


def test_json_object_mode_puts_the_schema_in_the_prompt(db):
    doc = make_document(db)
    script = Script(completion(json.dumps(GOOD)))
    _call(_client(db, script, json_mode="json_object"), doc, prompt="read this")
    body = json.loads(script.requests[0].content)
    assert body["response_format"] == {"type": "json_object"}
    prompt = next(p for p in body["messages"][0]["content"] if p["type"] == "text")["text"]
    assert '"collection_date_ids"' in prompt


def test_cache_hit_skips_call_and_key_has_model_and_endpoint(db):
    doc = make_document(db)
    script = Script(*[completion(json.dumps(GOOD)) for _ in range(3)])
    assert _call(_client(db, script), doc) == GOOD
    assert _call(_client(db, script), doc) == GOOD
    assert len(script.requests) == 1
    _call(_client(db, script, model="vendor/vision-2"), doc)
    _call(_client(db, script, base_url="https://other.test/v1"), doc)
    assert len(script.requests) == 3
    assert [c.cache_hit for c in _calls(db)] == [False, True, False, False]


def test_fenced_json_is_accepted(db):
    doc = make_document(db)
    script = Script(completion("```json\n" + json.dumps(GOOD) + "\n```"))
    assert _call(_client(db, script), doc) == GOOD


def _status(code, body=None, headers=None):
    return httpx.Response(code, json=body or {"error": {"message": "x"}}, headers=headers or {})


@pytest.mark.parametrize("item, expected, check", [
    (_status(429, headers={"retry-after": "12"}), RateLimited,
     lambda e: not e.per_day and e.retry_after == timedelta(seconds=12)),
    (_status(429), RateLimited, lambda e: not e.per_day and e.retry_after == timedelta(seconds=60)),
    (_status(429, {"error": {"message": "Rate limit exceeded: free-models-per-day"}}), RateLimited,
     lambda e: e.per_day and e.retry_after > timedelta(minutes=5)),
    (_status(401), NotConfigured, None),
    (_status(404), NotConfigured, None),
    (_status(410), NotConfigured, None),  # the model reached its end of life
    (_status(503), Unavailable, None),
    (_status(400), NotConfigured, None),  # bad model id or unsupported parameter: retrying cannot fix it
    (_status(402), NotConfigured, None),  # no plan or credits (Mistral without a subscription)
    (_status(413), NotConfigured, None),  # page too large for this endpoint
    (completion("", finish="error"), Unavailable, None),  # a provider fault, not a truncated answer
    (httpx.Response(200, json={"error": {"message": "upstream failed", "code": 502}}), Unavailable, None),
    (httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]}), Unavailable, None),  # no finish reason
    (_status(500), Unavailable, None),
    (httpx.ReadTimeout("stuck"), TimedOut, None),
    (completion('{"rows": [', finish="length"), Truncated, lambda e: e.finish_reason == "length"),
    (completion("", finish="content_filter"), Blocked, None),
    (completion("not json at all"), BadJson, None),
    (completion("[1, 2]"), BadJson, None),
])
def test_error_taxonomy(db, item, expected, check):
    doc = make_document(db)
    with pytest.raises(expected) as info:
        _call(_client(db, Script(item)), doc)
    if check:
        assert check(info.value)


def test_missing_key_is_not_configured(db):
    doc = make_document(db)
    script = Script(completion(json.dumps(GOOD)))
    with pytest.raises(NotConfigured):
        _call(_client(db, script, api_key=""), doc)
    assert script.requests == []


def test_failures_are_not_cached_and_every_call_is_logged(db):
    doc = make_document(db)
    script = Script(_status(503), completion(json.dumps(GOOD)))
    client = _client(db, script)
    with pytest.raises(Unavailable):
        _call(client, doc)
    assert _call(client, doc) == GOOD and len(script.requests) == 2
    calls = _calls(db)
    assert [c.outcome for c in calls] == ["unavailable", "ok"]
    assert calls[1].input_tokens == 900 and calls[1].output_tokens == 200 and calls[1].finish_reason == "stop"
    assert all(c.model == "vendor/vision-1" and c.document_id == doc for c in calls)


def _big_png(side=1600) -> bytes:
    import io
    import random

    from PIL import Image

    rnd = random.Random(1)
    img = Image.new("RGB", (side, side), "white")
    px = img.load()
    for _ in range(side * side // 4):  # noise so the PNG is large
        px[rnd.randrange(side), rnd.randrange(side)] = (rnd.randrange(256),) * 3
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


def test_large_page_is_sent_as_a_jpeg_under_the_cap(db):
    doc = make_document(db)
    png = _big_png()
    assert len(png) > 180_000
    script = Script(completion(json.dumps(GOOD)))
    http = httpx.Client(transport=httpx.MockTransport(script))
    client = OpenAICompatClient(db, model="vendor/vision-1", base_url=BASE, api_key="test", json_mode="none",
                                max_image_bytes=180_000, http_client=http)
    _call(client, doc, image=png)
    parts = json.loads(script.requests[0].content)["messages"][0]["content"]
    url = next(p for p in parts if p["type"] == "image_url")["image_url"]["url"]
    assert url.startswith("data:image/jpeg;base64,")
    assert len(base64.b64decode(url.split(",", 1)[1])) <= 180_000
    assert "response_format" not in json.loads(script.requests[0].content)


def test_small_page_is_sent_unchanged_under_the_cap(db):
    doc = make_document(db)
    script = Script(completion(json.dumps(GOOD)))
    http = httpx.Client(transport=httpx.MockTransport(script))
    client = OpenAICompatClient(db, model="vendor/vision-1", base_url=BASE, api_key="test",
                                max_image_bytes=180_000, http_client=http)
    _call(client, doc)
    parts = json.loads(script.requests[0].content)["messages"][0]["content"]
    assert next(p for p in parts if p["type"] == "image_url")["image_url"]["url"].startswith("data:image/png;base64,")


def test_per_day_limit_waits_for_the_providers_reset_header(db):
    """OpenRouter resets at UTC midnight and says when in X-RateLimit-Reset (ms); Pacific midnight is Gemini's."""
    from datetime import datetime, timezone

    doc = make_document(db)
    reset = datetime.now(timezone.utc) + timedelta(hours=3)
    resp = _status(429, {"error": {"message": "Rate limit exceeded: free-models-per-day"}},
                   headers={"x-ratelimit-reset": str(int(reset.timestamp() * 1000))})
    with pytest.raises(RateLimited) as info:
        _call(_client(db, Script(resp)), doc)
    assert info.value.per_day and abs(info.value.retry_after - timedelta(hours=3)) < timedelta(minutes=1)


def test_retry_after_as_an_http_date_is_honoured(db):
    from datetime import datetime, timezone
    from email.utils import format_datetime

    doc = make_document(db)
    when = format_datetime(datetime.now(timezone.utc) + timedelta(seconds=300), usegmt=True)
    with pytest.raises(RateLimited) as info:
        _call(_client(db, Script(_status(429, headers={"retry-after": when}))), doc)
    assert not info.value.per_day and timedelta(seconds=240) < info.value.retry_after <= timedelta(seconds=300)
