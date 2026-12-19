"""Tables (SQLAlchemy Core). Migrations in migrations/ create them; this module is for queries."""
from __future__ import annotations

from sqlalchemy import (BigInteger, Boolean, Column, Date, DateTime, Enum, Float, ForeignKey, Index, Integer,
                        LargeBinary, MetaData, PrimaryKeyConstraint, Table, Text, UniqueConstraint, func, text)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID

metadata = MetaData()

SOURCE = Enum("synthetic", "public_dataset", "none", name="document_source")
DOC_STATUS = Enum("received", "refused", "processing", "done", "dead", "erased", name="document_status")
STEP_STATUS = Enum("queued", "running", "done", "dead", name="step_status")
OUTCOME = Enum("ok", "error", "lease_lost", "deferred", name="attempt_outcome")
WORD_SOURCE = Enum("text_layer", "ocr", name="word_source")
VALUE_STATUS = Enum("extracted", "auto_checked", "needs_review", "verified", "rejected", "replaced",
                   "already_shown", name="value_status")
REVIEW_KIND = Enum("value", "patient", "unreadable_page", "grouping", name="review_kind")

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
    Column("family_phone", Text),
    Column("sha256", Text, nullable=False, index=True),
    Column("repeat_of", UUID(as_uuid=True), ForeignKey("documents.id")),
    Column("source", SOURCE, nullable=False),
    Column("source_ok", Boolean, nullable=False),
    Column("reject_reason", Text),
    Column("hmac_key", LargeBinary),
    Column("page_count", Integer),
    Column("blob_ref", Text),
    Column("received_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("status", DOC_STATUS, nullable=False),
    Column("uploaded_by", Integer, ForeignKey("users.id")),
    Index("uq_documents_channel_message", "channel", "channel_message_id", unique=True,
          postgresql_where=text("channel_message_id IS NOT NULL")),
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
    Column("quota_since", DateTime(timezone=True)),  # first quota wait since the last requeue (72 h cap)
    Column("output_ref", Text),
    Column("deferrals", Integer, nullable=False, server_default="0"),
    UniqueConstraint("document_id", "step", name="uq_steps_document_step"),
    Index("ix_steps_ready", "status", "run_after"),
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

pages = Table(
    "pages", metadata,
    Column("id", BigInteger, primary_key=True),
    Column("document_id", UUID(as_uuid=True), ForeignKey("documents.id"), nullable=False),
    Column("page_no", Integer, nullable=False),
    Column("image_ref", Text, nullable=False),
    Column("width_px", Integer, nullable=False),
    Column("height_px", Integer, nullable=False),
    Column("rotation", Integer, nullable=False, server_default="0"),
    Column("word_source", WORD_SOURCE),
    Column("text_layer_ok", Boolean),
    Column("header", JSONB),  # model read's page header (lab, dates, patient name); null if the model read nothing
    UniqueConstraint("document_id", "page_no", name="uq_pages_document_page"),
)

words = Table(
    "words", metadata,
    Column("id", BigInteger, primary_key=True),
    Column("page_id", BigInteger, ForeignKey("pages.id"), nullable=False),
    Column("word_id", Text, nullable=False),
    Column("text", Text, nullable=False),
    Column("norm_text", Text, nullable=False),
    Column("x0", Float, nullable=False),
    Column("y0", Float, nullable=False),
    Column("x1", Float, nullable=False),
    Column("y1", Float, nullable=False),
    Column("angle", Float, nullable=False, server_default="0"),
    Column("ocr_confidence", Float),
    UniqueConstraint("page_id", "word_id", name="uq_words_page_word"),
)

patients = Table(
    "patients", metadata,
    Column("id", Integer, primary_key=True),
    Column("display_name", Text, nullable=False, unique=True),
    Column("name_variants", ARRAY(Text), nullable=False, server_default="{}"),
    Column("sex", Text),
    Column("birth_year", Integer),
)

reports = Table(
    "reports", metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("document_id", UUID(as_uuid=True), ForeignKey("documents.id"), nullable=False),
    Column("patient_id", Integer, ForeignKey("patients.id")),
    Column("lab_name", Text),
    Column("collection_date", Date),
    Column("report_date", Date),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("layout_fingerprint", Text),
    Column("trust_counted", Boolean, nullable=False, server_default="false"),
    Column("header_name", Text),  # the patient name model read found in the header
    Column("content_signature", Text),
    Column("resent_of", UUID(as_uuid=True), ForeignKey("reports.id")),
    Column("amends", UUID(as_uuid=True), ForeignKey("reports.id")),
    Column("grouped", Boolean, nullable=False, server_default="false"),  # the group step has run (idempotence)
    Index("ix_reports_layout", "layout_fingerprint"),
    Index("ix_reports_document", "document_id"),
    Index("ix_reports_signature", "content_signature"),
)

report_pages = Table(
    "report_pages", metadata,
    Column("report_id", UUID(as_uuid=True), ForeignKey("reports.id"), nullable=False),
    Column("page_id", BigInteger, ForeignKey("pages.id"), nullable=False),
    Column("ord", Integer, nullable=False),
    PrimaryKeyConstraint("report_id", "page_id", name="pk_report_pages"),
)

report_values = Table(
    "report_values", metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("report_id", UUID(as_uuid=True), ForeignKey("reports.id"), nullable=False),
    Column("page_id", BigInteger, ForeignKey("pages.id"), nullable=False),
    Column("row_index", Integer, nullable=False),
    Column("label_raw", Text, nullable=False),
    Column("value_raw", Text, nullable=False),
    Column("unit_raw", Text),
    Column("range_raw", Text),
    Column("flag_raw", Text),
    Column("label_text", Text),
    Column("unit_text", Text),
    Column("provenance", JSONB, nullable=False),
    Column("model_read", JSONB, nullable=False),
    Column("gates", JSONB, nullable=False),
    Column("status", VALUE_STATUS, nullable=False),
    Column("replaces", UUID(as_uuid=True), ForeignKey("report_values.id")),
    Column("reviewed_by", Integer, ForeignKey("users.id")),
    Column("reviewed_at", DateTime(timezone=True)),
    Column("version", Integer, nullable=False, server_default="1"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("lab_test_key", Text),
    Column("loinc", Text),
    Column("value_type", Text),
    Column("value_num", Float),
    Column("unit_canonical", Text),
    Column("value_canonical", Float),
    Column("table_read", JSONB),
)

review_queue = Table(
    "review_queue", metadata,
    Column("id", BigInteger, primary_key=True),
    Column("kind", REVIEW_KIND, nullable=False),
    Column("value_id", UUID(as_uuid=True), ForeignKey("report_values.id")),
    Column("report_id", UUID(as_uuid=True), ForeignKey("reports.id")),
    Column("page_id", BigInteger, ForeignKey("pages.id")),
    Column("other_report_id", UUID(as_uuid=True), ForeignKey("reports.id")),  # "same report as this one?"
    Column("reason", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("resolved_by", Integer, ForeignKey("users.id")),
    Column("resolved_at", DateTime(timezone=True)),
)

audit_events = Table(
    "audit_events", metadata,
    Column("id", BigInteger, primary_key=True),
    Column("ts", DateTime(timezone=True), nullable=False),
    Column("actor", Text, nullable=False),
    Column("action", Text, nullable=False),
    Column("entity_ref", Text, nullable=False),
    Column("document_id", UUID(as_uuid=True)),
    Column("before_hmac", Text),
    Column("after_hmac", Text),
    Column("reason", Text),
    Column("prev_hash", Text, nullable=False),
    Column("hash", Text, nullable=False),
)

llm_cache = Table(
    "llm_cache", metadata,
    Column("key", Text, primary_key=True),
    Column("document_id", UUID(as_uuid=True), nullable=False),
    Column("response", JSONB, nullable=False),
    Column("model", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

llm_calls = Table(
    "llm_calls", metadata,
    Column("id", BigInteger, primary_key=True),
    Column("step_attempt_id", BigInteger, ForeignKey("step_attempts.id")),
    Column("document_id", UUID(as_uuid=True), nullable=False),
    Column("page_no", Integer, nullable=False),
    Column("model", Text, nullable=False),
    Column("cache_hit", Boolean, nullable=False),
    Column("latency_s", Float),
    Column("input_tokens", Integer),
    Column("output_tokens", Integer),
    Column("finish_reason", Text),
    Column("outcome", Text, nullable=False),
    Column("error", Text),
    Column("ts", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

layouts = Table(
    "layouts", metadata,
    Column("fingerprint", Text, primary_key=True),
    Column("lab_name", Text),
    Column("clean_verified_reports", Integer, nullable=False, server_default="0"),
    Column("trusted", Boolean, nullable=False, server_default="false"),
    Column("trusted_at", DateTime(timezone=True)),
    Column("revoked_at", DateTime(timezone=True)),
)


# Step 7: WhatsApp intake (decision 069)
family_phones = Table(
    "family_phones", metadata,
    Column("phone", Text, primary_key=True),  # digits only, country code first, as Meta's wa_id
    Column("label", Text),
)

whatsapp_inbox = Table(
    "whatsapp_inbox", metadata,
    Column("id", BigInteger, primary_key=True),
    Column("message_id", Text, nullable=False, unique=True),  # Meta's id: a retried webhook is a no-op
    Column("family_phone", Text),  # a family phone only: a stranger's number is never kept
    Column("stranger_hash", Text),  # a keyed hash of a stranger's number, so repeats can be counted
    Column("media_id", Text),
    Column("mime", Text),
    Column("filename", Text),
    Column("received_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("status", Text, nullable=False),  # queued | processing | done | failed | ignored
    Column("attempts", Integer, nullable=False, server_default="0"),
    Column("claimed_at", DateTime(timezone=True)),  # a 'processing' row older than STALE is taken over
    Column("next_attempt_at", DateTime(timezone=True)),  # backoff after a failed download or intake
    Column("document_id", UUID(as_uuid=True), ForeignKey("documents.id")),
    Column("error", Text),
)

whatsapp_outbox = Table(
    "whatsapp_outbox", metadata,
    Column("id", BigInteger, primary_key=True),
    Column("family_phone", Text, nullable=False),
    Column("body", Text, nullable=False),
    Column("in_reply_to", Text),
    Column("sent_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)
