"""A model-read client for OpenAI-compatible chat-completions endpoints (NVIDIA NIM, OpenRouter, Mistral).

Same call order and error taxonomy as Gemini (careledger.llm.client): temperature 0, JSON output, the page image
sent inline as base64, a 180 s timeout. The endpoint and the model are part of every cache key, and there is no
fallback between models or providers (decision 040).

json_mode: "json_schema" sends the schema as `response_format` (vLLM-based servers enforce it); "json_object" asks
for any JSON object and puts the schema in the prompt; "none" only puts the schema in the prompt.

max_image_bytes: some hosted models take inline images only up to ~180 KB. A page over the cap is sent as a JPEG,
shrunk until it fits. Grounding never uses the image (it checks the cited word ids), so this changes only what the
model sees; the cache key still hashes the original page.
"""
from __future__ import annotations

import base64
import io
import json
import re
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import httpx
from sqlalchemy.engine import Engine

from careledger.llm.client import CachedJsonClient
from careledger.llm.errors import (BadJson, Blocked, LlmError, NotConfigured, RateLimited, TimedOut, Truncated,
                                   Unavailable)
from careledger.llm.model_read import SCHEMA_VERSION

JSON_MODES = ("json_schema", "json_object", "none")
MAX_TOKENS = 32768
_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL)


def fit_image(image_png: bytes, max_bytes: int | None) -> tuple[str, bytes]:
    """(mime, bytes) to send: the PNG itself if it fits, else a JPEG shrunk until it does."""
    if not max_bytes or len(image_png) <= max_bytes:
        return "image/png", image_png
    from PIL import Image

    img = Image.open(io.BytesIO(image_png)).convert("RGB")
    scale = 1.0
    for quality in (85, 75, 65, 55, 45, 35, 35, 35, 35, 35):
        size = (max(1, int(img.width * scale)), max(1, int(img.height * scale)))
        out = io.BytesIO()
        img.resize(size).save(out, "JPEG", quality=quality, optimize=True)
        if out.tell() <= max_bytes:
            return "image/jpeg", out.getvalue()
        if quality <= 45:
            scale *= 0.8
    raise LlmError(f"page image could not be shrunk under {max_bytes} bytes")


FINISHED = ("stop", "eos", "end_turn")
REFUSED = (400, 401, 402, 403, 404, 410, 413)  # key, plan, model, parameters or page size: retrying cannot fix it


def _per_day(body: str) -> bool:
    low = body.lower()
    return "per-day" in low or "per day" in low or "per_day" in low


def _rate_limited(resp: httpx.Response, now: datetime) -> RateLimited:
    """When to try again: the provider's reset header (ms since the epoch, OpenRouter) or Retry-After (seconds or
    an HTTP date); a per-day limit with neither waits for the next UTC midnight."""
    per_day = _per_day(resp.text)
    wait = None
    reset = resp.headers.get("x-ratelimit-reset", "")
    if reset.isdigit():
        wait = datetime.fromtimestamp(int(reset) / (1000 if len(reset) > 11 else 1), timezone.utc) - now
    retry_after = resp.headers.get("retry-after", "")
    if wait is None and retry_after:
        try:
            wait = timedelta(seconds=float(retry_after))
        except ValueError:
            try:
                wait = parsedate_to_datetime(retry_after) - now
            except (TypeError, ValueError):
                wait = None
    if wait is None:
        tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=5, second=0, microsecond=0)
        wait = tomorrow - now if per_day else timedelta(seconds=60)
    return RateLimited(max(wait, timedelta(seconds=1)), per_day,
                       f"rate limited ({'per day' if per_day else 'per minute'}): {resp.text[:200]}")


