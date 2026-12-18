"""The one place the app talks to Gemini (design §5.1).

Order for every call: approved-source re-check → cache → call (temperature 0, JSON schema, 180 s timeout)
→ map failures to a small taxonomy the pipeline can act on → cache only complete answers → log the call.
There is no silent fallback to another model: that would change what the eval measures (decision 040).
"""
from __future__ import annotations

import hashlib
import json
import time
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import httpx2
from google.genai import errors
from sqlalchemy import insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Engine

from careledger import schema as tables
from careledger.llm.model_read import SCHEMA_VERSION

TIMEOUTS = (httpx.TimeoutException, httpx2.TimeoutException)  # google-genai 3.x uses httpx2 by default
GENERATION_CONFIG = {"temperature": 0, "response_mime_type": "application/json", "max_output_tokens": 32768}
BLOCK_REASONS = {"SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION", "IMAGE_SAFETY"}


class LlmError(Exception):
    outcome = "error"


class RateLimited(LlmError):
    outcome = "rate_limited"

    def __init__(self, retry_after: timedelta, per_day: bool, message: str = ""):
        super().__init__(message or f"rate limited ({'per day' if per_day else 'per minute'})")
        self.retry_after, self.per_day = retry_after, per_day


class NotConfigured(LlmError):
    """Gemini refused the key or the model (400/401/403/404), or no key is set: another attempt cannot fix it."""


class Unavailable(LlmError):
    outcome = "unavailable"


class TimedOut(LlmError):
    outcome = "timeout"


class Blocked(LlmError):
    outcome = "blocked"


class Truncated(LlmError):
    outcome = "truncated"

    def __init__(self, finish_reason: str):
        super().__init__(f"finish_reason={finish_reason}")
        self.finish_reason = finish_reason


class BadJson(LlmError):
    outcome = "bad_json"


class DemoMiss(LlmError):
    """Demo mode: this page was never recorded into the demo pack (decision 067)."""
    outcome = "demo_miss"


class SourceNotApproved(LlmError):
    outcome = "source_not_approved"


def _walk(obj):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from _walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v)


def _next_pacific_midnight(now: datetime) -> datetime:
    try:
        from zoneinfo import ZoneInfo

        tz = ZoneInfo("America/Los_Angeles")
    except Exception:  # noqa: BLE001 - no tz database: use PST
        tz = timezone(timedelta(hours=-8))
    local = now.astimezone(tz)
    return (local + timedelta(days=1)).replace(hour=0, minute=5, second=0, microsecond=0).astimezone(timezone.utc)


def _rate_limited(exc: errors.ClientError, now: datetime) -> RateLimited:
    blob = json.dumps(exc.details) if exc.details else str(exc)
    per_day = "PerDay" in blob or "per day" in blob.lower()
    delay = None
    for d in _walk(exc.details or {}):
        if str(d.get("@type", "")).endswith("RetryInfo") and str(d.get("retryDelay", "")).endswith("s"):
            try:
                delay = timedelta(seconds=float(d["retryDelay"][:-1]))
            except ValueError:
                pass
    if per_day:
        return RateLimited(max(delay or timedelta(0), _next_pacific_midnight(now) - now), True)
    return RateLimited(delay or timedelta(seconds=60), False)


