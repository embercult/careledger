"""Erasure (decisions 025 and 074): a document and everything read from it go; its key is destroyed, so the audit
log's fingerprints of its values no longer match anything; the chain still verifies."""
import pytest
from sqlalchemy import text

from careledger.audit import verify_chain
from careledger.devseed import seed
from careledger.erase import erase
from careledger.intake import ingest
from careledger.sources.guard import SourceGuard
from careledger.users import seed_users


def _count(c, sql, **kw):
    return c.execute(text(sql), kw).scalar()


def test_erase_removes_everything_and_chain_still_verifies(db, settings):
    seed_users(db, "pw")
    keep, gone = seed(db, settings, n=2, seed=31)
    doc = gone["document_id"]
    with db.connect() as c:
        blob = c.execute(text("SELECT blob_ref FROM documents WHERE id = :d"), {"d": doc}).scalar()
        images = c.execute(text("SELECT image_ref FROM pages WHERE document_id = :d"), {"d": doc}).scalars().all()
    # the identical file received again: a repeated file shares the stored blob
    data = (settings.data_dir / blob).read_bytes()
    repeat = ingest(db, settings, SourceGuard(settings.qr_secret, {}), data=data, filename="again.pdf",
                    mime="application/pdf", channel="upload", channel_message_id=None, family_phone=None, user_id=None)
    assert str(repeat.repeat_of) == str(doc)

    out = erase(db, doc, 1, data_dir=settings.data_dir)
    assert out["values"] > 0
    with db.connect() as c:
        for table in ("pages", "steps", "llm_calls", "llm_cache", "reports"):
            assert _count(c, f"SELECT count(*) FROM {table} WHERE document_id = :d", d=doc) == 0, table
        assert _count(c, "SELECT count(*) FROM report_values v JOIN reports r ON r.id = v.report_id "
                         "WHERE r.document_id = :d", d=doc) == 0
        row = c.execute(text("SELECT status, hmac_key, blob_ref, sha256 FROM documents WHERE id = :d"), {"d": doc}).one()
        erased_event = c.execute(text("SELECT reason, before_hmac, after_hmac FROM audit_events "
                                      "WHERE action = 'document.erased'")).one()
        kept_values = _count(c, "SELECT count(*) FROM report_values v JOIN reports r ON r.id = v.report_id "
                                "WHERE r.document_id = :d", d=keep["document_id"])
    assert row.status == "erased" and row.hmac_key is None and row.blob_ref is None and row.sha256.startswith("erased:")
    assert erased_event.before_hmac is None and erased_event.after_hmac is None
    assert (settings.data_dir / blob).exists()  # the repeated file still needs it
    assert not any((settings.data_dir / i).exists() for i in images)
    assert kept_values > 0
    assert verify_chain(db).ok


def test_erase_deletes_the_blob_when_nothing_shares_it(db, settings):
    seed_users(db, "pw")
    (d,) = seed(db, settings, n=1, seed=32)
    with db.connect() as c:
        blob = c.execute(text("SELECT blob_ref FROM documents WHERE id = :d"), {"d": d["document_id"]}).scalar()
    erase(db, d["document_id"], 1, data_dir=settings.data_dir)
    assert not (settings.data_dir / blob).exists()


def test_an_erased_file_sent_again_is_read_again(db, settings):
    seed_users(db, "pw")
    (d,) = seed(db, settings, n=1, seed=33)
    with db.connect() as c:
        blob = c.execute(text("SELECT blob_ref FROM documents WHERE id = :d"), {"d": d["document_id"]}).scalar()
    data = (settings.data_dir / blob).read_bytes()
    erase(db, d["document_id"], 1, data_dir=settings.data_dir)
    again = ingest(db, settings, SourceGuard(settings.qr_secret, {}), data=data, filename="r.pdf",
                   mime="application/pdf", channel="upload", channel_message_id=None, family_phone=None, user_id=None)
    assert again.repeat_of is None  # never linked to what was erased


def test_erase_unknown_document_is_not_found(db, settings):
    import uuid

    from careledger.review import NotFound

    with pytest.raises(NotFound):
        erase(db, uuid.uuid4(), 1, data_dir=settings.data_dir)