class OpenAICompatClient(CachedJsonClient):
    def __init__(self, engine: Engine, *, model: str, base_url: str, api_key: str, json_mode: str = "json_schema",
                 timeout_s: float = 180.0, max_image_bytes: int | None = None, http_client: httpx.Client | None = None,
                 schema_version: str = SCHEMA_VERSION):
        if json_mode not in JSON_MODES:
            raise ValueError(f"json_mode must be one of {JSON_MODES}")
        super().__init__(engine, model=model, schema_version=schema_version)
        self.base_url, self.api_key, self.json_mode, self.timeout_s = base_url.rstrip("/"), api_key, json_mode, timeout_s
        self.max_image_bytes = max_image_bytes
        self.http = http_client or httpx.Client(timeout=timeout_s)

    def cache_config(self) -> dict:
        return {"endpoint": self.base_url, "temperature": 0, "json_mode": self.json_mode, "max_tokens": MAX_TOKENS,
                "max_image_bytes": self.max_image_bytes}

    def _body(self, image_png: bytes, prompt: str, schema: dict) -> dict:
        text = prompt
        if self.json_mode != "json_schema":
            text += "\nAnswer with ONE JSON object, and nothing else, that follows this JSON schema:\n" + json.dumps(schema)
        mime, data = fit_image(image_png, self.max_image_bytes)
        image = f"data:{mime};base64," + base64.b64encode(data).decode()
        body = {"model": self.model, "temperature": 0, "max_tokens": MAX_TOKENS,
                "messages": [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": image}},
                                                          {"type": "text", "text": text}]}]}
        if self.json_mode == "json_schema":
            body["response_format"] = {"type": "json_schema",
                                       "json_schema": {"name": "model_read", "schema": schema, "strict": False}}
        elif self.json_mode == "json_object":
            body["response_format"] = {"type": "json_object"}
        return body

    def _request(self, image_png: bytes, prompt: str, schema: dict, log: dict) -> dict:
        if not self.api_key:
            raise NotConfigured(f"no API key is set for {self.base_url}")
        start = time.perf_counter()
        try:
            resp = self.http.post(f"{self.base_url}/chat/completions", json=self._body(image_png, prompt, schema),
                                  headers={"Authorization": f"Bearer {self.api_key}"}, timeout=self.timeout_s)
        except httpx.TimeoutException as exc:
            raise TimedOut(f"no answer within {self.timeout_s:.0f} s") from exc
        except httpx.TransportError as exc:
            raise Unavailable(f"connection failed: {exc}") from exc
        log["latency"] = round(time.perf_counter() - start, 2)
        if resp.status_code == 429:
            raise _rate_limited(resp, datetime.now(timezone.utc))
        if resp.status_code in REFUSED:
            raise NotConfigured(f"{self.base_url} refused the key or model ({resp.status_code}): {resp.text[:300]}")
        if resp.status_code >= 500:
            raise Unavailable(f"{resp.status_code}: {resp.text[:300]}")
        if resp.status_code != 200:
            raise LlmError(f"client error {resp.status_code}: {resp.text[:300]}")
        try:
            payload = resp.json()
        except ValueError as exc:
            raise Unavailable(f"the endpoint did not answer with JSON: {resp.text[:200]}") from exc
        if not isinstance(payload, dict) or payload.get("error") or not payload.get("choices"):
            raise Unavailable(f"the provider reported an error: {resp.text[:300]}")  # OpenRouter: 200 + error body
        choice = payload["choices"][0]
        usage = payload.get("usage") or {}
        finish = choice.get("finish_reason") or "none"
        log.update(in_tok=usage.get("prompt_tokens"), out_tok=usage.get("completion_tokens"), finish=finish)
        if finish == "content_filter":
            raise Blocked(f"finish_reason={finish}")
        if finish == "length":
            raise Truncated(finish)
        if finish not in FINISHED:  # "error", none...: a provider fault, not an answer cut short
            raise Unavailable(f"finish_reason={finish}")
        content = (choice.get("message") or {}).get("content") or ""
        fenced = _FENCE.match(content)
        try:
            data = json.loads(fenced.group(1) if fenced else content)
        except json.JSONDecodeError as exc:
            raise BadJson(str(exc)) from exc
        if not isinstance(data, dict):
            raise BadJson("top-level JSON is not an object")
        return data
