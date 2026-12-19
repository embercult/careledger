import threading
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from careledger import schema
from careledger.runner.queue import claim, complete, enqueue, extend, fail
from tests.runner.helpers import make_document

T0 = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)


def _step(db, step_id):
    with db.connect() as c:
        return c.execute(select(schema.steps).where(schema.steps.c.id == step_id)).one()


def _attempts(db, step_id):
    with db.connect() as c:
        return c.execute(select(schema.step_attempts).where(schema.step_attempts.c.step_id == step_id)
                         .order_by(schema.step_attempts.c.attempt)).all()


def _enqueue(db, step="noop", **kw):
    doc = make_document(db)
    with db.begin() as c:
        return enqueue(c, doc, step, **kw)


def test_enqueue_is_idempotent(db):
    doc = make_document(db)
    with db.begin() as c:
        a = enqueue(c, doc, "pages")
        b = enqueue(c, doc, "pages")
    assert a == b
    with db.connect() as c:
        assert c.execute(select(schema.steps)).all().__len__() == 1


def test_claim_takes_oldest_ready_and_skips_future(db):
    _enqueue(db, run_after=T0 + timedelta(hours=1))
    ready = _enqueue(db, run_after=T0 - timedelta(seconds=1))
    got = claim(db, "w1", now=T0)
    assert got is not None and got.step_id == ready and got.attempt == 1
    assert claim(db, "w1", now=T0) is None


def test_two_claimers_get_different_steps(db):
    _enqueue(db, run_after=T0)
    _enqueue(db, run_after=T0)
    barrier, got = threading.Barrier(2), []

    def worker(name):
        barrier.wait()
        got.append(claim(db, name, now=T0))

    threads = [threading.Thread(target=worker, args=(n,)) for n in ("a", "b")]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert None not in got and got[0].step_id != got[1].step_id


def test_complete_marks_done_and_records_attempt(db):
    sid = _enqueue(db, run_after=T0)
    c = claim(db, "w1", now=T0)
    assert complete(db, c, output_ref="out/1") is True
    row = _step(db, sid)
    assert row.status == "done" and row.output_ref == "out/1" and row.lease_token is None
    (a,) = _attempts(db, sid)
    assert a.outcome == "ok" and a.ended_at is not None and a.worker == "w1"


def test_expired_lease_is_reclaimed(db):
    sid = _enqueue(db, run_after=T0)
    claim(db, "A", lease_seconds=60, now=T0)
    assert claim(db, "B", now=T0 + timedelta(seconds=59)) is None
    b = claim(db, "B", now=T0 + timedelta(seconds=61))
    assert b.step_id == sid and b.attempt == 2
    first, second = _attempts(db, sid)
    assert first.outcome == "lease_lost" and second.worker == "B" and second.outcome is None


def test_zombie_completion_is_fenced_out(db):
    sid = _enqueue(db, run_after=T0)
    a = claim(db, "A", lease_seconds=60, now=T0)
    b = claim(db, "B", now=T0 + timedelta(seconds=61))
    assert complete(db, a) is False
    row = _step(db, sid)
    assert row.status == "running" and row.lease_token == b.lease_token
    assert fail(db, a, "late") is False and extend(db, a) is False
    assert complete(db, b) is True
    assert _step(db, sid).status == "done"


def test_fail_schedules_backoff_then_dead_letters(db):
    sid = _enqueue(db, run_after=T0, max_attempts=3)
    c = claim(db, "w", now=T0)
    assert fail(db, c, "e1", now=T0) is True
    row = _step(db, sid)
    assert row.status == "queued" and row.run_after == T0 + timedelta(seconds=10)
    c = claim(db, "w", now=T0 + timedelta(seconds=10))
    fail(db, c, "e2", now=T0 + timedelta(seconds=10))
    assert _step(db, sid).run_after == T0 + timedelta(seconds=40)
    c = claim(db, "w", now=T0 + timedelta(seconds=40))
    fail(db, c, "e3 final", now=T0 + timedelta(seconds=40))
    row = _step(db, sid)
    assert row.status == "dead" and row.last_error == "e3 final"
    assert [a.outcome for a in _attempts(db, sid)] == ["error"] * 3
    assert claim(db, "w", now=T0 + timedelta(days=1)) is None


