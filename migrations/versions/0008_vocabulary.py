"""Step 9: the glossary's names (CONTEXT.md) down to the database (decision 070).

Renames tables, columns, enum types and values, indexes, stored gate keys and queue kinds in place, so no row is
lost. The audit log's old action names and references are rewritten too, and its hash chain is recomputed from the
start. The trigger that keeps the log append-only is switched off for this one migration only. Nothing was live
when this ran. A caregiver's own words (the reason given when rejecting a value) are never rewritten. After it,
run `python -m careledger.audit reanchor` so the anchor file matches the new chain.

Frozen: the hash function below is a copy of careledger.audit._row_hash as it was at this revision.

Revision ID: 0008
"""
import hashlib
import json
import re
from datetime import timezone

from alembic import op
from sqlalchemy import text

revision = "0008"
down_revision = "0007"

GENESIS = "0" * 64

STATUSES = {"auto_accepted": "auto_checked", "suppressed_duplicate": "already_shown", "superseded": "replaced"}
KINDS = {"fact": "value", "page": "unreadable_page"}
ACTIONS = {
    "fact.corrected": "value.corrected", "fact.extracted": "value.extracted", "fact.regrouped": "value.regrouped",
    "fact.rejected": "value.rejected", "fact.routed": "value.routed", "fact.verified": "value.verified",
    "fact.superseded_by_amendment": "value.replaced_by_amendment", "fact.unsuppressed": "value.shown_again",
    "report.duplicate_suppressed": "report.resent",
}
# Words inside audit references and reasons (ids follow them, so they are matched with their punctuation).
TEXT = [("fact:", "value:"), ("review_item:", "review_queue:"), ("supersedes ", "replaces "),
        ("auto_accepted", "auto_checked"), ("suppressed_duplicate", "already_shown"), ("superseded", "replaced"),
        ("unchanged values suppressed", "unchanged values already shown"),
        ("read_b_agrees", "table_read_agrees"), (" facts, ", " values, ")]
FREE_TEXT = ("fact.rejected", "value.rejected")  # their reason is what a caregiver typed: left as written
# Constraint and sequence names follow their tables: (table after the rename, old prefix, new prefix, column renames)
NAMES = [("report_values", "facts_", "report_values_", {"supersedes": "replaces"}),
         ("review_queue", "review_items_", "review_queue_", {"fact_id": "value_id"}),
         ("family_phones", "allowed_senders_", "family_phones_", {}),
         ("reports", "reports_", "reports_", {"duplicate_of": "resent_of"}),
         ("documents", "documents_", "documents_", {"duplicate_of": "repeat_of"})]
SEQUENCES = [("review_items_id_seq", "review_queue_id_seq")]

RENAMES = [  # (table, old column, new column) on tables that keep their names
    ("documents", "sender", "family_phone"),
    ("documents", "duplicate_of", "repeat_of"),
    ("reports", "duplicate_of", "resent_of"),
    ("whatsapp_inbox", "sender", "family_phone"),
    ("whatsapp_outbox", "to_phone", "family_phone"),
]
VALUE_COLUMNS = [("read_a", "model_read"), ("read_b", "table_read"), ("analyte_key", "lab_test_key"),
                 ("supersedes", "replaces")]


def _canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode()


def _row_hash(prev, ts, actor, action, entity_ref, document_id, before_hmac, after_hmac, reason) -> str:
    payload = [prev, ts.astimezone(timezone.utc).isoformat(timespec="microseconds"), actor, action, entity_ref,
               str(document_id) if document_id else None, before_hmac, after_hmac, reason]
    return hashlib.sha256(_canonical(payload)).hexdigest()


def _rewrite_audit(actions: dict, words: list[tuple[str, str]]) -> None:
    """Rename the old events' words, then recompute every hash in order: the chain stays verifiable."""
    conn = op.get_bind()
    conn.execute(text("ALTER TABLE audit_events DISABLE TRIGGER audit_events_append_only"))
    prev = GENESIS
    for r in conn.execute(text("SELECT * FROM audit_events ORDER BY id")).all():
        action = actions.get(r.action, r.action)
        ref, reason = r.entity_ref, r.reason
        for old, new in words:
            ref = ref.replace(old, new) if ref else ref
            if reason and r.action not in FREE_TEXT:
                reason = re.sub(re.escape(old), new, reason)
        h = _row_hash(prev, r.ts, r.actor, action, ref, r.document_id, r.before_hmac, r.after_hmac, reason)
        conn.execute(text("UPDATE audit_events SET action = :a, entity_ref = :e, reason = :r, prev_hash = :p, "
                          "hash = :h WHERE id = :id"),
                     {"a": action, "e": ref, "r": reason, "p": prev, "h": h, "id": r.id})
        prev = h
    conn.execute(text("ALTER TABLE audit_events ENABLE TRIGGER audit_events_append_only"))


