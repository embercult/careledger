"""Shared fixtures: one embedded Postgres 16 (pgserver) and one migrated test database per session.

Creating or dropping a database on the Windows build takes ~2 s each, so tests share one database and
every table is truncated before each test that asks for `db` (milliseconds). Tests still commit for real,
so concurrency tests (SKIP LOCKED, advisory locks) behave as in production.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

PG_DIR = Path(os.environ.get("USERPROFILE", Path.home())) / ".careledger-pgtest"
TEST_DB = "careledger_test"


@pytest.fixture(scope="session")
def db_url() -> str:
    import pgserver

    from careledger.db import migrate

    from careledger.devdb import postgres_ready, start_with_recovery

    srv = start_with_recovery(pgserver.get_server, PG_DIR, cleanup_mode="stop",
                              is_ready=lambda: postgres_ready(PG_DIR))
    url = make_url(srv.get_uri()).set(drivername="postgresql+psycopg")
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        for setting in ("fsync", "synchronous_commit", "full_page_writes"):  # throwaway server
            c.execute(text(f"ALTER SYSTEM SET {setting} = off"))
        c.execute(text("SELECT pg_reload_conf()"))
        c.execute(text(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)"))
        c.execute(text(f"CREATE DATABASE {TEST_DB}"))
    admin.dispose()
    test_url = url.set(database=TEST_DB).render_as_string(hide_password=False)
    migrate(test_url)
    return test_url


@pytest.fixture(scope="session")
def _engine(db_url):
    from careledger.db import make_engine

    engine = make_engine(db_url)
    yield engine
    engine.dispose()


@pytest.fixture
def db(_engine):
    """The session's engine, with every application table emptied first."""
    with _engine.begin() as c:
        tables = [r[0] for r in c.execute(text(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'alembic_version'"))]
        if tables:
            # audit_events refuses TRUNCATE by trigger; tests run as superuser and switch triggers off
            # for this session only. Application connections never do this.
            c.execute(text("SET LOCAL session_replication_role = replica"))
            c.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"))
    from careledger.patients import seed_patients

    seed_patients(_engine)  # the migration seeds them; truncation removed them
    return _engine
