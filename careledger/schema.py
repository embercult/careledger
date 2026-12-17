"""Tables (SQLAlchemy Core). Migrations in migrations/ create them; this module is for queries."""
from __future__ import annotations

from sqlalchemy import (BigInteger, Boolean, Column, DateTime, Enum, ForeignKey, Integer, LargeBinary, MetaData,
                        Table, Text, UniqueConstraint, func)
from sqlalchemy.dialects.postgresql import UUID

metadata = MetaData()

SOURCE = Enum("synthetic", "public_dataset", "none", name="document_source")
DOC_STATUS = Enum("received", "rejected", "processing", "done", "dead", name="document_status")
STEP_STATUS = Enum("queued", "running", "done", "dead", name="step_status")
OUTCOME = Enum("ok", "error", "lease_lost", name="attempt_outcome")

users = Table(
    "users", metadata,
    Column("id", Integer, primary_key=True),
    Column("name", Text, nullable=False, unique=True),
    Column("password_hash", Text, nullable=False),
)

documents = Table(
    "documents", metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("channel", Text, nullable=False),
    Column("channel_message_id", Text),
    Column("sender", Text),
    Column("sha256", Text, nullable=False, index=True),
    Column("duplicate_of", UUID(as_uuid=True), ForeignKey("documents.id")),
    Column("source", SOURCE, nullable=False),
    Column("source_ok", Boolean, nullable=False),
    Column("reject_reason", Text),
    Column("hmac_key", LargeBinary),
    Column("page_count", Integer),
    Column("blob_ref", Text),
    Column("received_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("status", DOC_STATUS, nullable=False),
    Column("uploaded_by", Integer, ForeignKey("users.id")),
)

steps = Table(
    "steps", metadata,
    Column("id", BigInteger, primary_key=True),
    Column("document_id", UUID(as_uuid=True), ForeignKey("documents.id"), nullable=False),
    Column("step", Text, nullable=False),
    Column("status", STEP_STATUS, nullable=False, server_default="queued"),
    Column("attempts", Integer, nullable=False, server_default="0"),
    Column("max_attempts", Integer, nullable=False, server_default="5"),
    Column("run_after", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("lease_until", DateTime(timezone=True)),
    Column("lease_token", UUID(as_uuid=True)),
    Column("last_error", Text),
    Column("output_ref", Text),
    UniqueConstraint("document_id", "step", name="uq_steps_document_step"),
)

step_attempts = Table(
    "step_attempts", metadata,
    Column("id", BigInteger, primary_key=True),
    Column("step_id", BigInteger, ForeignKey("steps.id"), nullable=False),
    Column("attempt", Integer, nullable=False),
    Column("started_at", DateTime(timezone=True), nullable=False),
    Column("ended_at", DateTime(timezone=True)),
    Column("outcome", OUTCOME),
    Column("error", Text),
    Column("worker", Text, nullable=False),
)
