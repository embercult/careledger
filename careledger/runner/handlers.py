"""Step handlers: name -> function(engine, claim) returning an output reference (or None)."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Callable

from sqlalchemy.engine import Engine

from careledger.runner.queue import Claim

Handler = Callable[[Engine, Claim], "str | None"]


def _data_dir() -> Path:
    from dotenv import load_dotenv

    load_dotenv(Path(".env"))
    return Path(os.environ.get("CARELEDGER_DATA_DIR", "var"))


def noop(engine: Engine, claim: Claim) -> None:
    return None


def pages(engine: Engine, claim: Claim) -> str | None:
    from careledger.pipeline.pages import handle_pages

    return handle_pages(engine, claim, data_dir=_data_dir())


def _demo_slow(step: str) -> None:
    """Resilience demo only: hold a step open long enough to kill the worker mid-step (decision 067)."""
    if os.environ.get("CARELEDGER_DEMO_SLOW_STEP") == step:
        import time

        time.sleep(float(os.environ.get("CARELEDGER_DEMO_SLOW_S", "60")))


def words(engine: Engine, claim: Claim) -> str | None:
    from careledger.pipeline.words import handle_words

    _demo_slow("words")

    return handle_words(engine, claim, data_dir=_data_dir())


def _model_client(engine: Engine):
    _data_dir()  # loads .env
    if os.environ.get("CARELEDGER_DEMO") == "1":  # demo mode: replay recorded answers, never call Gemini (067)
        from careledger.demo.replay import ReplayClient

        return ReplayClient(engine, Path(os.environ.get("CARELEDGER_DEMO_PACK") or "demo/pack.jsonl"))
    from careledger.llm.providers import client_from_env

    return client_from_env(engine)  # LLM_PROVIDER / LLM_MODEL; Gemini Flash-Lite by default (039, 076)


def extract(engine: Engine, claim: Claim) -> str | None:
    from careledger.pipeline.extract import handle_extract

    return handle_extract(engine, claim, data_dir=_data_dir(), client_factory=_model_client)


def route(engine: Engine, claim: Claim) -> str | None:
    from careledger.route import handle_route

    return handle_route(engine, claim, data_dir=_data_dir())


HANDLERS: dict[str, Handler] = {"noop": noop, "pages": pages, "words": words, "extract": extract, "route": route}
