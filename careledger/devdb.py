"""Local development Postgres 16 via pgserver (no Docker needed), stored in var/pg.

    python -m careledger.devdb start   # starts it (stays running) and prints DATABASE_URL
    python -m careledger.devdb url     # prints DATABASE_URL (starts it if needed)
    python -m careledger.devdb stop
"""
from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy.engine import make_url

PG_DIR = Path("var/pg")


def _server(cleanup_mode):
    import pgserver

    PG_DIR.mkdir(parents=True, exist_ok=True)
    return pgserver.get_server(str(PG_DIR.resolve()), cleanup_mode=cleanup_mode)


def database_url() -> str:
    srv = _server(None)  # None: leave it running when this process exits
    srv.psql("SELECT 1")
    exists = srv.psql("SELECT 1 FROM pg_database WHERE datname = 'careledger'")
    if "(1 row)" not in exists:
        srv.psql("CREATE DATABASE careledger")
    return make_url(srv.get_uri()).set(drivername="postgresql+psycopg", database="careledger") \
        .render_as_string(hide_password=False)


def main(argv: list[str]) -> None:
    cmd = argv[0] if argv else "url"
    if cmd in ("start", "url"):
        print(database_url())
    elif cmd == "stop":
        _server("stop").cleanup()
        print("stopped")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
