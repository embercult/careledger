"""Local development Postgres 16 via pgserver (no Docker needed), stored in var/pg.

    python -m careledger.devdb start   # starts it (stays running) and prints DATABASE_URL
    python -m careledger.devdb url     # prints DATABASE_URL (starts it if needed)
    python -m careledger.devdb stop
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

from sqlalchemy.engine import make_url

PG_DIR = Path("var/pg")
RECOVERY_LIMIT_S = 120


def start_with_recovery(get_server, pgdata: Path, *, cleanup_mode, is_ready, sleep=time.sleep, now=time.monotonic,
                        say=print):
    """pgserver gives Postgres 10 s to start; crash recovery can take longer while Postgres keeps going in the
    background. Wait for it to report ready (up to RECOVERY_LIMIT_S), then connect. Never deletes the data folder."""
    crashed = (Path(pgdata) / "postmaster.pid").exists()
    try:
        return get_server(str(pgdata), cleanup_mode=cleanup_mode)
    except subprocess.TimeoutExpired:
        pass
    say(f"Postgres in {pgdata} is {'recovering after a crash' if crashed else 'slow to start'}; "
        f"waiting up to {RECOVERY_LIMIT_S} s")
    start = now()
    while now() - start < RECOVERY_LIMIT_S:
        if is_ready():
            return get_server(str(pgdata), cleanup_mode=cleanup_mode)
        sleep(2)
    raise SystemExit(f"Postgres in {pgdata} did not become ready within {RECOVERY_LIMIT_S} s; "
                     f"see {Path(pgdata) / 'log'} (nothing was deleted)")


def postgres_ready(pgdata: Path) -> bool:
    from pgserver.utils import PostmasterInfo

    info = PostmasterInfo.read_from_pgdata(Path(pgdata))
    return info is not None and info.is_running() and info.status == "ready"


def _server(cleanup_mode):
    import pgserver

    PG_DIR.mkdir(parents=True, exist_ok=True)
    pgdata = PG_DIR.resolve()
    return start_with_recovery(pgserver.get_server, pgdata, cleanup_mode=cleanup_mode,
                               is_ready=lambda: postgres_ready(pgdata))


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
