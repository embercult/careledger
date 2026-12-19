"""Choosing the model-read client from config: provider presets and the `provider:model` spec."""
import pytest

from careledger.llm.gemini import NotConfigured

from careledger.llm.gemini import GeminiClient
from careledger.llm.openai_compat import OpenAICompatClient
from careledger.llm.providers import PROVIDERS, client_from_env, make_client, parse_spec


def test_parse_spec():
    assert parse_spec("nim:qwen/qwen3.5-122b-a10b") == ("nim", "qwen/qwen3.5-122b-a10b")
    assert parse_spec("gemini-3.5-flash-lite") == ("gemini", "gemini-3.5-flash-lite")
    with pytest.raises(NotConfigured, match="unknown provider"):
        parse_spec("nope:model")


def test_nim_preset(db):
    client = make_client(db, "nim", "qwen/qwen3.5-122b-a10b", env={"NVIDIA_API_KEY": "k"})
    assert isinstance(client, OpenAICompatClient)
    assert client.base_url == "https://integrate.api.nvidia.com/v1" and client.api_key == "k"
    assert client.json_mode == "none" and client.max_image_bytes == 180_000
    assert client.model == "qwen/qwen3.5-122b-a10b"


def test_generic_openai_compat_reads_its_settings(db):
    env = {"OPENAI_COMPAT_BASE_URL": "https://x.test/v1/", "OPENAI_COMPAT_API_KEY": "k",
           "OPENAI_COMPAT_JSON_MODE": "json_object"}
    client = make_client(db, "openai_compat", "some/model", env=env)
    assert client.base_url == "https://x.test/v1" and client.json_mode == "json_object"


def test_gemini_preset(db):
    client = make_client(db, "gemini", "gemini-3.5-flash-lite", env={"GEMINI_API_KEY": ""})
    assert isinstance(client, GeminiClient) and client.model == "gemini-3.5-flash-lite"


def test_worker_default_is_gemini_flash_lite(db):
    client = client_from_env(db, env={})
    assert isinstance(client, GeminiClient) and client.model == "gemini-3.5-flash-lite"


def test_worker_follows_llm_provider_and_model(db):
    client = client_from_env(db, env={"LLM_PROVIDER": "nim", "LLM_MODEL": "meta/llama-4-maverick-17b-128e-instruct",
                                      "NVIDIA_API_KEY": "k"})
    assert isinstance(client, OpenAICompatClient) and client.model == "meta/llama-4-maverick-17b-128e-instruct"


def test_worker_keeps_gemini_model_for_gemini(db):
    assert client_from_env(db, env={"GEMINI_MODEL": "gemini-3.8-flash"}).model == "gemini-3.8-flash"


def test_every_provider_names_its_key():
    assert all(p.key_env for p in PROVIDERS.values())


@pytest.mark.parametrize("env, message", [
    ({"LLM_PROVIDER": "nope"}, "unknown LLM_PROVIDER"),
    ({"LLM_PROVIDER": "nim"}, "LLM_MODEL is not set"),
    ({"LLM_PROVIDER": "openai_compat", "LLM_MODEL": "m"}, "OPENAI_COMPAT_BASE_URL is not set"),
])
def test_config_errors_are_not_configured(db, env, message):
    """A worker step turns NotConfigured into an immediate give-up (decision 075), so config errors must be one."""
    with pytest.raises(NotConfigured, match=message):
        client_from_env(db, env=env)
