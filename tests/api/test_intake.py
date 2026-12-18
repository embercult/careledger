import threading
from io import BytesIO

from PIL import Image
from sqlalchemy import select

from careledger import schema
from careledger.intake import MAX_UPLOAD_BYTES, ingest
from careledger.sources.guard import SourceGuard
from tests.api.conftest import SECRET


def _rows(db, table):
    with db.connect() as c:
        return c.execute(select(table)).all()


def _blobs(settings):
    root = settings.data_dir / "blobs"
    return [p for p in root.rglob("*") if p.is_file()] if root.exists() else []


def _upload(client, data, name="r.pdf", mime="application/pdf"):
    return client.post("/api/documents", files={"file": (name, data, mime)})


def test_synthetic_pdf_creates_document_and_queues_pages(logged_in, db, settings, synthetic_pdf):
    r = _upload(logged_in, synthetic_pdf)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "received" and body["repeat_of"] is None and body["reason"] is None
    (doc,) = _rows(db, schema.documents)
    assert doc.source == "synthetic" and doc.source_ok and len(doc.hmac_key) == 32 and doc.uploaded_by == 1
    assert (settings.data_dir / doc.blob_ref).read_bytes() == synthetic_pdf
    (step,) = _rows(db, schema.steps)
    assert step.step == "pages" and step.status == "queued" and step.document_id == doc.id


def test_unapproved_image_is_rejected_and_not_stored(logged_in, db, settings):
    buf = BytesIO()
    Image.new("RGB", (400, 400), "white").save(buf, format="PNG")
    r = _upload(logged_in, buf.getvalue(), "photo.png", "image/png")
    assert r.status_code == 422 and r.json()["reason"] == "qr_unreadable"
    (doc,) = _rows(db, schema.documents)
    assert doc.status == "refused" and not doc.source_ok and doc.blob_ref is None and doc.hmac_key is None
    assert _blobs(settings) == [] and _rows(db, schema.steps) == []


def test_same_file_twice_links_duplicate(logged_in, db, settings, synthetic_pdf):
    first = _upload(logged_in, synthetic_pdf).json()
    second = _upload(logged_in, synthetic_pdf)
    assert second.status_code == 201 and second.json()["repeat_of"] == first["document_id"]
    assert len(_rows(db, schema.steps)) == 1 and len(_blobs(settings)) == 1


def test_repeated_file_audit_says_repeated(logged_in, db, settings, synthetic_pdf):
    first = _upload(logged_in, synthetic_pdf).json()
    second = _upload(logged_in, synthetic_pdf).json()
    events = {(e.action, e.reason) for e in _rows(db, schema.audit_events)}
    assert ("document.repeated", f"repeat of {first['document_id']}") in events
    assert not any(a == "document.duplicate" for a, _ in events) and second["repeat_of"]  # vocabulary: old name on purpose


def test_concurrent_duplicate_uploads_link(db, settings, synthetic_pdf):
    from careledger.db import make_engine

    engine = make_engine(settings.database_url)
    guard = SourceGuard(SECRET, {})
    barrier, results = threading.Barrier(2), []

    def go():
        barrier.wait()
        results.append(ingest(engine, settings, guard, data=synthetic_pdf, filename="r.pdf",
                              mime="application/pdf", channel="upload", channel_message_id=None,
                              family_phone=None, user_id=None))

    threads = [threading.Thread(target=go) for _ in range(2)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    engine.dispose()
    originals = [r for r in results if r.repeat_of is None]
    dups = [r for r in results if r.repeat_of is not None]
    assert len(originals) == 1 and len(dups) == 1 and dups[0].repeat_of == originals[0].document_id
    assert len(_rows(db, schema.steps)) == 1


def test_bad_uploads_rejected_before_storage(logged_in, db, settings):
    cases = [(b"", "empty_file"), (b"%PDF-" + b"0" * MAX_UPLOAD_BYTES, "too_large"),
             (b"just some text", "unsupported_type")]
    for data, reason in cases:
        r = _upload(logged_in, data)
        assert r.status_code == 400 and r.json()["reason"] == reason, (reason, r.text)
    assert _rows(db, schema.documents) == [] and _blobs(settings) == []


def test_list_documents_newest_first(logged_in, synthetic_pdf):
    a = _upload(logged_in, synthetic_pdf).json()["document_id"]
    b = _upload(logged_in, synthetic_pdf).json()["document_id"]
    docs = logged_in.get("/api/documents").json()
    assert [d["id"] for d in docs] == [b, a]
    assert docs[0]["repeat_of"] == a and docs[0]["uploaded_by"] == "Viplav"


class _InstantGuard:
    def check(self, data, mime=""):
        from careledger.sources.guard import Verdict

        return Verdict(True, "synthetic", "ok", {})


def test_simultaneous_duplicates_link_without_a_slow_guard(db, settings):
    """With an instant guard the race window is wide; without the advisory lock this fails nearly every round."""
    from careledger.db import make_engine

    engine = make_engine(settings.database_url)
    for round_ in range(10):
        data = b"%PDF-1.7 round " + str(round_).encode()
        barrier, results = threading.Barrier(4), []

        def go():
            barrier.wait()
            results.append(ingest(engine, settings, _InstantGuard(), data=data, filename="r.pdf", mime="application/pdf",
                                  channel="upload", channel_message_id=None, family_phone=None, user_id=None))

        threads = [threading.Thread(target=go) for _ in range(4)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        originals = [r for r in results if r.repeat_of is None]
        assert len(results) == 4 and len(originals) == 1, round_
        assert all(r.repeat_of == originals[0].document_id for r in results if r is not originals[0])
    engine.dispose()


def test_oversized_body_refused_before_parsing(client, logged_in):
    big = b"%PDF-" + b"0" * (MAX_UPLOAD_BYTES + 2 * 1024 * 1024)
    r = _upload(logged_in, big)
    assert r.status_code == 413 and r.json()["reason"] == "too_large"


def test_upload_without_session_refused_before_parsing(client, synthetic_pdf):
    r = client.post("/api/documents", files={"file": ("r.pdf", synthetic_pdf, "application/pdf")})
    assert r.status_code == 401


def test_every_upload_outcome_is_audited(logged_in, db, settings, synthetic_pdf):
    from careledger.audit import verify_chain

    _upload(logged_in, synthetic_pdf)
    _upload(logged_in, synthetic_pdf)
    buf = BytesIO()
    Image.new("RGB", (300, 300), "white").save(buf, format="PNG")
    _upload(logged_in, buf.getvalue(), "p.png", "image/png")
    actions = [r.action for r in _rows(db, schema.audit_events)]
    assert actions == ["document.received", "document.repeated", "document.refused"]
    report = verify_chain(db, settings.data_dir / "audit_anchor")
    assert report.ok and report.anchor_ok is True


def test_document_list_says_when_a_quota_wait_ends(logged_in, db, synthetic_pdf):
    from datetime import datetime, timedelta, timezone

    from careledger.runner.queue import claim, defer

    first = _upload(logged_in, synthetic_pdf).json()
    now = datetime.now(timezone.utc)
    cl = claim(db, "w", now=now)
    defer(db, cl, now + timedelta(hours=9), "rate limited (per day)", now=now)
    (row,) = [d for d in logged_in.get("/api/documents").json() if d["id"] == first["document_id"]]
    assert row["waiting_until"] == (now + timedelta(hours=9)).isoformat()
