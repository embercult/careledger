"""python -m careledger.runner.requeue <step> [--status dead] — put steps back in the queue (e.g. step 1's
'pages' steps that dead-lettered before step 2 existed)."""
from __future__ import annotations

import argparse

from sqlalchemy import text
from sqlalchemy.engine import Engine


def requeue(engine: Engine, step: str, status: str = "dead") -> int:
    with engine.begin() as c:
        return c.execute(text("""
            UPDATE steps SET status = 'queued', attempts = 0, run_after = now(), last_error = NULL,
                             lease_token = NULL, lease_until = NULL
            WHERE step = :step AND status = CAST(:status AS step_status)"""), {"step": step, "status": status}).rowcount


def main(argv: list[str] | None = None) -> None:
    from careledger.db import make_engine
    from careledger.settings import resolve_database_url

    ap = argparse.ArgumentParser()
    ap.add_argument("step")
    ap.add_argument("--status", default="dead")
    args = ap.parse_args(argv)
    print(requeue(make_engine(resolve_database_url()), args.step, args.status), "steps requeued")


if __name__ == "__main__":
    main()
