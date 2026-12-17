"""Foundations: users, documents, steps, step_attempts.

Frozen SQL: migrations never import the live schema module, so later edits to careledger/schema.py
cannot rewrite history. A test checks this migration and schema.py still agree.

Revision ID: 0001
"""
from alembic import op

revision = "0001"
down_revision = None

UPGRADE = r"""
CREATE TYPE document_source AS ENUM ('synthetic', 'public_dataset', 'none');
CREATE TYPE document_status AS ENUM ('received', 'rejected', 'processing', 'done', 'dead');
CREATE TYPE step_status AS ENUM ('queued', 'running', 'done', 'dead');
CREATE TYPE attempt_outcome AS ENUM ('ok', 'error', 'lease_lost');
CREATE TABLE users (
    id SERIAL NOT NULL,
    name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    PRIMARY KEY (id),
    UNIQUE (name)
);
CREATE TABLE documents (
    id UUID NOT NULL,
    channel TEXT NOT NULL,
    channel_message_id TEXT,
    sender TEXT,
    sha256 TEXT NOT NULL,
    duplicate_of UUID,
    source document_source NOT NULL,
    source_ok BOOLEAN NOT NULL,
    reject_reason TEXT,
    hmac_key BYTEA,
    page_count INTEGER,
    blob_ref TEXT,
    received_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    status document_status NOT NULL,
    uploaded_by INTEGER,
    PRIMARY KEY (id),
    FOREIGN KEY(duplicate_of) REFERENCES documents (id),
    FOREIGN KEY(uploaded_by) REFERENCES users (id)
);
CREATE INDEX ix_documents_sha256 ON documents (sha256);
CREATE TABLE steps (
    id BIGSERIAL NOT NULL,
    document_id UUID NOT NULL,
    step TEXT NOT NULL,
    status step_status DEFAULT 'queued' NOT NULL,
    attempts INTEGER DEFAULT '0' NOT NULL,
    max_attempts INTEGER DEFAULT '5' NOT NULL,
    run_after TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    lease_until TIMESTAMP WITH TIME ZONE,
    lease_token UUID,
    last_error TEXT,
    output_ref TEXT,
    PRIMARY KEY (id),
    CONSTRAINT uq_steps_document_step UNIQUE (document_id, step),
    FOREIGN KEY(document_id) REFERENCES documents (id)
);
CREATE TABLE step_attempts (
    id BIGSERIAL NOT NULL,
    step_id BIGINT NOT NULL,
    attempt INTEGER NOT NULL,
    started_at TIMESTAMP WITH TIME ZONE NOT NULL,
    ended_at TIMESTAMP WITH TIME ZONE,
    outcome attempt_outcome,
    error TEXT,
    worker TEXT NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(step_id) REFERENCES steps (id)
);
CREATE UNIQUE INDEX uq_documents_channel_message ON documents (channel, channel_message_id)
    WHERE channel_message_id IS NOT NULL;
CREATE INDEX ix_steps_ready ON steps (status, run_after);
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute("DROP TABLE step_attempts, steps, documents, users; "
               "DROP TYPE attempt_outcome, step_status, document_status, document_source;")
