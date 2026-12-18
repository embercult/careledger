"""Migration 0008 (step 9): the glossary's names down to the database, on data written by the step-7 schema."""
import json
import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from careledger.audit import GENESIS, _row_hash, verify_chain

DB = "careledger_mig0008"


def _alembic(url: str, target: str, down: bool = False) -> None:
    from alembic import command
    from alembic.config import Config

    from careledger.db import ROOT

    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.attributes["url"] = url
    (command.downgrade if down else command.upgrade)(cfg, target)


@pytest.fixture
def url_at_0007(db_url):
    admin = create_engine(make_url(db_url).set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)"))
        c.execute(text(f"CREATE DATABASE {DB}"))
    url = make_url(db_url).set(database=DB).render_as_string(hide_password=False)
    _alembic(url, "0007")
    yield url
    with admin.connect() as c:
        c.execute(text(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)"))
    admin.dispose()


def _old_audit(c, prev, action, entity_ref, reason=None):
    ts = datetime.now(timezone.utc)
    h = _row_hash(prev, ts, "worker:test", action, entity_ref, None, None, None, reason)
    c.execute(text("INSERT INTO audit_events (ts, actor, action, entity_ref, reason, prev_hash, hash) "
                   "VALUES (:ts, 'worker:test', :a, :e, :r, :p, :h)"),
              {"ts": ts, "a": action, "e": entity_ref, "r": reason, "p": prev, "h": h})
    return h


def _seed_step7(url):
    """One of everything, written in the step-7 (0007) shape."""
    doc, rep, fact, old_fact = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    eng = create_engine(url)
    with eng.begin() as c:
        c.execute(text("INSERT INTO allowed_senders (phone, label) VALUES ('919800000001', 'Mum')"))
        c.execute(text("INSERT INTO documents (id, channel, channel_message_id, sender, sha256, source, source_ok, status) "
                       "VALUES (:d, 'whatsapp', 'wamid.1', '919800000001', :s, 'synthetic', true, 'done')"),
                  {"d": doc, "s": "a" * 64})
        c.execute(text("INSERT INTO whatsapp_inbox (message_id, sender, status, document_id) "
                       "VALUES ('wamid.1', '919800000001', 'done', :d)"), {"d": doc})
        c.execute(text("INSERT INTO whatsapp_outbox (to_phone, body, in_reply_to) "
                       "VALUES ('919800000001', 'Report received.', 'wamid.1')"))
        page = c.execute(text("INSERT INTO pages (document_id, page_no, image_ref, width_px, height_px) "
                              "VALUES (:d, 1, 'blobs/x', 100, 100) RETURNING id"), {"d": doc}).scalar()
        c.execute(text("INSERT INTO reports (id, document_id) VALUES (:r, :d)"), {"r": rep, "d": doc})
        c.execute(text("INSERT INTO reports (id, document_id, duplicate_of) VALUES (:r2, :d, :r)"), {"r2": uuid.uuid4(), "d": doc, "r": rep})
        c.execute(text("INSERT INTO documents (id, channel, sha256, source, source_ok, status, duplicate_of) "
                       "VALUES (:d2, 'upload', :s, 'synthetic', true, 'done', :d)"), {"d2": uuid.uuid4(), "s": "a" * 64, "d": doc})
        gates = {"read_b_agrees": {"result": "pass"}, "grounded": {"result": "pass", "reasons": []}}
        hidden = uuid.uuid4()
        for fid, status, sup in ((old_fact, "superseded", None), (fact, "auto_accepted", old_fact), (hidden, "suppressed_duplicate", None)):
            c.execute(text("INSERT INTO facts (id, report_id, page_id, row_index, label_raw, value_raw, provenance, "
                           "read_a, read_b, gates, status, supersedes, analyte_key) VALUES (:f, :r, :p, 0, 'Hb', '12.4', "
                           "'{}', '{\"attempt\": 1}', '{}', CAST(:g AS jsonb), :st, :sup, 'haemoglobin')"),
                      {"f": fid, "r": rep, "p": page, "g": json.dumps(gates), "st": status, "sup": sup})
        c.execute(text("INSERT INTO review_items (kind, fact_id, report_id, reason) VALUES ('fact', :f, :r, "
                       "'gates: read_b_agrees')"),
                  {"f": fact, "r": rep})
        c.execute(text("INSERT INTO review_items (kind, report_id, page_id, reason) VALUES ('page', :r, :p, 'y')"),
                  {"r": rep, "p": page})
        h = _old_audit(c, GENESIS, "fact.verified", f"fact:{fact}", reason=f"supersedes {old_fact}")
        h = _old_audit(c, h, "report.duplicate_suppressed", f"report:{rep}", reason=f"same as fact:{fact}")
        h = _old_audit(c, h, "report.amends", f"report:{rep}", reason="amends report:x; changed: hb; 3 unchanged values suppressed")
        h = _old_audit(c, h, "review.dismissed", "review_item:7")
        h = _old_audit(c, h, "fact.routed", f"fact:{fact}", reason="auto_accepted; failing: read_b_agrees")
        h = _old_audit(c, h, "pipeline.extract", f"document:{doc}", reason="8 facts, 8 grounded")
        _old_audit(c, h, "fact.rejected", f"fact:{old_fact}", reason="my note: fact: supersedes nothing")  # a caregiver's words
    eng.dispose()
    return doc, fact, old_fact


def test_migration_0008_keeps_step7_data(url_at_0007):
    doc, fact, old_fact = _seed_step7(url_at_0007)
    _alembic(url_at_0007, "head")
    eng = create_engine(url_at_0007)
    names = set(inspect(eng).get_table_names())
    assert {"report_values", "review_queue", "family_phones"} <= names
    assert not {"facts", "review_items", "allowed_senders"} & names
    with eng.connect() as c:
        v = c.execute(text("SELECT status::text, replaces, lab_test_key, model_read, table_read, gates "
                           "FROM report_values WHERE id = :f"), {"f": fact}).one()
        assert v.status == "auto_checked" and v.replaces == old_fact and v.lab_test_key == "haemoglobin"
        assert v.model_read == {"attempt": 1} and "table_read_agrees" in v.gates and "read_b_agrees" not in v.gates
        assert c.execute(text("SELECT status::text FROM report_values WHERE id = :f"), {"f": old_fact}).scalar() \
            == "replaced"
        assert sorted(c.execute(text("SELECT kind::text FROM review_queue")).scalars()) == ["unreadable_page", "value"]
        assert c.execute(text("SELECT value_id FROM review_queue WHERE kind = 'value'")).scalar() == fact
        assert c.execute(text("SELECT family_phone FROM documents WHERE id = :d"), {"d": doc}).scalar() == "919800000001"
        assert c.execute(text("SELECT family_phone FROM whatsapp_inbox")).scalar() == "919800000001"
        assert c.execute(text("SELECT family_phone FROM whatsapp_outbox")).scalar() == "919800000001"
        assert c.execute(text("SELECT phone FROM family_phones")).scalar() == "919800000001"
        events = c.execute(text("SELECT action, entity_ref, reason FROM audit_events ORDER BY id")).all()
        assert [e.action for e in events] == ["value.verified", "report.resent", "report.amends", "review.dismissed",
                                              "value.routed", "pipeline.extract", "value.rejected"]
        assert events[2].reason == "amends report:x; changed: hb; 3 unchanged values already shown"
        assert events[4].reason == "auto_checked; failing: table_read_agrees"
        assert events[5].reason == "8 values, 8 grounded"
        assert events[6].reason == "my note: fact: supersedes nothing"  # a caregiver's own words are never rewritten
        assert c.execute(text("SELECT count(*) FROM reports WHERE resent_of IS NOT NULL")).scalar() == 1
        assert c.execute(text("SELECT count(*) FROM documents WHERE repeat_of IS NOT NULL")).scalar() == 1
        assert c.execute(text("SELECT count(*) FROM report_values WHERE status = 'already_shown'")).scalar() == 1
        assert c.execute(text("SELECT reason FROM review_queue WHERE kind = 'value'")).scalar() == "gates: table_read_agrees"
        names = set(c.execute(text("SELECT conname FROM pg_constraint")).scalars()) | \
            set(c.execute(text("SELECT relname FROM pg_class WHERE relkind = 'S'")).scalars())
        assert {"report_values_pkey", "report_values_replaces_fkey", "review_queue_pkey", "review_queue_value_id_fkey",
                "review_queue_id_seq", "family_phones_pkey", "reports_resent_of_fkey", "documents_repeat_of_fkey"} <= names
        assert not any("duplicate_of" in n for n in names)
        assert not any(n.startswith(("facts_", "review_items_", "allowed_senders_")) for n in names)
        assert events[0].entity_ref == f"value:{fact}" and events[0].reason == f"replaces {old_fact}"
        assert events[1].reason == f"same as value:{fact}" and events[3].entity_ref == "review_queue:7"
        enum = set(c.execute(text("SELECT unnest(enum_range(NULL::value_status))::text")).scalars())
        assert {"auto_checked", "already_shown", "replaced"} <= enum and not {"auto_accepted", "superseded", "resent"} & enum
    assert verify_chain(eng).ok  # the chain was recomputed, not left broken
    eng.dispose()

    _alembic(url_at_0007, "0007", down=True)
    eng = create_engine(url_at_0007)
    assert {"facts", "review_items", "allowed_senders"} <= set(inspect(eng).get_table_names())
    with eng.connect() as c:
        assert c.execute(text("SELECT status::text FROM facts WHERE id = :f"), {"f": fact}).scalar() == "auto_accepted"
        assert c.execute(text("SELECT action FROM audit_events ORDER BY id LIMIT 1")).scalar() == "fact.verified"
        assert c.execute(text("SELECT reason FROM review_items WHERE kind = 'fact'")).scalar() == "gates: read_b_agrees"
        assert c.execute(text("SELECT count(*) FROM reports WHERE duplicate_of IS NOT NULL")).scalar() == 1
        assert c.execute(text("SELECT count(*) FROM facts WHERE status = 'suppressed_duplicate'")).scalar() == 1
        assert "review_items_id_seq" in set(c.execute(text("SELECT relname FROM pg_class WHERE relkind = 'S'")).scalars())
    assert verify_chain(eng).ok
    eng.dispose()
