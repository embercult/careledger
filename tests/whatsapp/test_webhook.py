from sqlalchemy import text

from tests.whatsapp.conftest import APP_SECRET, VERIFY_TOKEN, message, post


def _inbox(db):
    with db.connect() as c:
        return c.execute(text("SELECT * FROM whatsapp_inbox ORDER BY id")).all()


def test_verification_challenge(client):
    ok = client.get("/api/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": VERIFY_TOKEN,
                                                     "hub.challenge": "1234"})
    assert ok.status_code == 200 and ok.text == "1234"
    bad = client.get("/api/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "nope",
                                                      "hub.challenge": "1234"})
    assert bad.status_code == 403


def test_bad_signature_is_refused(client, db):
    assert post(client, message(), secret="someone-else").status_code == 401
    raw = client.post("/api/whatsapp/webhook", json=message())  # no signature at all
    assert raw.status_code == 401 and _inbox(db) == []


def test_a_family_phones_file_is_queued(client, db):
    assert post(client, message()).status_code == 200
    [row] = _inbox(db)
    assert (row.message_id, row.media_id, row.status) == ("wamid.1", "m1", "queued")


def test_an_unknown_phone_is_ignored(client, db):
    assert post(client, message(family_phone="919999999999")).status_code == 200  # Meta must still get its 200
    [row] = _inbox(db)
    assert row.status == "ignored" and row.media_id is None  # nothing kept from a stranger
    with db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM audit_events WHERE action = 'whatsapp.ignored'")).scalar() == 1


def test_stranger_number_not_stored(client, db):
    post(client, message(family_phone="919999999999", msg_id="wamid.s1"))
    post(client, message(family_phone="919999999999", msg_id="wamid.s2"))
    rows = _inbox(db)
    assert all(r.family_phone is None for r in rows)
    assert not any("9999999999" in str(v) for r in rows for v in r)  # no column holds the digits
    assert rows[0].stranger_hash and rows[0].stranger_hash == rows[1].stranger_hash  # repeats can still be counted


def test_retried_webhook_is_one_document(client, db):
    assert post(client, message()).status_code == 200
    assert post(client, message()).status_code == 200  # Meta retries when it misses our 200
    assert len(_inbox(db)) == 1


def test_text_message_is_not_a_file(client, db):
    assert post(client, message(kind="text")).status_code == 200
    assert _inbox(db) == []


def test_webhook_needs_no_login_but_the_inbox_api_does(client):
    assert client.get("/api/documents").status_code == 401
    assert APP_SECRET  # the webhook's only credential is the signature
