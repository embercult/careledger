"""Lease-fenced transactions for handlers: a worker that lost its lease cannot write anything."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from careledger.runner.queue import Claim


class LeaseLost(Exception):
    """This worker's lease on the step expired and another worker holds it; nothing was written."""


class StepHandled(Exception):
    """Raised by a handler that already rescheduled (defer) or dead-lettered its own step; the worker leaves
    the step as the handler set it."""


@contextmanager
def fenced(engine: Engine, claim: Claim) -> Iterator[Connection]:
    """A transaction that first locks the step row and checks our lease token; commits on clean exit."""
    with engine.begin() as conn:
        ok = conn.execute(text("""
            SELECT 1 FROM steps WHERE id = :id AND lease_token = :token AND status = 'running' FOR UPDATE"""),
                          {"id": claim.step_id, "token": claim.lease_token}).first()
        if ok is None:
            raise LeaseLost(f"step {claim.step_id}: lease lost")
        yield conn
