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
from careledger.intake import ingest, precheck

MAX_ATTEMPTS = 3
STALE_MINUTES = 10  # a worker that claimed a file this long ago and never finished has died
BACKOFF_S = 30  # wait 30 s, then 60 s, before trying a failed download or intake again
REASONS = {  # plain words for the source guard's and the size check's codes (same meaning as the web Inbox)
    "qr_missing": "it is not a CareLedger synthetic report or an approved dataset image",
    "qr_bad_signature": "its test code is not valid",
    "pii_not_checked": "its privacy check is not recorded yet",
    "unsupported_type": "only PDF, PNG and JPEG files can be read",
    "unreadable_file": "the file could not be opened",
    "too_many_pages": "it has too many pages",
    "page_too_large": "a page is too large",
    "too_large": "the file is too large",
    "empty_file": "the file is empty",
}


class MediaSource(Protocol):
    def fetch(self, media_id: str) -> bytes: ...


class Messenger(Protocol):
    def send(self, family_phone: str, body: str, in_reply_to: str) -> None: ...


class FolderMedia:
    """The simulator's media store: one file per media id."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)

    def fetch(self, media_id: str) -> bytes:
        if not media_id or Path(media_id).name != media_id or media_id in (".", ".."):
            raise ValueError(f"not a media id: {media_id!r}")  # never a path out of the media folder
        path = self.folder / media_id
        if not path.is_file():
            raise FileNotFoundError(f"media {media_id} not found (expired?)")
        return path.read_bytes()


    def discard(self, media_id: str) -> None:
        """Intake keeps the document (or only its fingerprint when refused), never this copy of the file."""
        if media_id and Path(media_id).name == media_id:
            (self.folder / media_id).unlink(missing_ok=True)


class OutboxMessenger:
    """Records only; the simulator shows the outbox as the family member's phone would."""

    def send(self, family_phone: str, body: str, in_reply_to: str) -> None:
        return None


def _reply(c, messenger, row, body: str) -> None:
    c.execute(insert(schema.whatsapp_outbox).values(family_phone=row.family_phone, body=body, in_reply_to=row.message_id))
    messenger.send(row.family_phone, body, row.message_id)


def _failed_attempt(engine, messenger, row_id: int, error: str) -> None:
    """Count a failed download or intake: try again after a backoff, or give up and tell the family_phone."""
    inbox = schema.whatsapp_inbox
    with engine.begin() as c:
        row = c.execute(select(inbox).where(inbox.c.id == row_id).with_for_update()).one()
        attempts = row.attempts + 1
        if attempts >= MAX_ATTEMPTS:
            c.execute(update(inbox).where(inbox.c.id == row_id).values(attempts=attempts, error=error[:300],
                                                                      status="failed"))
            _reply(c, messenger, row, "Sorry, this file could not be read. Please send it again.")
        else:
            c.execute(update(inbox).where(inbox.c.id == row_id).values(
                attempts=attempts, error=error[:300], status="queued",
                next_attempt_at=text(f"now() + interval '{BACKOFF_S * 2 ** (attempts - 1)} seconds'")))


def process_inbox(engine, settings, guard, media: MediaSource, messenger: Messenger, *, limit: int = 20) -> int:
    """Handle up to `limit` files that are due; returns how many were picked up."""
    inbox, docs = schema.whatsapp_inbox, schema.documents
    handled = 0
    for _ in range(limit):
        with engine.begin() as c:
            stale = text(f"now() - interval '{STALE_MINUTES} minutes'")
            due = (inbox.c.status == "queued") & (inbox.c.next_attempt_at.is_(None) | (inbox.c.next_attempt_at <= text("now()")))
            row = c.execute(select(inbox).where(due | ((inbox.c.status == "processing") & (inbox.c.claimed_at < stale)))
                            .order_by(inbox.c.id).with_for_update(skip_locked=True).limit(1)).first()
            if row is None:
                return handled
            handled += 1
            if row.status == "processing":  # its worker died mid-way: that counts as an attempt
                if row.attempts + 1 >= MAX_ATTEMPTS:
                    c.execute(update(inbox).where(inbox.c.id == row.id).values(attempts=row.attempts + 1,
                                                                              status="failed", error="worker died"))
                    _reply(c, messenger, row, "Sorry, this file could not be read. Please send it again.")
                    continue
                c.execute(update(inbox).where(inbox.c.id == row.id).values(attempts=row.attempts + 1))
            allowed = c.execute(select(schema.family_phones.c.phone)
                                .where(schema.family_phones.c.phone == row.family_phone)).first()
            if allowed is None:  # removed from the family list after sending: drop it like a stranger's
                c.execute(update(inbox).where(inbox.c.id == row.id).values(status="ignored", media_id=None, mime=None,
                                                                          filename=None))
                continue
            # Crash recovery: intake already ran for this message (unique on channel + message id).
            existing = c.execute(select(docs.c.id, docs.c.status, docs.c.reject_reason, docs.c.repeat_of)
                                 .where(docs.c.channel == "whatsapp", docs.c.channel_message_id == row.message_id)).first()
            if existing is not None:
                c.execute(update(inbox).where(inbox.c.id == row.id).values(status="done", document_id=existing.id))
                replied = c.execute(select(schema.whatsapp_outbox.c.id)
                                    .where(schema.whatsapp_outbox.c.in_reply_to == row.message_id)).first()
                if replied is None:
                    _reply(c, messenger, row, _ack(existing.status, existing.reject_reason, existing.repeat_of))
                continue
            # Claim it before the slow part, so a second worker leaves it alone (until the claim goes stale).
            c.execute(update(inbox).where(inbox.c.id == row.id).values(status="processing", claimed_at=text("now()")))
        try:
            data = media.fetch(row.media_id)
        except Exception as exc:  # noqa: BLE001 - any download failure is retried after a wait, then reported
            _failed_attempt(engine, messenger, row.id, f"download: {exc}")
            continue
        refused = precheck(data)  # the same limits as a web upload (empty, too large, not PDF/PNG/JPEG)
        if refused:
            _discard(media, row.media_id)
            with engine.begin() as c:
                c.execute(update(inbox).where(inbox.c.id == row.id).values(status="done", error=refused))
                _reply(c, messenger, row, f"Could not use this file: {REASONS.get(refused, 'it was not accepted')}.")
            continue
        try:
            result = ingest(engine, settings, guard, data=data, filename=row.filename or row.media_id,
                            mime=row.mime or "", channel="whatsapp", channel_message_id=row.message_id,
                            family_phone=row.family_phone, user_id=None)
        except Exception as exc:  # noqa: BLE001 - never a row that retries forever: count it, then report it
            _failed_attempt(engine, messenger, row.id, f"intake: {type(exc).__name__}: {exc}")
            continue
        _discard(media, row.media_id)
        with engine.begin() as c:
            c.execute(update(inbox).where(inbox.c.id == row.id).values(status="done", document_id=result.document_id))
            _reply(c, messenger, row, _ack(result.status, result.reason, result.repeat_of))
    return handled


def _discard(media, media_id) -> None:
    if hasattr(media, "discard"):
        media.discard(media_id)


def _ack(status: str, reason: str | None, repeat_of) -> str:
    if status == "refused":
        return f"Could not use this file: {REASONS.get(reason, 'it was not accepted')}."
    if repeat_of is not None:
        return "Already received this file earlier, so there is nothing new to check."
    return "Report received. It will be ready to check in CareLedger shortly."


def pending(engine) -> int:
    with engine.connect() as c:
        return c.execute(text("SELECT count(*) FROM whatsapp_inbox WHERE status = 'queued'")).scalar()