class GeminiClient:
    def __init__(self, engine: Engine, *, model: str, api_key: str, sdk_client=None, timeout_ms: int = 180_000,
                 schema_version: str = SCHEMA_VERSION):
        self.engine, self.model, self.timeout_ms, self.schema_version = engine, model, timeout_ms, schema_version
        if sdk_client is None and api_key:
            from google import genai

            sdk_client = genai.Client(api_key=api_key)
        self.sdk = sdk_client

    def _cache_key(self, document_id, page_no, image_png: bytes, prompt: str) -> str:
        parts = [str(document_id), str(page_no), hashlib.sha256(image_png).hexdigest(), self.model,
                 hashlib.sha256(prompt.encode()).hexdigest(), self.schema_version,
                 json.dumps(GENERATION_CONFIG, sort_keys=True)]
        return hashlib.sha256("|".join(parts).encode()).hexdigest()

    def _log(self, *, document_id, page_no, step_attempt_id, cache_hit, outcome, latency=None, in_tok=None,
             out_tok=None, finish=None, error=None) -> None:
        with self.engine.begin() as c:
            c.execute(insert(tables.llm_calls).values(
                step_attempt_id=step_attempt_id, document_id=document_id, page_no=page_no, model=self.model,
                cache_hit=cache_hit, latency_s=latency, input_tokens=in_tok, output_tokens=out_tok,
                finish_reason=finish, outcome=outcome, error=error))

    def generate_json(self, *, document_id: uuid.UUID, page_no: int, image_png: bytes, prompt: str, schema: dict,
                      step_attempt_id: int | None) -> dict:
        from google.genai import types

        with self.engine.connect() as c:
            doc = c.execute(select(tables.documents.c.source_ok, tables.documents.c.source)
                            .where(tables.documents.c.id == document_id)).first()
        if doc is None or not doc.source_ok or doc.source not in ("synthetic", "public_dataset"):
            raise SourceNotApproved(f"document {document_id} is not from an approved source")

        key = self._cache_key(document_id, page_no, image_png, prompt)
        with self.engine.connect() as c:
            cached = c.execute(select(tables.llm_cache.c.response).where(tables.llm_cache.c.key == key)).scalar()
        log = dict(document_id=document_id, page_no=page_no, step_attempt_id=step_attempt_id)
        if cached is not None:
            self._log(**log, cache_hit=True, outcome="ok")
            return cached

        config = types.GenerateContentConfig(
            **GENERATION_CONFIG, response_json_schema=schema, http_options=types.HttpOptions(timeout=self.timeout_ms))
        contents = [types.Part.from_bytes(data=image_png, mime_type="image/png"), prompt]
        if self.sdk is None:
            raise NotConfigured("Gemini refused the key or model: no GEMINI_API_KEY is set")
        start = time.perf_counter()
        try:
            try:
                resp = self.sdk.models.generate_content(model=self.model, contents=contents, config=config)
            except errors.ClientError as exc:
                if exc.code == 429:
                    raise _rate_limited(exc, datetime.now(timezone.utc)) from exc
                if "SAFETY" in str(exc).upper() or "BLOCK" in str(exc).upper():
                    raise Blocked(str(exc)) from exc
                if exc.code in (400, 401, 403, 404):
                    raise NotConfigured(f"Gemini refused the key or model ({exc.code}): {exc}") from exc
                raise LlmError(f"client error {exc.code}: {exc}") from exc
            except errors.ServerError as exc:
                raise Unavailable(f"{exc.code}: {exc}") from exc
            except TIMEOUTS as exc:
                raise TimedOut(f"no answer within {self.timeout_ms / 1000:.0f} s") from exc
            latency = round(time.perf_counter() - start, 2)
            candidate = (resp.candidates or [None])[0]
            usage = getattr(resp, "usage_metadata", None)
            in_tok = getattr(usage, "prompt_token_count", None)
            out_tok = getattr(usage, "candidates_token_count", None)
            finish = getattr(getattr(candidate, "finish_reason", None), "name", None) if candidate else "NO_CANDIDATE"
            log.update(latency=latency, in_tok=in_tok, out_tok=out_tok, finish=finish)
            if candidate is None or finish in BLOCK_REASONS:
                raise Blocked(f"finish_reason={finish}")
            if finish != "STOP":
                raise Truncated(finish or "UNKNOWN")
            try:
                data = json.loads(resp.text)
            except (TypeError, json.JSONDecodeError) as exc:
                raise BadJson(str(exc)) from exc
            if not isinstance(data, dict):
                raise BadJson("top-level JSON is not an object")
        except LlmError as exc:
            self._log(**log, cache_hit=False, outcome=exc.outcome, error=str(exc)[:500])
            raise
        with self.engine.begin() as c:
            c.execute(pg_insert(tables.llm_cache).values(key=key, document_id=document_id, response=data, model=self.model)
                      .on_conflict_do_nothing(index_elements=["key"]))
        self._log(**log, cache_hit=False, outcome="ok")
        return data

