"""Migration 0009 (step 10): quota waits get their own attempt outcome; documents whose step gave up say so."""
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from tests.test_migration_0008 import _alembic

DB = "careledger_mig0009"


@pytest.fixture
def url_at_0008(db_url):
    admin = create_engine(make_url(db_url).set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)"))
        c.execute(text(f"CREATE DATABASE {DB}"))
    url = make_url(db_url).set(database=DB).render_as_string(hide_password=False)
    _alembic(url, "0008")
    yield url
    with admin.connect() as c:
        c.execute(text(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)"))
    admin.dispose()


def test_0009_moves_old_quota_waits_and_marks_given_up_documents(url_at_0008):
    doc = uuid.uuid4()
    eng = create_engine(url_at_0008)
    with eng.begin() as c:
        c.execute(text("INSERT INTO documents (id, channel, sha256, source, source_ok, status) "
                       "VALUES (:d, 'upload', :s, 'synthetic', true, 'processing')"), {"d": doc, "s": "b" * 64})
        sid = c.execute(text("INSERT INTO steps (document_id, step, status) VALUES (:d, 'extract', 'dead') "
                             "RETURNING id"), {"d": doc}).scalar()
        c.execute(text("INSERT INTO step_attempts (step_id, attempt, started_at, worker, outcome, error) VALUES "
                       "(:s, 1, now(), 'w', 'error', 'deferred: rate limited'), "
                       "(:s, 2, now(), 'w', 'error', 'boom')"), {"s": sid})
    eng.dispose()
    _alembic(url_at_0008, "0009")
    eng = create_engine(url_at_0008)
    with eng.connect() as c:
        outcomes = c.execute(text("SELECT outcome::text FROM step_attempts ORDER BY attempt")).scalars().all()
        status = c.execute(text("SELECT status::text FROM documents")).scalar()
    eng.dispose()
    assert outcomes == ["deferred", "error"] and status == "dead"
    _alembic(url_at_0008, "0008", down=True)
    eng = create_engine(url_at_0008)
    with eng.connect() as c:
        assert c.execute(text("SELECT outcome::text FROM step_attempts ORDER BY attempt")).scalars().all() == \
            ["error", "error"]
    eng.dispose()
