"""A scripted stand-in for the google-genai client: returns or raises the next scripted item."""
from __future__ import annotations

import json
from types import SimpleNamespace

from google.genai import errors


def response(data: dict | str, finish: str = "STOP", in_tok: int = 1000, out_tok: int = 300):
    text = data if isinstance(data, str) else json.dumps(data)
    return SimpleNamespace(text=text, candidates=[SimpleNamespace(finish_reason=SimpleNamespace(name=finish))],
                           usage_metadata=SimpleNamespace(prompt_token_count=in_tok, candidates_token_count=out_tok))


def quota_error(per_day: bool, retry_delay: str | None = "37s") -> errors.ClientError:
    quota = "GenerateRequestsPerDayPerProjectPerModel-FreeTier" if per_day else "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"
    details = [{"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": [{"quotaId": quota}]}]
    if retry_delay:
        details.append({"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": retry_delay})
    return errors.ClientError(429, {"error": {"code": 429, "message": "Quota exceeded", "status": "RESOURCE_EXHAUSTED",
                                              "details": details}})


class FakeSdk:
    def __init__(self, *script):
        self.script, self.calls, self.kwargs = list(script), 0, []
        self.models = self

    def push(self, *items):
        self.script.extend(items)

    def generate_content(self, **kwargs):
        self.calls += 1
        self.kwargs.append(kwargs)
        item = self.script.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item
