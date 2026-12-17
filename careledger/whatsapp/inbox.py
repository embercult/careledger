"""The worker's side of WhatsApp intake (decision 069): fetch each queued file, run it through the same intake as a
web upload (same source guard, same duplicate check), and reply with one line.

`MediaSource` and `Messenger` are where Meta's Graph API would plug in (the stretch goal; not built). Here:
`FolderMedia` reads files the simulator stored, and `OutboxMessenger` only records the reply in `whatsapp_outbox`,
which is the simulator's "phone screen" and the record of everything CareLedger sent.
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol

from sqlalchemy import insert, select, text, update

from careledger import schema
from careledger.intake import ingest

MAX_ATTEMPTS = 3
STALE_MINUTES = 10  # a worker that claimed a file this long ago and never finished has died
REASONS = {  # plain words for the source guard's codes (same meaning as the web Inbox)
    "qr_missing": "it is not a CareLedger synthetic report or an approved dataset image",
    "qr_bad_signature": "its test code is not valid",
    "pii_not_checked": "its privacy check is not recorded yet",
    "unsupported_type": "only PDF, PNG and JPEG files can be read",
    "unreadable_file": "the file could not be opened",
    "too_many_pages": "it has too many pages",
    "page_too_large": "a page is too large",
}


class MediaSource(Protocol):
    def fetch(self, media_id: str) -> bytes: ...


class Messenger(Protocol):
    def send(self, to_phone: str, body: str, in_reply_to: str) -> None: ...


class FolderMedia:
    """The simulator's media store: one file per media id."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)

    def fetch(self, media_id: str) -> bytes:
        path = self.folder / media_id
        if not path.is_file():
            raise FileNotFoundError(f"media {media_id} not found (expired?)")
        return path.read_bytes()


class OutboxMessenger:
    """Records only; the simulator shows the outbox as the family member's phone would."""

    def send(self, to_phone: str, body: str, in_reply_to: str) -> None:
        return None


def _reply(c, messenger, row, body: str) -> None:
    c.execute(insert(schema.whatsapp_outbox).values(to_phone=row.sender, body=body, in_reply_to=row.message_id))
    messenger.send(row.sender, body, row.message_id)


def process_inbox(engine, settings, guard, media: MediaSource, messenger: Messenger, *, limit: int = 20) -> int:
    """Handle up to `limit` queued files; returns how many rows were handled (done, failed or retried)."""
    inbox, docs = schema.whatsapp_inbox, schema.documents
    handled = 0
    for _ in range(limit):
        with engine.begin() as c:
            stale = text(f"now() - interval '{STALE_MINUTES} minutes'")
            row = c.execute(select(inbox).where((inbox.c.status == "queued") | (
                (inbox.c.status == "processing") & (inbox.c.claimed_at < stale))).order_by(inbox.c.id)
                            .with_for_update(skip_locked=True).limit(1)).first()
            if row is None:
                return handled
            # Claim it before the slow part, so a second worker leaves it alone (until the claim goes stale).
            c.execute(update(inbox).where(inbox.c.id == row.id).values(status="processing", claimed_at=text("now()")))
            handled += 1
            # Crash recovery: intake already ran for this message (unique on channel + message id).
            existing = c.execute(select(docs.c.id).where(docs.c.channel == "whatsapp",
                                                         docs.c.channel_message_id == row.message_id)).scalar()
            if existing is not None:
                c.execute(update(inbox).where(inbox.c.id == row.id).values(status="done", document_id=existing))
                continue
            try:
                data = media.fetch(row.media_id)
            except Exception as exc:  # noqa: BLE001 - any fetch failure is retried, then reported
                attempts = row.attempts + 1
                failed = attempts >= MAX_ATTEMPTS
                c.execute(update(inbox).where(inbox.c.id == row.id).values(
                    attempts=attempts, error=str(exc)[:300], status="failed" if failed else "queued"))
                if failed:
                    _reply(c, messenger, row, "Sorry, this file could not be downloaded. Please send it again.")
                continue
        # Intake takes its own locks and transaction (it renders pages first); the row is claimed by status below.
        result = ingest(engine, settings, guard, data=data, filename=row.filename or row.media_id,
                        mime=row.mime or "", channel="whatsapp", channel_message_id=row.message_id,
                        sender=row.sender, user_id=None)
        with engine.begin() as c:
            c.execute(update(inbox).where(inbox.c.id == row.id).values(status="done", document_id=result.document_id))
            if result.status == "rejected":
                body = f"Could not use this file: {REASONS.get(result.reason, 'it was not accepted')}."
            elif result.duplicate_of is not None:
                body = "Already received this file earlier, so there is nothing new to check."
            else:
                body = "Report received. It will be ready to check in CareLedger shortly."
            _reply(c, messenger, row, body)
    return handled


def pending(engine) -> int:
    with engine.connect() as c:
        return c.execute(text("SELECT count(*) FROM whatsapp_inbox WHERE status = 'queued'")).scalar()
