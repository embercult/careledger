"""Which model reads the pages: provider presets and the `provider:model` spec (decision 076).

The worker reads LLM_PROVIDER (default gemini) and LLM_MODEL (for gemini, GEMINI_MODEL still works; default
gemini-3.5-flash-lite, decision 039). The evaluation's model comparison takes specs like
`nim:qwen/qwen3.5-122b-a10b`. Each provider reads only its own key. Whatever the provider, only approved sources
are ever sent (careledger.llm.client).
"""
from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

from sqlalchemy.engine import Engine

from careledger.llm.errors import NotConfigured

DEFAULT_MODEL = "gemini-3.5-flash-lite"


@dataclass(frozen=True)
class Provider:
    key_env: str
    base_url: str | None = None  # None: Gemini's own SDK
    base_url_env: str | None = None
    json_mode: str = "none"
    json_mode_env: str | None = None
    max_image_bytes: int | None = None


PROVIDERS = {
    "gemini": Provider(key_env="GEMINI_API_KEY"),
    # Hosted NIM: inline images over ~180 KB need an asset upload on some models, and the hosted schemas do not
    # list response_format, so the schema goes in the prompt.
    "nim": Provider(key_env="NVIDIA_API_KEY", base_url="https://integrate.api.nvidia.com/v1", max_image_bytes=180_000),
    "openrouter": Provider(key_env="OPENROUTER_API_KEY", base_url="https://openrouter.ai/api/v1"),
    "mistral": Provider(key_env="MISTRAL_API_KEY", base_url="https://api.mistral.ai/v1", json_mode="json_object"),
    "openai_compat": Provider(key_env="OPENAI_COMPAT_API_KEY", base_url_env="OPENAI_COMPAT_BASE_URL",
                              json_mode_env="OPENAI_COMPAT_JSON_MODE"),
}


def parse_spec(spec: str) -> tuple[str, str]:
    """`nim:qwen/qwen3.5-122b-a10b` -> ("nim", "qwen/qwen3.5-122b-a10b"); a bare model id means Gemini."""
    if ":" not in spec:
        return "gemini", spec
    provider, model = spec.split(":", 1)
    if provider not in PROVIDERS:
        raise NotConfigured(f"unknown provider {provider!r}: use one of {', '.join(PROVIDERS)}")
    return provider, model


def make_client(engine: Engine, provider: str, model: str, *, env: Mapping[str, str] | None = None):
    env = os.environ if env is None else env
    p = PROVIDERS[provider]
    key = env.get(p.key_env, "")
    if provider == "gemini":
        from careledger.llm.gemini import GeminiClient

        return GeminiClient(engine, model=model, api_key=key)
    from careledger.llm.openai_compat import OpenAICompatClient

    base_url = p.base_url or env.get(p.base_url_env or "", "")
    if not base_url:
        raise NotConfigured(f"{p.base_url_env} is not set")
    json_mode = env.get(p.json_mode_env or "", "") or p.json_mode
    return OpenAICompatClient(engine, model=model, base_url=base_url, api_key=key, json_mode=json_mode,
                              max_image_bytes=p.max_image_bytes)


def client_from_env(engine: Engine, *, env: Mapping[str, str] | None = None):
    env = os.environ if env is None else env
    provider = env.get("LLM_PROVIDER") or "gemini"
    if provider not in PROVIDERS:
        raise NotConfigured(f"unknown LLM_PROVIDER {provider!r}: use one of {', '.join(PROVIDERS)}")
    model = env.get("LLM_MODEL") or (env.get("GEMINI_MODEL") if provider == "gemini" else "") or ""
    if not model:
        if provider != "gemini":
            raise NotConfigured(f"LLM_MODEL is not set for LLM_PROVIDER={provider}")
        model = DEFAULT_MODEL
    return make_client(engine, provider, model, env=env)