def _rename_names(down: bool) -> None:
    conn = op.get_bind()
    for table, old_prefix, new_prefix, columns in NAMES:
        src, dst = (new_prefix, old_prefix) if down else (old_prefix, new_prefix)
        cols = {v: k for k, v in columns.items()} if down else columns
        for (name,) in conn.execute(text("SELECT conname FROM pg_constraint WHERE conrelid = CAST(:t AS regclass)"),
                                    {"t": table}).all():
            if not name.startswith(src):
                continue
            new = dst + name[len(src):]
            for a, b in cols.items():
                new = new.replace(f"_{a}_", f"_{b}_")
            if new == name:
                continue
            conn.execute(text(f'ALTER TABLE {table} RENAME CONSTRAINT "{name}" TO "{new}"'))
    for old, new in SEQUENCES:
        a, b = (new, old) if down else (old, new)
        conn.execute(text(f"ALTER SEQUENCE IF EXISTS {a} RENAME TO {b}"))


def _queue_reasons(words: list[tuple[str, str]]) -> None:
    for old, new in words:
        op.execute(f"UPDATE {{t}} SET reason = replace(reason, '{old}', '{new}') WHERE reason LIKE '%{old}%'"
                   .format(t="review_queue"))


def _gate_key(old: str, new: str) -> str:
    return (f"UPDATE {{t}} SET gates = (gates - '{old}') || jsonb_build_object('{new}', gates -> '{old}') "
            f"WHERE gates ? '{old}'")


def upgrade() -> None:
    op.execute("ALTER TABLE facts RENAME TO report_values")
    for old, new in VALUE_COLUMNS:
        op.execute(f"ALTER TABLE report_values RENAME COLUMN {old} TO {new}")
    op.execute("ALTER TYPE fact_status RENAME TO value_status")
    for old, new in STATUSES.items():
        op.execute(f"ALTER TYPE value_status RENAME VALUE '{old}' TO '{new}'")
    op.execute("ALTER INDEX ix_facts_report RENAME TO ix_report_values_report")
    op.execute(_gate_key("read_b_agrees", "table_read_agrees").format(t="report_values"))

    op.execute("ALTER TABLE review_items RENAME TO review_queue")
    op.execute("ALTER TABLE review_queue RENAME COLUMN fact_id TO value_id")
    op.execute("ALTER INDEX ix_review_items_open RENAME TO ix_review_queue_open")
    for old, new in KINDS.items():
        op.execute(f"ALTER TYPE review_kind RENAME VALUE '{old}' TO '{new}'")

    op.execute("ALTER TABLE allowed_senders RENAME TO family_phones")
    for table, old, new in RENAMES:
        op.execute(f"ALTER TABLE {table} RENAME COLUMN {old} TO {new}")
    _rename_names(down=False)
    _queue_reasons([("read_b_agrees", "table_read_agrees")])
    _rewrite_audit(ACTIONS, TEXT)


def downgrade() -> None:
    _rewrite_audit({v: k for k, v in ACTIONS.items()}, [(new, old) for old, new in TEXT])
    _queue_reasons([("table_read_agrees", "read_b_agrees")])
    _rename_names(down=True)
    for table, old, new in RENAMES:
        op.execute(f"ALTER TABLE {table} RENAME COLUMN {new} TO {old}")
    op.execute("ALTER TABLE family_phones RENAME TO allowed_senders")

    for old, new in KINDS.items():
        op.execute(f"ALTER TYPE review_kind RENAME VALUE '{new}' TO '{old}'")
    op.execute("ALTER INDEX ix_review_queue_open RENAME TO ix_review_items_open")
    op.execute("ALTER TABLE review_queue RENAME COLUMN value_id TO fact_id")
    op.execute("ALTER TABLE review_queue RENAME TO review_items")

    op.execute(_gate_key("table_read_agrees", "read_b_agrees").format(t="report_values"))
    op.execute("ALTER INDEX ix_report_values_report RENAME TO ix_facts_report")
    for old, new in STATUSES.items():
        op.execute(f"ALTER TYPE value_status RENAME VALUE '{new}' TO '{old}'")
    op.execute("ALTER TYPE value_status RENAME TO fact_status")
    for old, new in VALUE_COLUMNS:
        op.execute(f"ALTER TABLE report_values RENAME COLUMN {new} TO {old}")
    op.execute("ALTER TABLE report_values RENAME TO facts")
