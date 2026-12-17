"""The WhatsApp webhook (design §5: signed webhook, ack 200, enqueue).

GET answers Meta's subscription challenge. POST accepts only bodies signed with the app secret
(X-Hub-Signature-256 = HMAC-SHA256 of the raw body), records each image or document from an allowed family phone
in `whatsapp_inbox` (unique on Meta's message id, so Meta's retries change nothing) and returns 200 at once; the
worker fetches the file and runs it through the same intake as a web upload. A stranger's message is recorded as
ignored, with nothing of its content kept, and gets no reply.
"""
from __future__ import annotations

import hashlib
import hmac
import json

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from careledger import schema
from careledger.audit import append as audit

FILE_KINDS = ("image", "document")


def normalise_phone(s: str) -> str:
    return "".join(ch for ch in s if ch.isdigit())


def signature_ok(secret: str | None, raw: bytes, header: str | None) -> bool:
    if not secret or not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))


def messages(payload: dict) -> list[dict]:
    out = []
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            if change.get("field") == "messages":
                out += (change.get("value") or {}).get("messages") or []
    return out


class WebhookAck(BaseModel):
    ok: bool


def make_router(engine, settings) -> APIRouter:
    router = APIRouter(prefix="/api/whatsapp")

    @router.get("/webhook", response_class=PlainTextResponse,
                responses={200: {"content": {"text/plain": {"schema": {"type": "string"}}}}})
    def verify(request: Request):
        q = request.query_params
        token = settings.whatsapp_verify_token
        if q.get("hub.mode") == "subscribe" and token and hmac.compare_digest(q.get("hub.verify_token", ""), token):
            return q.get("hub.challenge", "")
        raise HTTPException(403, "verification failed")

    @router.post("/webhook", response_model=WebhookAck)
    async def receive(request: Request):
        raw = await request.body()
        if not signature_ok(settings.whatsapp_app_secret, raw, request.headers.get("X-Hub-Signature-256")):
            raise HTTPException(401, "bad signature")
        try:
            payload = json.loads(raw)
        except ValueError as exc:
            raise HTTPException(400, "not JSON") from exc
        with engine.begin() as c:
            allowed = set(c.execute(select(schema.allowed_senders.c.phone)).scalars())
            for msg in messages(payload):
                kind, sender, mid = msg.get("type"), normalise_phone(msg.get("from") or ""), msg.get("id")
                if kind not in FILE_KINDS or not mid:
                    continue  # intake only (decision 012): text and reactions are not files
                media = msg.get(kind) or {}
                ok = sender in allowed
                row = dict(message_id=mid, sender=sender, status="queued" if ok else "ignored",
                           media_id=media.get("id") if ok else None, mime=media.get("mime_type") if ok else None,
                           filename=media.get("filename") if ok else None)
                new = c.execute(pg_insert(schema.whatsapp_inbox).values(**row)
                                .on_conflict_do_nothing(index_elements=["message_id"])
                                .returning(schema.whatsapp_inbox.c.id)).first()
                if new is not None and not ok:
                    audit(c, actor="whatsapp", action="whatsapp.ignored", entity_ref=f"whatsapp:{new.id}",
                          reason="sender is not an allowed family phone")
        return {"ok": True}

    return router
