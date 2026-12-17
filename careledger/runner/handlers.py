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


def words(engine: Engine, claim: Claim) -> str | None:
    from careledger.pipeline.words import handle_words

    return handle_words(engine, claim, data_dir=_data_dir())


HANDLERS: dict[str, Handler] = {"noop": noop, "pages": pages, "words": words}
