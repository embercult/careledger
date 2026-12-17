"""Step 7: WhatsApp intake — allowed family phones, the webhook inbox, and the acknowledgements sent.

Revision ID: 0007
"""
from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade() -> None:
    op.execute("CREATE TABLE allowed_senders (phone TEXT PRIMARY KEY, label TEXT)")
    op.execute("""CREATE TABLE whatsapp_inbox (
        id BIGSERIAL PRIMARY KEY, message_id TEXT NOT NULL UNIQUE, sender TEXT NOT NULL, media_id TEXT, mime TEXT,
        filename TEXT, received_at TIMESTAMPTZ DEFAULT now() NOT NULL, status TEXT NOT NULL,
        attempts INTEGER DEFAULT 0 NOT NULL, claimed_at TIMESTAMPTZ, next_attempt_at TIMESTAMPTZ, document_id UUID REFERENCES documents (id), error TEXT)""")
    op.execute("""CREATE TABLE whatsapp_outbox (
        id BIGSERIAL PRIMARY KEY, to_phone TEXT NOT NULL, body TEXT NOT NULL, in_reply_to TEXT,
        sent_at TIMESTAMPTZ DEFAULT now() NOT NULL)""")


def downgrade() -> None:
    op.execute("DROP TABLE whatsapp_outbox, whatsapp_inbox, allowed_senders")
