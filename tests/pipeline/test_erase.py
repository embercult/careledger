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


def test_erase_refuses_clearly_while_a_step_runs(db, settings):
    seed_users(db, "pw")
    (d,) = seed(db, settings, n=1, seed=34)
    with db.begin() as c:
        c.execute(text("UPDATE steps SET status = 'running' WHERE document_id = :d AND step = 'route'"),
                  {"d": d["document_id"]})
    with pytest.raises(ValueError, match="being read"):
        erase(db, d["document_id"], 1, data_dir=settings.data_dir)


def test_erase_refuses_clearly_for_a_document_merged_into_another(db, settings):
    seed_users(db, "pw")
    x, y = seed(db, settings, n=2, seed=35)
    with db.begin() as c:  # "same report?" answered yes: x's pages and values joined y's report
        rx = c.execute(text("SELECT id FROM reports WHERE document_id = :d"), {"d": x["document_id"]}).scalar()
        ry = c.execute(text("SELECT id FROM reports WHERE document_id = :d"), {"d": y["document_id"]}).scalar()
        c.execute(text("UPDATE report_pages SET report_id = :y WHERE report_id = :x"), {"x": rx, "y": ry})
        c.execute(text("UPDATE report_values SET report_id = :y WHERE report_id = :x"), {"x": rx, "y": ry})
        c.execute(text("DELETE FROM review_queue WHERE report_id = :x"), {"x": rx})
        c.execute(text("DELETE FROM reports WHERE id = :x"), {"x": rx})
    for doc in (x, y):
        with pytest.raises(ValueError, match="merged"):
            erase(db, doc["document_id"], 1, data_dir=settings.data_dir)


def test_erasing_an_amendment_brings_back_the_value_it_replaced(db, settings):
    from careledger import review

    seed_users(db, "pw")
    old, new = seed(db, settings, n=2, seed=36)
    with db.begin() as c:
        ro = c.execute(text("SELECT id FROM reports WHERE document_id = :d"), {"d": old["document_id"]}).scalar()
        rn = c.execute(text("SELECT id FROM reports WHERE document_id = :d"), {"d": new["document_id"]}).scalar()
        c.execute(text("UPDATE reports SET amends = :o WHERE id = :n"), {"o": ro, "n": rn})
        target = c.execute(text("SELECT id, label_text FROM report_values WHERE report_id = :o ORDER BY row_index "
                                "LIMIT 1"), {"o": ro}).one()
        c.execute(text("UPDATE report_values SET label_text = :l, label_raw = :l WHERE id = (SELECT id FROM "
                       "report_values WHERE report_id = :n ORDER BY row_index LIMIT 1)"), {"l": target.label_text, "n": rn})
    with db.connect() as c:
        mine = c.execute(text("SELECT id, version FROM report_values WHERE report_id = :n ORDER BY row_index LIMIT 1"),
                         {"n": rn}).one()
    review.verify(db, mine.id, 1, version=mine.version)
    with db.connect() as c:
        assert c.execute(text("SELECT status FROM report_values WHERE id = :t"), {"t": target.id}).scalar() == "replaced"
    erase(db, new["document_id"], 1, data_dir=settings.data_dir)
    with db.connect() as c:
        assert c.execute(text("SELECT status FROM report_values WHERE id = :t"), {"t": target.id}).scalar() == "needs_review"
        shown = c.execute(text("SELECT count(*) FROM audit_events WHERE action = 'value.shown_again' "
                               "AND entity_ref = :e"), {"e": f"value:{target.id}"}).scalar()
        assert shown == 1
    assert verify_chain(db, settings.data_dir / "audit_anchor").ok


def test_erasing_clean_report_decrements_and_revokes_layout_trust(db, settings):
    from careledger import review

    seed_users(db, "pw")
    docs = seed(db, settings, n=4, seed=41, unknown_parent=True)
    for d in docs[:3]:
        with db.connect() as c:
            rid = c.execute(text("SELECT id FROM reports WHERE document_id = :d"), {"d": d["document_id"]}).scalar()
            vals = c.execute(text("SELECT id, version FROM report_values WHERE report_id = :r"), {"r": rid}).all()
        review.assign_patient(db, rid, 1, 1)
        for v in vals:
            review.verify(db, v.id, 1, version=v.version)
    with db.connect() as c:
        r4 = c.execute(text("SELECT id FROM reports WHERE document_id = :d"), {"d": docs[3]["document_id"]}).scalar()
    review.assign_patient(db, r4, 1, 1)
    with db.connect() as c:
        lay = c.execute(text("SELECT trusted, clean_verified_reports FROM layouts")).one()
        auto_before = _count(c, "SELECT count(*) FROM report_values WHERE report_id = :r AND status = 'auto_checked'", r=r4)
    assert lay.trusted and lay.clean_verified_reports == 3 and auto_before > 0

    erase(db, docs[0]["document_id"], 1, data_dir=settings.data_dir)
    with db.connect() as c:
        lay_after = c.execute(text("SELECT trusted, clean_verified_reports FROM layouts")).one()
        auto_after = _count(c, "SELECT count(*) FROM report_values WHERE report_id = :r AND status = 'auto_checked'", r=r4)
        revoked_ev = _count(c, "SELECT count(*) FROM audit_events WHERE action = 'layout.revoked'")
    assert not lay_after.trusted and lay_after.clean_verified_reports == 2
    assert auto_after == 0 and revoked_ev == 1
    assert verify_chain(db, settings.data_dir / "audit_anchor").anchor_ok is True
