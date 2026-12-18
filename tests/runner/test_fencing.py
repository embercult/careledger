from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import insert, select, text

from careledger import schema
from careledger.runner.fencing import LeaseLost, fenced
from careledger.runner.queue import claim, defer, enqueue
from careledger.runner.requeue import requeue
from tests.runner.helpers import make_document

T0 = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)


def _enqueue(db, step="noop", **kw):
    doc = make_document(db)
    with db.begin() as c:
        return enqueue(c, doc, step, **kw), doc


def _step(db, sid):
    with db.connect() as c:
        return c.execute(select(schema.steps).where(schema.steps.c.id == sid)).one()


def test_fenced_commits_with_live_lease(db):
    sid, doc = _enqueue(db, run_after=T0)
    a = claim(db, "A", now=T0)
    with fenced(db, a) as c:
        c.execute(insert(schema.pages).values(document_id=doc, page_no=1, image_ref="r", width_px=1, height_px=1))
    with db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM pages")).scalar() == 1


def test_fenced_raises_after_takeover(db):
    sid, doc = _enqueue(db, run_after=T0)
    a = claim(db, "A", lease_seconds=60, now=T0)
    claim(db, "B", now=T0 + timedelta(seconds=61))
    with pytest.raises(LeaseLost):
        with fenced(db, a) as c:
            c.execute(insert(schema.pages).values(document_id=doc, page_no=1, image_ref="r", width_px=1, height_px=1))
    with db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM pages")).scalar() == 0


def test_defer_does_not_spend_an_attempt(db):
    sid, _ = _enqueue(db, run_after=T0)
    a = claim(db, "A", now=T0)
    assert defer(db, a, T0 + timedelta(seconds=60), "rate limited", now=T0) is True
    row = _step(db, sid)
    assert row.status == "queued" and row.attempts == 0 and row.deferrals == 1
    assert row.run_after == T0 + timedelta(seconds=60)
    with db.connect() as c:
        (att,) = c.execute(select(schema.step_attempts)).all()
    assert att.outcome == "deferred" and att.error.startswith("quota wait until") and att.error.endswith(": rate limited")


def test_requeue_revives_dead_steps(db):
    sid, _ = _enqueue(db, step="pages")
    with db.begin() as c:
        c.execute(text("UPDATE steps SET status='dead', attempts=5 WHERE id=:id"), {"id": sid})
    assert requeue(db, "pages") == 1
    row = _step(db, sid)
    assert row.status == "queued" and row.attempts == 0
