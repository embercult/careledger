"""python -m careledger.runner.requeue <step> [--status dead] [--document ID] — put steps back in the queue, with
their attempts and quota waits reset, and their documents back to being read."""
from __future__ import annotations

import argparse

from sqlalchemy import text
from sqlalchemy.engine import Engine


def requeue(engine: Engine, step: str, status: str = "dead", *, document_id=None) -> int:
    scope = "AND document_id = :doc" if document_id is not None else ""
    with engine.begin() as c:
        docs = c.execute(text(f"""
            UPDATE steps SET status = 'queued', attempts = 0, deferrals = 0, quota_since = NULL, run_after = now(),
                             last_error = NULL,
                             lease_token = NULL, lease_until = NULL
            WHERE step = :step AND status = CAST(:status AS step_status) {scope}
            RETURNING document_id"""), {"step": step, "status": status, "doc": document_id}).scalars().all()
        if docs:
            c.execute(text("UPDATE documents SET status = 'processing' WHERE id = ANY(:d) AND status = 'dead'"),
                      {"d": list(docs)})
        return len(docs)


def main(argv: list[str] | None = None) -> None:
    from careledger.db import make_engine
    from careledger.settings import resolve_database_url

    ap = argparse.ArgumentParser()
    ap.add_argument("step")
    ap.add_argument("--status", default="dead")
    ap.add_argument("--document", help="only this document's step")
    args = ap.parse_args(argv)
    print(requeue(make_engine(resolve_database_url()), args.step, args.status, document_id=args.document),
          "steps requeued")


if __name__ == "__main__":
    main()
