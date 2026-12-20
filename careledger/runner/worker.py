"""Worker loop: claim a step, run its handler while heartbeating the lease, then complete or fail (fenced)."""
from __future__ import annotations

import logging
import os
import socket
import threading
import time
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.engine import Engine

from careledger import schema
from careledger.audit import _read_anchor, write_anchor
from careledger.runner.fencing import LeaseLost, StepHandled
from careledger.runner.handlers import HANDLERS, Handler
from careledger.runner.queue import Claim, claim, complete, dead_letter, extend, fail

log = logging.getLogger("careledger.worker")


def _heartbeat(engine: Engine, c: Claim, lease_seconds: int, stop: threading.Event) -> None:
    interval = max(lease_seconds / 3, 0.2)
    while not stop.wait(interval):
        try:
            if not extend(engine, c, lease_seconds):
                log.warning("step %s: lease lost; another worker holds it now", c.step_id)
                return  # our later writes will be fenced out
        except Exception:
            log.exception("step %s: heartbeat failed; retrying", c.step_id)


def _sync_anchor(engine: Engine, anchor: Path | None) -> None:
    """Update the audit anchor when worker steps (routing, grouping, give-ups) wrote newer audit events."""
    if anchor is None:
        return
    with engine.connect() as c:
        head = c.execute(select(schema.audit_events.c.id, schema.audit_events.c.hash)
                         .order_by(schema.audit_events.c.id.desc()).limit(1)).first()
    if head is not None and _read_anchor(anchor) != (head.id, head.hash):
        write_anchor(engine, anchor)


def run_once(engine: Engine, worker: str, handlers: dict[str, Handler] = HANDLERS, *,
             now: datetime | None = None, lease_seconds: int = 60, document_id=None,
             anchor: Path | None = None) -> bool:
    """Claim and process one step (of `document_id` only, if given). Returns False when nothing was ready."""
    try:
        c = claim(engine, worker, lease_seconds=lease_seconds, now=now, document_id=document_id)
        if c is None:
            return False
        handler = handlers.get(c.step)
        if handler is None:
            dead_letter(engine, c, f"unknown step '{c.step}': no worker can run it")
            return True
        stop = threading.Event()
        beat = threading.Thread(target=_heartbeat, args=(engine, c, lease_seconds, stop), daemon=True)
        beat.start()
        try:
            output = handler(engine, c)
        except (StepHandled, LeaseLost) as exc:
            stop.set()
            beat.join()
            if isinstance(exc, LeaseLost):
                log.warning("step %s attempt %s: lease lost mid-step; nothing written", c.step_id, c.attempt)
            return True
        except Exception as exc:  # noqa: BLE001 - any handler failure is recorded and retried
            stop.set()
            beat.join()
            fail(engine, c, repr(exc))
            return True
        stop.set()
        beat.join()
        if not complete(engine, c, output):
            log.warning("step %s attempt %s: finished after losing the lease; result discarded", c.step_id, c.attempt)
        return True
    finally:
        _sync_anchor(engine, anchor)


def run_forever(engine: Engine, worker: str, poll_seconds: float = 1.0, stop: threading.Event | None = None,
                handlers: dict[str, Handler] = HANDLERS, lease_seconds: int = 60, document_id=None,
                idle_hook=None, anchor: Path | None = None) -> None:
    """`idle_hook()` runs when no step is ready (the WhatsApp inbox); it returns how much work it did."""
    stop = stop or threading.Event()
    while not stop.is_set():
        try:
            busy = run_once(engine, worker, handlers, lease_seconds=lease_seconds, document_id=document_id,
                            anchor=anchor)
            if not busy and idle_hook is not None:
                busy = bool(idle_hook())
        except Exception:
            log.exception("worker loop error; retrying in %s s", poll_seconds)
            busy = False
        if not busy:
            stop.wait(poll_seconds)


def _test_handlers() -> dict[str, Handler]:
    def sleepy(engine, c):
        time.sleep(30)

    return {**HANDLERS, "sleepy": sleepy}


def main() -> None:
    from careledger.db import make_engine

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    from careledger.settings import resolve_database_url

    engine = make_engine(resolve_database_url())
    handlers = _test_handlers() if os.environ.get("CARELEDGER_TEST_HANDLERS") == "1" else HANDLERS
    worker = f"{socket.gethostname()}:{os.getpid()}"
    from careledger.runner.handlers import _data_dir

    only = os.environ.get("CARELEDGER_ONLY_DOCUMENT")  # the kill-worker demo's own worker process
    run_forever(engine, worker, handlers=handlers, lease_seconds=int(os.environ.get("CARELEDGER_LEASE_SECONDS", "60")),
                document_id=__import__("uuid").UUID(only) if only else None,
                idle_hook=None if only else _whatsapp_hook(engine), anchor=_data_dir() / "audit_anchor")


def _whatsapp_hook(engine):
    """Drain the WhatsApp inbox when there is nothing else to do (step 7). Media come from the simulator's store;
    live Meta media download is the stretch goal (decision 069). Built on first use, so a worker without the app
    settings still starts and processes steps; it then logs once and leaves the inbox alone."""
    state: dict = {}

    def hook() -> int:
        if "run" not in state:
            try:
                from careledger.settings import load_settings
                from careledger.sources.guard import SourceGuard
                from careledger.sources.manifest import load_manifest
                from careledger.whatsapp.inbox import (
                    FolderMedia,
                    OutboxMessenger,
                    process_inbox,
                )

                settings = load_settings()
                guard = SourceGuard(settings.qr_secret, load_manifest())
                media = FolderMedia(settings.data_dir / "whatsapp-sim" / "media")
                state["run"] = lambda: process_inbox(engine, settings, guard, media, OutboxMessenger())
            except Exception:
                log.warning("WhatsApp inbox disabled: settings are incomplete", exc_info=True)
                state["run"] = lambda: 0
        return state["run"]()

    return hook


if __name__ == "__main__":
    main()
