"""Migration 0010 (step 10): refused documents, erased documents, and strangers' numbers dropped."""
import uuid

from sqlalchemy import create_engine, text

from tests.test_migration_0008 import _alembic
from tests.test_migration_0009 import url_at_0008  # noqa: F401 - the fixture


def test_0010_renames_refused_and_drops_strangers_numbers(url_at_0008):  # noqa: F811
    _alembic(url_at_0008, "0009")
    eng = create_engine(url_at_0008)
    with eng.begin() as c:
        c.execute(text("INSERT INTO documents (id, channel, sha256, source, source_ok, status) "
                       "VALUES (:d, 'upload', :s, 'none', false, 'rejected')"), {"d": uuid.uuid4(), "s": "c" * 64})
        c.execute(text("INSERT INTO whatsapp_inbox (message_id, family_phone, status) VALUES "
                       "('w1', '919999999999', 'ignored'), ('w2', '919800000001', 'queued')"))
    eng.dispose()
    _alembic(url_at_0008, "0010")
    eng = create_engine(url_at_0008)
    with eng.connect() as c:
        assert c.execute(text("SELECT status::text FROM documents")).scalar() == "refused"
        phones = dict(c.execute(text("SELECT message_id, family_phone FROM whatsapp_inbox")).all())
    eng.dispose()
    assert phones == {"w1": None, "w2": "919800000001"}
    _alembic(url_at_0008, "0009", down=True)
    eng = create_engine(url_at_0008)
    with eng.connect() as c:
        assert c.execute(text("SELECT status::text FROM documents")).scalar() == "rejected"
    eng.dispose()
