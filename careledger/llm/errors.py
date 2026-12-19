"""The model-read error taxonomy every client maps its failures to, whatever the provider (design §5.1).

The pipeline acts on the class: RateLimited waits, NotConfigured gives up at once, Unavailable / TimedOut retry
later, Truncated / Blocked / BadJson make a page unreadable after the one bounded re-ask (decision 030).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone


class LlmError(Exception):
    outcome = "error"


class RateLimited(LlmError):
    outcome = "rate_limited"

    def __init__(self, retry_after: timedelta, per_day: bool, message: str = ""):
        super().__init__(message or f"rate limited ({'per day' if per_day else 'per minute'})")
        self.retry_after, self.per_day = retry_after, per_day


class NotConfigured(LlmError):
    """The provider refused the key, the model or the request (400/401/403/404...), or no key or config is set: another attempt cannot fix it."""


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
