import threading

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from careledger import schema
from careledger.audit import GENESIS, append, verify_chain, write_anchor
from tests.runner.helpers import make_document


def _append(db, n=1, **kw):
    with db.begin() as c:
        for i in range(n):
            append(c, actor="user:Viplav", action="value.verified", entity_ref=f"value:{i}", **kw)


def _rows(db):
    with db.connect() as c:
        return c.execute(select(schema.audit_events).order_by(schema.audit_events.c.id)).all()


def _set_key(db, doc, key):
    with db.begin() as c:
        c.execute(text("UPDATE documents SET hmac_key = :k WHERE id = :id"), {"k": key, "id": doc})


def test_chain_links_and_verifies(db):
    _append(db, 3)
    rows = _rows(db)
    assert rows[0].prev_hash == GENESIS and rows[1].prev_hash == rows[0].hash and rows[2].prev_hash == rows[1].hash
    report = verify_chain(db)
    assert report.ok and report.rows == 3 and report.first_bad_id is None


def test_values_are_hmacs_not_plaintext(db):
    doc = make_document(db)
    _set_key(db, doc, b"\x01" * 32)
    _append(db, document_id=doc, before={"value": "12.9"}, after={"value": "13.5"})
    (row,) = _rows(db)
    assert len(row.after_hmac) == 64 and len(row.before_hmac) == 64 and row.after_hmac != row.before_hmac
    # every column except the timestamp (whose seconds can read e.g. '13.5...')
    assert not any("13.5" in str(v) or "12.9" in str(v) for k, v in row._mapping.items() if k != "ts")


def test_audit_rows_cannot_be_changed(db):
    _append(db)
    for sql in ("UPDATE audit_events SET actor = 'x'", "DELETE FROM audit_events"):
        with pytest.raises(DBAPIError, match="append-only"), db.begin() as c:
            c.execute(text(sql))
    assert len(_rows(db)) == 1


def test_verify_chain_finds_tampering(db):
    _append(db, 3)
    rows = _rows(db)
    with db.begin() as c:  # a superuser can switch the trigger off; the chain still gives it away
        c.execute(text("ALTER TABLE audit_events DISABLE TRIGGER audit_events_append_only"))
        c.execute(text("UPDATE audit_events SET actor = 'user:Mallory' WHERE id = :id"), {"id": rows[1].id})
        c.execute(text("ALTER TABLE audit_events ENABLE TRIGGER audit_events_append_only"))
    report = verify_chain(db)
    assert not report.ok and report.first_bad_id == rows[1].id


def test_anchor_mismatch_detected(db, tmp_path):
    anchor = tmp_path / "audit_anchor"
    _append(db, 2)
    write_anchor(db, anchor)
    assert verify_chain(db, anchor).anchor_ok is True
    anchor.write_text("2 " + "f" * 64, encoding="utf-8")
    assert verify_chain(db, anchor).anchor_ok is False


def test_tail_deletion_detected_by_anchor(db, tmp_path):
    anchor = tmp_path / "audit_anchor"
    _append(db, 3)
    write_anchor(db, anchor)
    with db.begin() as c:
        c.execute(text("ALTER TABLE audit_events DISABLE TRIGGER audit_events_append_only"))
        c.execute(text("DELETE FROM audit_events WHERE id = (SELECT max(id) FROM audit_events)"))
        c.execute(text("ALTER TABLE audit_events ENABLE TRIGGER audit_events_append_only"))
    report = verify_chain(db, anchor)
    assert report.ok is True and report.anchor_ok is False  # the chain alone can't see a cut tail


def test_concurrent_appends_stay_linear(db):
    barrier = threading.Barrier(8)

    def go():
        barrier.wait()
        for _ in range(5):
            _append(db)

    threads = [threading.Thread(target=go) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    report = verify_chain(db)
    assert report.ok and report.rows == 40


def test_erased_key_makes_values_unrecoverable(db):
    doc = make_document(db)
    _set_key(db, doc, b"\x02" * 32)
    _append(db, document_id=doc, after={"value": "7.2"})
    _set_key(db, doc, None)  # crypto-erasure: the key is gone
    _append(db, document_id=doc, after={"value": "7.2"})
    rows = _rows(db)
    assert rows[0].after_hmac is not None and rows[1].after_hmac is None
    assert verify_chain(db).ok


def test_anchor_writes_survive_concurrency(db, tmp_path):
    """Windows refuses os.replace onto a file another thread is replacing or reading; that must never fail a
    committed state change, and no temp files may be left behind."""
    anchor = tmp_path / "audit_anchor"
    _append(db, 2)
    errors, barrier = [], threading.Barrier(6)

    def writer():
        barrier.wait()
        for _ in range(40):
            try:
                write_anchor(db, anchor)
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

    def reader():
        barrier.wait()
        for _ in range(40):
            try:
                verify_chain(db, anchor)
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

    threads = [threading.Thread(target=writer) for _ in range(4)] + [threading.Thread(target=reader) for _ in range(2)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert errors == [], errors[:2]
    assert not list(tmp_path.glob(".anchor-*"))
    assert verify_chain(db, anchor).anchor_ok is True


def test_reanchor_rewrites_the_anchor_only_for_a_consistent_chain(db, tmp_path):
    # Migration 0008 recomputes the chain; its docstring tells the operator to reanchor afterwards.
    from sqlalchemy import text

    from careledger.audit import append, reanchor, verify_chain

    anchor = tmp_path / "audit_anchor"
    with db.begin() as c:
        append(c, actor="t", action="x.y", entity_ref="e:1")
    anchor.write_text("1 " + "f" * 64 + "\n")  # stale: as after the migration recomputed the hashes
    assert verify_chain(db, anchor).anchor_ok is False
    assert reanchor(db, anchor) is True
    assert verify_chain(db, anchor).anchor_ok is True
    with db.begin() as c:  # a broken chain must never be blessed by a new anchor
        c.execute(text("SET LOCAL session_replication_role = replica"))
        c.execute(text("UPDATE audit_events SET reason = 'tampered'"))
    assert reanchor(db, anchor) is False


def test_verify_without_anchor_warns(db, tmp_path):
    _append(db)
    report = verify_chain(db, tmp_path / "missing_anchor")
    assert report.ok and report.anchor_ok is False
    assert "no anchor" in report.detail and "cannot be detected" in report.detail