def test_extend_is_fenced(db):
    sid = _enqueue(db, run_after=T0)
    a = claim(db, "A", lease_seconds=60, now=T0)
    claim(db, "B", lease_seconds=60, now=T0 + timedelta(seconds=61))
    before = _step(db, sid).lease_until
    assert extend(db, a, 600) is False
    assert _step(db, sid).lease_until == before


def test_step_that_keeps_killing_workers_is_dead_lettered(db):
    """Only fail() dead-lettered; a step whose worker dies every time was re-claimed forever."""
    sid = _enqueue(db, run_after=T0, max_attempts=3)
    t = T0
    for _ in range(3):
        assert claim(db, "w", lease_seconds=60, now=t) is not None
        t += timedelta(seconds=61)  # the worker died; its lease runs out
    assert claim(db, "w", lease_seconds=60, now=t) is None
    row = _step(db, sid)
    assert row.status == "dead" and row.attempts == 3 and "lease" in row.last_error
    assert [a.outcome for a in _attempts(db, sid)] == ["lease_lost"] * 3


def test_dead_lettering_an_expired_step_still_claims_the_next(db):
    dying = _enqueue(db, run_after=T0, max_attempts=1)
    claim(db, "w", now=T0)
    other = _enqueue(db, run_after=T0 + timedelta(seconds=30))
    got = claim(db, "w", now=T0 + timedelta(seconds=61))
    assert got is not None and got.step_id == other and _step(db, dying).status == "dead"


def _doc_status(db, step_id):
    with db.connect() as c:
        doc = c.execute(select(schema.steps.c.document_id).where(schema.steps.c.id == step_id)).scalar()
        status = c.execute(select(schema.documents.c.status).where(schema.documents.c.id == doc)).scalar()
        gave_up = c.execute(select(schema.audit_events.c.reason).where(
            schema.audit_events.c.action == "document.gave_up",
            schema.audit_events.c.entity_ref == f"document:{doc}")).scalars().all()
    return status, gave_up


def test_dead_step_marks_document_could_not_be_read(db):
    sid = _enqueue(db, max_attempts=1, run_after=T0)
    c1 = claim(db, "w", now=T0)
    assert fail(db, c1, "boom", now=T0)
    status, gave_up = _doc_status(db, sid)
    assert status == "dead" and gave_up and "noop" in gave_up[0] and "boom" in gave_up[0]


def test_lease_lost_on_the_last_attempt_marks_document_could_not_be_read(db):
    sid = _enqueue(db, max_attempts=1, run_after=T0)
    assert claim(db, "w", now=T0, lease_seconds=10) is not None
    assert claim(db, "w2", now=T0 + timedelta(minutes=5)) is None  # the dead step is not re-claimed
    status, gave_up = _doc_status(db, sid)
    assert status == "dead" and "lease lost" in gave_up[0]


def test_quota_wait_attempt_outcome_is_deferred(db):
    from careledger.runner.queue import defer

    sid = _enqueue(db, run_after=T0)
    c1 = claim(db, "w", now=T0)
    assert defer(db, c1, T0 + timedelta(hours=9), "rate limited (per day)", now=T0)
    (att,) = _attempts(db, sid)
    step = _step(db, sid)
    assert att.outcome == "deferred" and step.last_error.startswith("quota wait until 2026-12-17T21:00")
    assert step.status == "queued"


def test_requeue_resets_deferrals_and_scopes_to_document(db):
    from sqlalchemy import text

    from careledger.runner.requeue import requeue

    a, b = _enqueue(db, step="extract"), _enqueue(db, step="extract")
    with db.begin() as c:
        c.execute(text("UPDATE steps SET status = 'dead', attempts = 5, deferrals = 30"))
        c.execute(text("UPDATE documents SET status = 'dead'"))
    doc_a = _step(db, a).document_id
    assert requeue(db, "extract", document_id=doc_a) == 1
    sa, sb = _step(db, a), _step(db, b)
    assert (sa.status, sa.attempts, sa.deferrals) == ("queued", 0, 0) and sb.status == "dead"
    assert _doc_status(db, a)[0] == "processing" and _doc_status(db, b)[0] == "dead"


def test_requeue_restarts_the_quota_clock(db):
    from sqlalchemy import text

    from careledger.runner.requeue import requeue

    sid = _enqueue(db, step="extract")
    with db.begin() as c:
        c.execute(text("UPDATE steps SET status = 'dead', quota_since = now() - interval '5 days'"))
    requeue(db, "extract")
    assert _step(db, sid).quota_since is None
