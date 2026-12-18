import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from careledger.settings import Settings
from tests.api.conftest import synthetic_pdf  # noqa: F401

APP_SECRET, VERIFY_TOKEN, MUM = "test-app-secret", "test-verify-token", "919800000001"


@pytest.fixture
def settings(db, db_url, tmp_path) -> Settings:
    from careledger.users import seed_users

    seed_users(db, "pw")
    with db.begin() as c:
        c.execute(text("INSERT INTO family_phones (phone, label) VALUES (:p, 'Mum') ON CONFLICT DO NOTHING"),
                  {"p": MUM})
    return Settings(database_url=db_url, data_dir=tmp_path / "var", qr_secret=b"k" * 32, session_secret="s",
                    seed_password="pw", whatsapp_app_secret=APP_SECRET, whatsapp_verify_token=VERIFY_TOKEN)


@pytest.fixture
def client(settings):
    from careledger.api.app import create_app

    with TestClient(create_app(settings, manifest={})) as c:
        yield c


def message(msg_id="wamid.1", family_phone=MUM, kind="document", media_id="m1", mime="application/pdf", filename="r.pdf"):
    body = {"type": kind, "from": family_phone, "id": msg_id, "timestamp": "1766000000"}
    if kind == "document":
        body["document"] = {"id": media_id, "mime_type": mime, "filename": filename}
    elif kind == "image":
        body["image"] = {"id": media_id, "mime_type": mime}
    else:
        body["text"] = {"body": "hello"}
    return {"object": "whatsapp_business_account", "entry": [{"id": "waba", "changes": [{"field": "messages", "value": {
        "messaging_product": "whatsapp", "contacts": [{"wa_id": family_phone}], "messages": [body]}}]}]}


def post(client, payload, secret=APP_SECRET):
    raw = json.dumps(payload).encode()
    sig = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return client.post("/api/whatsapp/webhook", content=raw,
                       headers={"X-Hub-Signature-256": sig, "Content-Type": "application/json"})
