"""Step handlers: name -> function(engine, claim) returning an output reference (or None)."""
from __future__ import annotations

from typing import Callable

from sqlalchemy.engine import Engine

from careledger.runner.queue import Claim

Handler = Callable[[Engine, Claim], "str | None"]


def noop(engine: Engine, claim: Claim) -> None:
    return None


def pages(engine: Engine, claim: Claim) -> None:
    # Queued by intake in step 1 so the pipeline's entry point exists; the work itself is step 2.
    raise NotImplementedError("pages: step 2")


HANDLERS: dict[str, Handler] = {"noop": noop, "pages": pages}
