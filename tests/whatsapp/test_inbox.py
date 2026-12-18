from sqlalchemy import text

from careledger.sources.guard import SourceGuard
from careledger.whatsapp.inbox import FolderMedia, OutboxMessenger, process_inbox
from tests.whatsapp.conftest import MUM, message, post


def _run(db, settings, media_dir):
    return process_inbox(db, settings, SourceGuard(settings.qr_secret, {}), FolderMedia(media_dir), OutboxMessenger())


def _outbox(db):
    with db.connect() as c:
        return c.execute(text("SELECT family_phone, body, in_reply_to FROM whatsapp_outbox ORDER BY id")).all()


def test_whatsapp_pdf_becomes_a_document_and_is_acknowledged(client, db, settings, tmp_path, synthetic_pdf):
    media = tmp_path / "media"
    media.mkdir()
    (media / "m1").write_bytes(synthetic_pdf)
    post(client, message())
    assert _run(db, settings, media) == 1
    with db.connect() as c:
        doc = c.execute(text("SELECT channel, channel_message_id, family_phone, status FROM documents")).one()
        row = c.execute(text("SELECT status, document_id FROM whatsapp_inbox")).one()
    assert (doc.channel, doc.channel_message_id, doc.family_phone) == ("whatsapp", "wamid.1", MUM)
    assert row.status == "done" and row.document_id is not None
    [ack] = _outbox(db)
    assert ack.family_phone == MUM and ack.in_reply_to == "wamid.1" and "received" in ack.body.lower()


def test_rejected_file_is_acknowledged_with_its_reason(client, db, settings, tmp_path):
    media = tmp_path / "media"
    media.mkdir()
    (media / "m1").write_bytes(b"%PDF-1.7 not a CareLedger synthetic report")
    post(client, message())
    _run(db, settings, media)
    [ack] = _outbox(db)
    assert "could not use" in ack.body.lower()


def test_failed_media_fetch_gives_up_after_three_attempts(client, db, settings, tmp_path):
    (tmp_path / "media").mkdir()  # the media id was never stored: like an expired Meta media id
    post(client, message())
    for _ in range(3):
        _run(db, settings, tmp_path / "media")
        with db.begin() as c:  # skip the backoff wait between attempts
            c.execute(text("UPDATE whatsapp_inbox SET next_attempt_at = NULL"))
    with db.connect() as c:
        row = c.execute(text("SELECT status, attempts, error FROM whatsapp_inbox")).one()
        docs = c.execute(text("SELECT count(*) FROM documents")).scalar()
    assert row.status == "failed" and row.attempts == 3 and docs == 0
    [ack] = _outbox(db)
    assert "send it again" in ack.body.lower()


def test_processing_again_after_a_crash_does_not_make_a_second_document(client, db, settings, tmp_path, synthetic_pdf):
    media = tmp_path / "media"
    media.mkdir()
    (media / "m1").write_bytes(synthetic_pdf)
    post(client, message())
    _run(db, settings, media)
    with db.begin() as c:  # as if the worker died after intake but before marking the row done
        c.execute(text("UPDATE whatsapp_inbox SET status = 'queued', document_id = NULL"))
    _run(db, settings, media)
    with db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM documents")).scalar() == 1
        assert c.execute(text("SELECT status FROM whatsapp_inbox")).scalar() == "done"


def test_a_file_another_worker_is_handling_is_left_alone_until_its_claim_goes_stale(client, db, settings, tmp_path,
                                                                                      synthetic_pdf):
    media = tmp_path / "media"
    media.mkdir()
    (media / "m1").write_bytes(synthetic_pdf)
    post(client, message())
    with db.begin() as c:
        c.execute(text("UPDATE whatsapp_inbox SET status = 'processing', claimed_at = now()"))
    assert _run(db, settings, media) == 0  # another worker has it
    with db.begin() as c:
        c.execute(text("UPDATE whatsapp_inbox SET claimed_at = now() - interval '11 minutes'"))
    assert _run(db, settings, media) == 1  # that worker died: taken over
    with db.connect() as c:
        assert c.execute(text("SELECT status FROM whatsapp_inbox")).scalar() == "done"


def test_the_worker_drains_the_inbox_when_it_has_no_steps(db):
    import threading

    from careledger.runner import worker as w

    calls, stop = [], threading.Event()

    def hook():
        calls.append(1)
        stop.set()
        return 0

    w.run_forever(db, "w", poll_seconds=0.01, stop=stop, idle_hook=hook)
    assert calls == [1]


def test_the_documents_list_shows_the_channel_and_the_family_member(client, db, settings, tmp_path, synthetic_pdf):
    media = tmp_path / "media"
    media.mkdir()
    (media / "m1").write_bytes(synthetic_pdf)
    post(client, message())
    _run(db, settings, media)
    assert client.post("/api/login", json={"name": "Viplav", "password": "pw"}).status_code == 200
    [doc] = client.get("/api/documents").json()
    assert doc["channel"] == "whatsapp" and doc["sent_by"] == "Mum"  # the family phone's label, not the number


def test_sim_media_removed_after_intake(client, db, settings, tmp_path, synthetic_pdf):
    media = tmp_path / "media"
    media.mkdir()
    (media / "m1").write_bytes(synthetic_pdf)
    (media / "m2").write_bytes(b"not a pdf at all")
    post(client, message())
    post(client, message(msg_id="wamid.2", media_id="m2"))
    _run(db, settings, media)
    assert list(media.iterdir()) == []  # intake keeps the document, never the simulator's copy of the file
