"""Step 7 independent review fixes."""
from sqlalchemy import text

from careledger.sources.guard import SourceGuard
from careledger.whatsapp.inbox import FolderMedia, OutboxMessenger, process_inbox
from tests.whatsapp.conftest import MUM, message, post


def _run(db, settings, media_dir, media=None):
    return process_inbox(db, settings, SourceGuard(settings.qr_secret, {}), media or FolderMedia(media_dir),
                         OutboxMessenger())


def _row(db):
    with db.connect() as c:
        return c.execute(text("SELECT * FROM whatsapp_inbox")).one()


def _outbox(db):
    with db.connect() as c:
        return list(c.execute(text("SELECT body FROM whatsapp_outbox ORDER BY id")).scalars())


def test_a_huge_unsigned_body_is_refused_before_it_is_read(client, db):
    resp = client.post("/api/whatsapp/webhook", content=b"x" * (2 * 1024 * 1024),
                       headers={"X-Hub-Signature-256": "sha256=00", "Content-Type": "application/json"})
    assert resp.status_code == 413


def test_a_file_whose_intake_fails_is_retried_then_reported(client, db, settings, tmp_path, monkeypatch):
    from careledger.whatsapp import inbox

    media = tmp_path / "media"
    media.mkdir()
    (media / "m1").write_bytes(b"%PDF-1.7 x")
    post(client, message())

    def boom(*a, **kw):
        raise RuntimeError("renderer crashed")

    monkeypatch.setattr(inbox, "ingest", boom)
    for _ in range(inbox.MAX_ATTEMPTS):
        _run(db, settings, media)
        with db.begin() as c:  # skip the backoff wait
            c.execute(text("UPDATE whatsapp_inbox SET next_attempt_at = NULL"))
    row = _row(db)
    assert row.status == "failed" and row.attempts == inbox.MAX_ATTEMPTS and "renderer crashed" in row.error
    assert len(_outbox(db)) == 1 and "send it again" in _outbox(db)[0].lower()


def test_a_failed_download_waits_before_trying_again(client, db, settings, tmp_path):
    (tmp_path / "media").mkdir()
    post(client, message())
    _run(db, settings, tmp_path / "media")
    assert _run(db, settings, tmp_path / "media") == 0  # not again within milliseconds
    assert _row(db).attempts == 1 and _row(db).status == "queued"


def test_a_file_over_the_upload_limit_is_refused_with_a_reply(client, db, settings, tmp_path, monkeypatch):
    from careledger import intake

    monkeypatch.setattr(intake, "MAX_UPLOAD_BYTES", 10)
    media = tmp_path / "media"
    media.mkdir()
    (media / "m1").write_bytes(b"%PDF-1.7 more than ten bytes")
    post(client, message())
    _run(db, settings, media)
    with db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM documents")).scalar() == 0
    assert "too large" in _outbox(db)[0].lower()


def test_crash_recovery_still_replies(client, db, settings, tmp_path, synthetic_pdf):
    media = tmp_path / "media"
    media.mkdir()
    (media / "m1").write_bytes(synthetic_pdf)
    post(client, message())
    _run(db, settings, media)
    with db.begin() as c:  # the worker died after intake: no reply was recorded, the row is not done
        c.execute(text("DELETE FROM whatsapp_outbox"))
        c.execute(text("UPDATE whatsapp_inbox SET status = 'queued', document_id = NULL"))
    _run(db, settings, media)
    assert len(_outbox(db)) == 1


def test_a_sender_removed_after_sending_is_not_processed(client, db, settings, tmp_path, synthetic_pdf):
    media = tmp_path / "media"
    media.mkdir()
    (media / "m1").write_bytes(synthetic_pdf)
    post(client, message())
    with db.begin() as c:
        c.execute(text("DELETE FROM allowed_senders WHERE phone = :p"), {"p": MUM})
    _run(db, settings, media)
    assert _row(db).status == "ignored"
    with db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM documents")).scalar() == 0


def test_a_media_id_cannot_escape_the_media_folder(tmp_path):
    import pytest

    (tmp_path / "secret.txt").write_text("not media")
    (tmp_path / "media").mkdir()
    with pytest.raises(ValueError):
        FolderMedia(tmp_path / "media").fetch("../secret.txt")


def test_odd_but_signed_payloads_and_odd_headers_do_not_crash(client, db):
    assert post(client, {"entry": "not a list"}).status_code == 200
    assert post(client, {"entry": [{"changes": [{"field": "messages", "value": {"messages": ["x", 3]}}]}]}).status_code == 200
    from careledger.whatsapp.webhook import signature_ok

    assert signature_ok("s", b"{}", "sha256=\u00e9") is False  # a non-ASCII signature is a mismatch, not a 500
