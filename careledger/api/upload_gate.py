"""ASGI gate in front of POST /api/documents, inside the session middleware.

FastAPI parses (and spools to disk) a whole multipart body before route dependencies run, so the login check
and the size limit must happen here: no session → 401 before reading anything; a declared or actual body over
the limit → 413 before the form parser sees it.
"""
from __future__ import annotations

import json

from careledger.intake import MAX_UPLOAD_BYTES

BODY_LIMIT = MAX_UPLOAD_BYTES + 1024 * 1024  # room for multipart headers around a file at the limit


async def _respond(send, status: int, body: dict) -> None:
    payload = json.dumps(body).encode()
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(payload)).encode())]})
    await send({"type": "http.response.body", "body": payload})


class UploadGate:
    def __init__(self, app, path: str = "/api/documents"):
        self.app, self.path = app, path

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST" or scope["path"] != self.path:
            return await self.app(scope, receive, send)
        if not scope.get("session", {}).get("user_id"):
            return await _respond(send, 401, {"detail": "login required"})
        headers = dict(scope.get("headers") or [])
        declared = headers.get(b"content-length")
        if declared is not None and declared.isdigit() and int(declared) > BODY_LIMIT:
            return await _respond(send, 413, {"reason": "too_large"})
        chunks, total = [], 0
        while True:
            message = await receive()
            if message["type"] != "http.request":
                return await self.app(scope, receive, send)  # client went away
            chunks.append(message.get("body", b""))
            total += len(chunks[-1])
            if total > BODY_LIMIT:
                return await _respond(send, 413, {"reason": "too_large"})
            if not message.get("more_body"):
                break
        body, sent = b"".join(chunks), False

        async def replay():
            nonlocal sent
            if sent:
                return await receive()
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}

        return await self.app(scope, replay, send)
