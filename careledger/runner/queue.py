"""The steps queue, in raw SQL (design §5.1).

A worker claims one ready step with FOR UPDATE SKIP LOCKED and gets a fresh lease_token. Every write that
finishes or reschedules the step is fenced on that token, so a worker whose lease expired (a "zombie")
cannot overwrite the result of the worker that took the step over.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

def _give_up(c: Connection, document_id, step: str, reason: str) -> None:
    """A step that gave up leaves its document "Could not be read", in the same transaction, with the reason."""
    from careledger.audit import append

    c.execute(text("UPDATE documents SET status = 'dead' WHERE id = :d AND status IN ('received', 'processing')"),
              {"d": document_id})
    append(c, actor="system", action="document.gave_up", entity_ref=f"document:{document_id}",
           document_id=document_id, reason=f"{step}: {reason}"[:500])


BACKOFF = (timedelta(seconds=10), timedelta(seconds=30), timedelta(minutes=2), timedelta(minutes=10))


@dataclass(frozen=True)
class Claim:
    step_id: int
    document_id: uuid.UUID
    step: str
    attempt: int
    lease_token: uuid.UUID


def _now(now: datetime | None) -> datetime:
    return now or datetime.now(timezone.utc)


def backoff_for(attempt: int) -> timedelta:
    return BACKOFF[min(attempt, len(BACKOFF)) - 1]


def enqueue(conn: Connection, document_id: uuid.UUID, step: str, *, run_after: datetime | None = None,
            max_attempts: int = 5) -> int:
    """Queue a step once per (document, step); returns its id whether new or existing."""
    conn.execute(text("""
        INSERT INTO steps (document_id, step, run_after, max_attempts)
        VALUES (:doc, :step, COALESCE(:run_after, now()), :max_attempts)
        ON CONFLICT (document_id, step) DO NOTHING"""),
                 {"doc": document_id, "step": step, "run_after": run_after, "max_attempts": max_attempts})
    return conn.execute(text("SELECT id FROM steps WHERE document_id = :doc AND step = :step"),
                        {"doc": document_id, "step": step}).scalar_one()


DEMO_CHANNEL = "demo"  # documents sent in by the demos (step 6) are worked only by the demo that sent them


def claim(engine: Engine, worker: str, *, lease_seconds: int = 60, now: datetime | None = None,
          document_id=None) -> Claim | None:
    """`document_id`: take only that document's steps (the demos). Without it, a worker never takes a demo's
    steps, so a demo and a normal worker on the same database cannot interfere (decision 067)."""
    now = _now(now)
    token = uuid.uuid4()
    scope = ("AND document_id = :doc" if document_id is not None else
             "AND NOT EXISTS (SELECT 1 FROM documents d WHERE d.id = steps.document_id AND d.channel = :demo)")
    with engine.begin() as c:
        while True:
            row = c.execute(text(f"""
                SELECT id, document_id, step, status, attempts, max_attempts FROM steps
                WHERE ((status = 'queued' AND run_after <= :now) OR (status = 'running' AND lease_until < :now))
                {scope}
                ORDER BY run_after, id
                FOR UPDATE SKIP LOCKED
                LIMIT 1"""), {"now": now, "doc": document_id, "demo": DEMO_CHANNEL}).first()
            if row is None:
                return None
            if row.status != "running":
                break
            # The previous holder's lease ran out (worker died or hung).
            c.execute(text("""
                UPDATE step_attempts SET outcome = 'lease_lost', ended_at = :now
                WHERE step_id = :id AND ended_at IS NULL"""), {"id": row.id, "now": now})
            if row.attempts < row.max_attempts:
                break
            # A step that keeps killing its workers would otherwise be re-claimed forever.
            c.execute(text("""
                UPDATE steps SET status = 'dead', lease_token = NULL, lease_until = NULL,
                                 last_error = 'lease lost on the final attempt (did the step kill its worker?)'
                WHERE id = :id"""), {"id": row.id})
            _give_up(c, row.document_id, row.step, "lease lost on the final attempt (did the step kill its worker?)")
        step = c.execute(text("""
            UPDATE steps SET status = 'running', attempts = attempts + 1, lease_token = :token,
                             lease_until = :until
            WHERE id = :id
            RETURNING id, document_id, step, attempts"""),
                         {"id": row.id, "token": token, "until": now + timedelta(seconds=lease_seconds)}).one()
        c.execute(text("""
            INSERT INTO step_attempts (step_id, attempt, started_at, worker)
            VALUES (:id, :attempt, :now, :worker)"""),
                  {"id": step.id, "attempt": step.attempts, "now": now, "worker": worker})
    return Claim(step.id, step.document_id, step.step, step.attempts, token)


def _close_attempt(c: Connection, claim_: Claim, outcome: str, error: str | None, now: datetime) -> None:
    c.execute(text("""
        UPDATE step_attempts SET outcome = :outcome, error = :error, ended_at = :now
        WHERE step_id = :id AND attempt = :attempt AND ended_at IS NULL"""),
              {"outcome": outcome, "error": error, "now": now, "id": claim_.step_id, "attempt": claim_.attempt})


def complete(engine: Engine, claim_: Claim, output_ref: str | None = None, *, now: datetime | None = None) -> bool:
    now = _now(now)
    with engine.begin() as c:
        done = c.execute(text("""
            UPDATE steps SET status = 'done', output_ref = :out, lease_token = NULL, lease_until = NULL,
                             last_error = NULL
            WHERE id = :id AND lease_token = :token AND status = 'running'
            RETURNING id"""), {"out": output_ref, "id": claim_.step_id, "token": claim_.lease_token}).first()
        if done is None:
            return False
        _close_attempt(c, claim_, "ok", None, now)
    return True


def fail(engine: Engine, claim_: Claim, error: str, *, now: datetime | None = None) -> bool:
    """Reschedule with backoff, or dead-letter once attempts reach max_attempts. Fenced."""
    now = _now(now)
    with engine.begin() as c:
        row = c.execute(text("""
            UPDATE steps SET
                status = CASE WHEN attempts >= max_attempts THEN 'dead'::step_status ELSE 'queued'::step_status END,
                run_after = :retry_at, last_error = :error, lease_token = NULL, lease_until = NULL
            WHERE id = :id AND lease_token = :token AND status = 'running'
            RETURNING status"""),
                        {"retry_at": now + backoff_for(claim_.attempt), "error": error, "id": claim_.step_id,
                         "token": claim_.lease_token}).first()
        if row is None:
            return False
        _close_attempt(c, claim_, "error", error, now)
        if row.status == "dead":
            _give_up(c, claim_.document_id, claim_.step, f"gave up after {claim_.attempt} attempts: {error}")
    return True


def extend(engine: Engine, claim_: Claim, lease_seconds: int = 60, *, now: datetime | None = None) -> bool:
    """Heartbeat: push the lease out. Fenced, so a zombie cannot revive its lease."""
    now = _now(now)
    with engine.begin() as c:
        row = c.execute(text("""
            UPDATE steps SET lease_until = :until
            WHERE id = :id AND lease_token = :token AND status = 'running'
            RETURNING id"""), {"until": now + timedelta(seconds=lease_seconds), "id": claim_.step_id,
                               "token": claim_.lease_token}).first()
    return row is not None


def defer(engine: Engine, claim_: Claim, until: datetime, reason: str, *, now: datetime | None = None) -> bool:
    """A quota wait: put the step back until `until` without spending an attempt. Fenced."""
    now = _now(now)
    why = f"quota wait until {until.isoformat()}: {reason}"
    with engine.begin() as c:
        row = c.execute(text("""
            UPDATE steps SET status = 'queued', run_after = :until, attempts = attempts - 1,
                             deferrals = deferrals + 1, lease_token = NULL, lease_until = NULL, last_error = :why,
                             quota_since = COALESCE(quota_since, :now)
            WHERE id = :id AND lease_token = :token AND status = 'running'
            RETURNING id"""), {"until": until, "why": why, "now": now, "id": claim_.step_id,
                                 "token": claim_.lease_token}).first()
        if row is None:
            return False
        _close_attempt(c, claim_, "deferred", why, now)
    return True


def dead_letter(engine: Engine, claim_: Claim, error: str, *, now: datetime | None = None) -> bool:
    """Give up on the step now, whatever attempts remain (for failures a retry cannot fix). Fenced."""
    now = _now(now)
    with engine.begin() as c:
        row = c.execute(text("""
            UPDATE steps SET status = 'dead', last_error = :error, lease_token = NULL, lease_until = NULL
            WHERE id = :id AND lease_token = :token AND status = 'running'
            RETURNING id"""), {"error": error, "id": claim_.step_id, "token": claim_.lease_token}).first()
        if row is None:
            return False
        _close_attempt(c, claim_, "error", error, now)
        _give_up(c, claim_.document_id, claim_.step, error)
    return True
