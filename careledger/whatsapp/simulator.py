"""A local stand-in for Meta's WhatsApp Cloud API (decision 069), so the adapter is tested end to end without a
Meta account: it stores the media where the worker's FolderMedia reads it, posts a webhook signed exactly as Meta
signs (X-Hub-Signature-256 over the raw body with the app secret), and shows the replies CareLedger recorded.

    python -m careledger.whatsapp.simulator send report.pdf --from 919800000001
    python -m careledger.whatsapp.simulator outbox --from 919800000001
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import mimetypes
import time
import uuid
from pathlib import Path

from sqlalchemy import select

from careledger import schema


def payload(message_id: str, family_phone: str, media_id: str, mime: str, filename: str) -> dict:
    kind = "document" if mime == "application/pdf" else "image"
    body = {"from": family_phone, "id": message_id, "timestamp": str(int(time.time())), "type": kind,
            kind: {"id": media_id, "mime_type": mime, **({"filename": filename} if kind == "document" else {})}}
    return {"object": "whatsapp_business_account", "entry": [{"id": "simulator", "changes": [{
        "field": "messages", "value": {"messaging_product": "whatsapp", "contacts": [{"wa_id": family_phone}],
                                       "messages": [body]}}]}]}


def signed(body: dict, secret: str) -> tuple[bytes, dict]:
    raw = json.dumps(body).encode()
    sig = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return raw, {"X-Hub-Signature-256": sig, "Content-Type": "application/json"}


def send(path: Path, *, family_phone: str, data_dir: Path, secret: str, post, url: str = "http://127.0.0.1:8000") -> dict:
    """Store the file as Meta would, then deliver the signed webhook through `post(url, content, headers)`."""
    path = Path(path)
    media_id = f"sim-{uuid.uuid4().hex[:12]}"
    store = Path(data_dir) / "whatsapp-sim" / "media"
    store.mkdir(parents=True, exist_ok=True)
    (store / media_id).write_bytes(path.read_bytes())
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    message_id = f"wamid.sim.{uuid.uuid4().hex[:16]}"
    raw, headers = signed(payload(message_id, family_phone, media_id, mime, path.name), secret)
    resp = post(f"{url}/api/whatsapp/webhook", raw, headers)
    return {"message_id": message_id, "media_id": media_id, "status_code": resp.status_code}


def outbox(engine, phone: str) -> list[str]:
    with engine.connect() as c:
        return list(c.execute(select(schema.whatsapp_outbox.c.body).where(schema.whatsapp_outbox.c.family_phone == phone)
                              .order_by(schema.whatsapp_outbox.c.id)).scalars())


def main(argv: list[str] | None = None) -> None:
    import os

    import httpx

    from careledger.db import make_engine
    from careledger.settings import load_settings

    ap = argparse.ArgumentParser(prog="python -m careledger.whatsapp.simulator")
    ap.add_argument("command", choices=["send", "outbox"])
    ap.add_argument("file", nargs="?")
    ap.add_argument("--from", dest="family_phone", required=True, help="the family phone, digits with country code")
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    args = ap.parse_args(argv)
    settings = load_settings()
    engine = make_engine(settings.database_url)
    if args.command == "send":
        secret = settings.whatsapp_app_secret or os.environ.get("WHATSAPP_APP_SECRET")
        if not secret:
            raise SystemExit("set WHATSAPP_APP_SECRET in .env (any random string for the simulator)")
        seen = len(outbox(engine, args.family_phone))  # before the webhook: the reply is the first new line
        out = send(Path(args.file), family_phone=args.family_phone, data_dir=settings.data_dir, secret=secret, url=args.url,
                   post=lambda url, content, headers: httpx.post(url, content=content, headers=headers, timeout=30))
        print(f"webhook -> {out['status_code']} ({out['message_id']}); waiting for the reply…")
        for _ in range(60):
            replies = outbox(engine, args.family_phone)
            if len(replies) > seen:
                print(f"CareLedger: {replies[-1]}")
                return
            time.sleep(1)
        print("no reply yet: is the worker running? (python -m careledger.runner.worker)")
        return
    for body in outbox(engine, args.family_phone):
        print(f"CareLedger: {body}")


if __name__ == "__main__":
    main()
