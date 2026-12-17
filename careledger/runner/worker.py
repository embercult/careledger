"""Worker loop: claim a step, run its handler while heartbeating the lease, then complete or fail (fenced)."""
from __future__ import annotations

import os
import socket
import threading
import time
from datetime import datetime

from sqlalchemy.engine import Engine

from careledger.runner.handlers import HANDLERS, Handler
from careledger.runner.queue import Claim, claim, complete, extend, fail


def _heartbeat(engine: Engine, c: Claim, lease_seconds: int, stop: threading.Event) -> None:
    interval = max(lease_seconds / 3, 0.2)
    while not stop.wait(interval):
        if not extend(engine, c, lease_seconds):
            return  # lease lost: someone else holds the step now; our writes will be fenced out


def run_once(engine: Engine, worker: str, handlers: dict[str, Handler] = HANDLERS, *,
             now: datetime | None = None, lease_seconds: int = 60) -> bool:
    """Claim and process one step. Returns False when nothing was ready."""
    c = claim(engine, worker, lease_seconds=lease_seconds, now=now)
    if c is None:
        return False
    handler = handlers.get(c.step)
    if handler is None:
        fail(engine, c, f"unknown step '{c.step}'")
        return True
    stop = threading.Event()
    beat = threading.Thread(target=_heartbeat, args=(engine, c, lease_seconds, stop), daemon=True)
    beat.start()
    try:
        output = handler(engine, c)
    except Exception as exc:  # noqa: BLE001 - any handler failure is recorded and retried
        stop.set()
        beat.join()
        fail(engine, c, repr(exc))
        return True
    stop.set()
    beat.join()
    complete(engine, c, output)
    return True


def run_forever(engine: Engine, worker: str, poll_seconds: float = 1.0, stop: threading.Event | None = None,
                handlers: dict[str, Handler] = HANDLERS, lease_seconds: int = 60) -> None:
    stop = stop or threading.Event()
    while not stop.is_set():
        if not run_once(engine, worker, handlers, lease_seconds=lease_seconds):
            stop.wait(poll_seconds)


def _test_handlers() -> dict[str, Handler]:
    def sleepy(engine, c):
        time.sleep(30)

    return {**HANDLERS, "sleepy": sleepy}


def main() -> None:
    from careledger.db import make_engine

    from careledger.settings import resolve_database_url

    engine = make_engine(resolve_database_url())
    handlers = _test_handlers() if os.environ.get("CARELEDGER_TEST_HANDLERS") == "1" else HANDLERS
    worker = f"{socket.gethostname()}:{os.getpid()}"
    run_forever(engine, worker, handlers=handlers,
                lease_seconds=int(os.environ.get("CARELEDGER_LEASE_SECONDS", "60")))


if __name__ == "__main__":
    main()
