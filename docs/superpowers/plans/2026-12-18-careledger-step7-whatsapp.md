# CareLedger Step 7 — WhatsApp adapter and simulator

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** a family member forwards a report photo or PDF to a WhatsApp number, and it lands in the same pipeline as a web upload, with a one-line acknowledgement. The design calls this "WhatsApp adapter (signed webhook, ack 200, enqueue; simulator for tests)"; live Meta wiring is a stretch goal.

**Architecture:** `careledger/whatsapp/` holds:
- `webhook.py`, the FastAPI routes:
  - `GET` answers Meta's verification challenge;
  - `POST` checks `X-Hub-Signature-256` (HMAC-SHA256 of the raw body with the app secret), records each image or document message from an allowed sender in `whatsapp_inbox` (unique on Meta's message id, so retries are no-ops), and returns 200 at once.
- `inbox.py`: the worker drains the inbox. It fetches the media through a `MediaSource`, calls the same `ingest()` with `channel="whatsapp"` and `channel_message_id` set to the message id, and sends a one-line acknowledgement through a `Messenger`, recorded in `whatsapp_outbox`.
- `simulator.py`: a local "Meta" that stores media, signs and posts webhooks exactly as Meta does, and shows the outbox. `MediaSource` and `Messenger` have simulator implementations only. The Graph API versions are the stretch goal and are not built.

**Spec:** design §2 goal 1, §5 (adapter), §6 (`allowed_senders`; documents' channel and channel_message_id), decision 012 (intake only, a one-line ack, several family phones).

## Global Constraints
- Approved sources only: a WhatsApp file passes the same `SourceGuard` as an upload, and a rejection is acknowledged with its plain reason.
- An unknown sender's message is recorded as ignored (audited, with no file kept) and gets no reply.
- Signature failures get a 401 and nothing is stored.
- No secrets in code: `WHATSAPP_APP_SECRET` and `WHATSAPP_VERIFY_TOKEN` come from `.env`.
- Commits carry no Claude attribution.

## Review Focus
1. **Meta retries a webhook:** the same message must never become two documents. Pinned by `test_retried_webhook_is_one_document`.
2. **A forged or unsigned post:** 401, nothing stored. Pinned by `test_bad_signature_is_refused`.
3. **Media fetch fails** (expired id): the inbox row fails visibly after bounded attempts; no half document.

### Task 1: Webhook and inbox table
- Migration 0007: `allowed_senders(phone text primary key, label)`, `whatsapp_inbox(id, message_id unique, sender, media_id, mime, filename, received_at, status, attempts, document_id, error)` and `whatsapp_outbox(id, to_phone, body, in_reply_to, sent_at)`.
- Tests: `test_verification_challenge`, `test_bad_signature_is_refused`, `test_unknown_sender_is_ignored`, `test_retried_webhook_is_one_document`, `test_text_message_is_not_a_file`.

### Task 2: Inbox processing in the worker
- `process_inbox(engine, settings, media, messenger) -> int` is called from the worker loop.
- Tests: `test_whatsapp_pdf_becomes_a_document_and_is_acknowledged`, `test_rejected_file_is_acknowledged_with_its_reason`, `test_failed_media_fetch_gives_up_after_three_attempts`.

### Task 3: Simulator command and end-to-end check
- `python -m careledger.whatsapp.simulator send FILE --from PHONE` posts to the running API and prints the outbox.
- Tests: an end-to-end run through the TestClient (webhook → inbox → pipeline with the stand-in → facts → acknowledgement), and `test_simulator_signs_like_meta`.

### Task 4: UI and docs
- The Inbox shows the channel and the sender.
- `allowed_senders` is managed by a CLI (`python -m careledger.whatsapp senders add +91…`).
- Decision 069, README and showcase notes.
