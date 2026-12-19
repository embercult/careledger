"""The Gemini model-read client (design §5.1); the shared call order lives in careledger.llm.client.

Order for every call: approved-source re-check → cache → call (temperature 0, JSON schema, 180 s timeout)
→ map failures to a small taxonomy the pipeline can act on → cache only complete answers → log the call.
There is no silent fallback to another model: that would change what the eval measures (decision 040).
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone

import httpx
import httpx2
from google.genai import errors
from sqlalchemy.engine import Engine

from careledger.llm.client import CachedJsonClient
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


class GeminiClient(CachedJsonClient):
    def __init__(self, engine: Engine, *, model: str, api_key: str, sdk_client=None, timeout_ms: int = 180_000,
                 schema_version: str = SCHEMA_VERSION):
        super().__init__(engine, model=model, schema_version=schema_version)
        self.timeout_ms = timeout_ms
        if sdk_client is None and api_key:
            from google import genai

            sdk_client = genai.Client(api_key=api_key)
        self.sdk = sdk_client

    def cache_config(self) -> dict:
        return GENERATION_CONFIG  # unchanged since step 2: keeps earlier cached answers and the demo pack valid

    def _request(self, image_png: bytes, prompt: str, schema: dict, log: dict) -> dict:
        from google.genai import types

        if self.sdk is None:
            raise NotConfigured("Gemini refused the key or model: no GEMINI_API_KEY is set")
        config = types.GenerateContentConfig(
            **GENERATION_CONFIG, response_json_schema=schema, http_options=types.HttpOptions(timeout=self.timeout_ms))
        contents = [types.Part.from_bytes(data=image_png, mime_type="image/png"), prompt]
        start = time.perf_counter()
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
        finish = getattr(getattr(candidate, "finish_reason", None), "name", None) if candidate else "NO_CANDIDATE"
        log.update(latency=latency, in_tok=getattr(usage, "prompt_token_count", None),
                   out_tok=getattr(usage, "candidates_token_count", None), finish=finish)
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
        return data
