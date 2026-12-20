import os
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from careledger import schema
from careledger.runner.queue import claim, enqueue
from careledger.runner.worker import run_once
from tests.runner.helpers import make_document


def _enqueue(db, step):
    doc = make_document(db)
    with db.begin() as c:
        return enqueue(c, doc, step)


def _step(db, sid):
    with db.connect() as c:
        return c.execute(select(schema.steps).where(schema.steps.c.id == sid)).one()


def _attempts(db, sid):
    with db.connect() as c:
        return c.execute(select(schema.step_attempts).where(schema.step_attempts.c.step_id == sid)
                         .order_by(schema.step_attempts.c.attempt)).all()


def test_run_once_completes_noop(db):
    sid = _enqueue(db, "noop")
    assert run_once(db, "w") is True
    assert _step(db, sid).status == "done"
    assert run_once(db, "w") is False


def test_handler_exception_is_recorded_and_retried(db):
    sid = _enqueue(db, "explode")

    def boom(engine, c):
        raise ValueError("boom")

    run_once(db, "w", handlers={"explode": boom})
    row = _step(db, sid)
    assert row.status == "queued" and "boom" in row.last_error
    assert _attempts(db, sid)[0].outcome == "error"


def test_unknown_step_fails_with_reason(db):
    sid = _enqueue(db, "mystery")
    run_once(db, "w")
    assert _step(db, sid).last_error == "unknown step 'mystery': no worker can run it"
    assert _step(db, sid).status == "dead"  # a retry cannot make an unknown step known


def test_heartbeat_keeps_long_step_leased(db):
    """A step longer than its lease must not be taken over while its worker is alive."""
    sid = _enqueue(db, "slow")
    started = threading.Event()

    def slow(engine, c):
        started.set()
        time.sleep(3)

    t = threading.Thread(target=run_once, args=(db, "A"), kwargs={"handlers": {"slow": slow}, "lease_seconds": 1})
    t.start()
    started.wait(10)
    time.sleep(1.5)  # past the original 1 s lease
    assert claim(db, "B") is None
    t.join()
    assert _step(db, sid).status == "done" and len(_attempts(db, sid)) == 1


def test_killed_worker_resumes_elsewhere(db, db_url):
    sid = _enqueue(db, "sleepy")
    env = dict(os.environ, DATABASE_URL=db_url, CARELEDGER_LEASE_SECONDS="2", CARELEDGER_TEST_HANDLERS="1")
    proc = subprocess.Popen([sys.executable, "-m", "careledger.runner.worker"], env=env)
    try:
        deadline = time.time() + 30
        while _step(db, sid).status != "running":
            assert time.time() < deadline, "worker never claimed the step"
            time.sleep(0.2)
    finally:
        proc.kill()
        proc.wait()
    later = datetime.now(timezone.utc) + timedelta(seconds=3)
    assert run_once(db, "B", handlers={"sleepy": lambda e, c: None}, now=later) is True
    row = _step(db, sid)
    assert row.status == "done" and row.attempts == 2
    first, second = _attempts(db, sid)
    assert first.outcome == "lease_lost" and second.outcome == "ok" and second.worker == "B"


def test_run_forever_survives_a_transient_error(db, monkeypatch):
    """A dropped connection during claim must not end the worker process."""
    from sqlalchemy.exc import OperationalError

    from careledger.runner import worker as w

    sid = _enqueue(db, "noop")
    real, calls, stop = w.run_once, [], threading.Event()

    def flaky(*a, **kw):
        calls.append(1)
        if len(calls) == 1:
            raise OperationalError("SELECT", {}, Exception("server closed the connection"))
        done = real(*a, **kw)
        if not done:
            stop.set()
        return done

    monkeypatch.setattr(w, "run_once", flaky)
    w.run_forever(db, "w", poll_seconds=0.01, stop=stop)
    assert _step(db, sid).status == "done" and len(calls) >= 3


def test_handler_that_rescheduled_its_own_step_is_left_alone(db):
    """A handler that deferred (quota) or dead-lettered its step raises StepHandled; the worker must not
    then complete or fail it."""
    from careledger.runner.fencing import StepHandled
    from careledger.runner.queue import defer

    sid = _enqueue(db, "quota")

    def h(engine, c):
        defer(engine, c, datetime.now(timezone.utc) + timedelta(minutes=5), "rate limited")
        raise StepHandled("deferred")

    run_once(db, "w", handlers={"quota": h})
    row = _step(db, sid)
    assert row.status == "queued" and row.attempts == 0 and row.deferrals == 1


def test_worker_updates_audit_anchor_after_worker_events(db, tmp_path):
    """Worker audit events (give-ups, routing, grouping) update the audit anchor immediately after commit."""
    from careledger.audit import verify_chain

    anchor = tmp_path / "audit_anchor"
    _enqueue(db, "mystery")
    assert run_once(db, "w", anchor=anchor) is True
    report = verify_chain(db, anchor)
    assert report.ok and report.anchor_ok is True and report.rows >= 1
