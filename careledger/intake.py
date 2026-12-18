"""Intake: approved-source check → document row (+ duplicate link) → first pipeline step (design §5)."""
from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass

from sqlalchemy import insert, select, text
from sqlalchemy.engine import Engine

from careledger import schema
from careledger.audit import append as audit, write_anchor
from careledger.blobs import store
from careledger.runner.queue import enqueue
from careledger.settings import Settings
from careledger.sources.guard import SourceGuard, sniff

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
FIRST_STEP = "pages"


@dataclass(frozen=True)
class IntakeResult:
    document_id: uuid.UUID
    status: str
    duplicate_of: uuid.UUID | None
    reason: str | None


def precheck(data: bytes) -> str | None:
    """Reasons to refuse before anything is stored: empty_file, too_large, unsupported_type."""
    if not data:
        return "empty_file"
    if len(data) > MAX_UPLOAD_BYTES:
        return "too_large"
    if sniff(data) is None:
        return "unsupported_type"
    return None


def ingest(engine: Engine, settings: Settings, guard: SourceGuard, *, data: bytes, filename: str, mime: str,
           channel: str, channel_message_id: str | None, family_phone: str | None, user_id: int | None) -> IntakeResult:
    sha = hashlib.sha256(data).hexdigest()
    verdict = guard.check(data, mime)  # slow (renders PDF pages): done before taking any lock
    doc_id = uuid.uuid4()
    base = dict(id=doc_id, channel=channel, channel_message_id=channel_message_id, family_phone=family_phone, sha256=sha,
                uploaded_by=user_id)

    if not verdict.approved:
        with engine.begin() as c:  # keep a trail of the rejection, but never the file
            c.execute(insert(schema.documents).values(**base, source="none", source_ok=False, status="rejected",
                                                      reject_reason=verdict.reason))
            audit(c, actor="system", action="document.rejected", entity_ref=f"document:{doc_id}",
                  document_id=doc_id, reason=verdict.reason)
        write_anchor(engine, settings.data_dir / "audit_anchor")
        return IntakeResult(doc_id, "rejected", None, verdict.reason)

    blob_ref = store(settings.data_dir, data)
    with engine.begin() as c:
        # Serialise intake of identical files so two simultaneous uploads cannot both become "the original".
        c.execute(text("SELECT pg_advisory_xact_lock(hashtext(:sha))"), {"sha": sha})
        original = c.execute(
            select(schema.documents.c.id)
            .where(schema.documents.c.sha256 == sha, schema.documents.c.source_ok.is_(True),
                   schema.documents.c.duplicate_of.is_(None))
            .order_by(schema.documents.c.received_at, schema.documents.c.id).limit(1)).scalar()
        c.execute(insert(schema.documents).values(**base, source=verdict.source, source_ok=True, status="received",
                                                  hmac_key=secrets.token_bytes(32), blob_ref=blob_ref,
                                                  duplicate_of=original))
        if original is None:
            enqueue(c, doc_id, FIRST_STEP)
        audit(c, actor="system", action="document.duplicate" if original else "document.received",
              entity_ref=f"document:{doc_id}", document_id=doc_id,
              reason=f"duplicate of {original}" if original else f"source={verdict.source}")
    write_anchor(engine, settings.data_dir / "audit_anchor")
    return IntakeResult(doc_id, "received", original, None)
