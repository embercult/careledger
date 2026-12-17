import uuid

import pytest
from sqlalchemy import inspect, insert
from sqlalchemy.exc import IntegrityError

from careledger import schema


def _doc(conn, sha="a" * 64):
    doc_id = uuid.uuid4()
    conn.execute(insert(schema.documents).values(id=doc_id, channel="upload", sha256=sha, source="synthetic",
                                                 source_ok=True, status="received"))
    return doc_id


def test_migration_creates_tables(db):
    assert {"users", "documents", "steps", "step_attempts"} <= set(inspect(db).get_table_names())


def test_step_unique_per_document(db):
    with pytest.raises(IntegrityError), db.begin() as c:
        d = _doc(c)
        c.execute(insert(schema.steps).values(document_id=d, step="pages"))
        c.execute(insert(schema.steps).values(document_id=d, step="pages"))


def test_sha256_not_unique(db):
    with db.begin() as c:
        _doc(c, "b" * 64)
        _doc(c, "b" * 64)


def test_migrations_match_schema_module(db):
    """Migrations are frozen SQL; this catches schema.py drifting from what the migrations create:
    column names, type classes, nullability and index names."""
    from sqlalchemy import MetaData

    live = MetaData()
    live.reflect(db)
    for table in schema.metadata.sorted_tables:
        assert table.name in live.tables, table.name
        real = live.tables[table.name]
        assert {c.name for c in table.columns} == {c.name for c in real.columns}, table.name
        for col in table.columns:
            other = real.columns[col.name]
            assert col.nullable == other.nullable, (table.name, col.name, "nullable")
            assert type(col.type)._type_affinity == type(other.type)._type_affinity or \
                col.type.compile(dialect=db.dialect) == other.type.compile(dialect=db.dialect), (table.name, col.name)
        assert {i.name for i in table.indexes} <= {i.name for i in real.indexes}, table.name
    with db.connect() as c:
        live_index_names = {r[0] for r in c.exec_driver_sql("SELECT indexname FROM pg_indexes WHERE schemaname='public'")}
    declared = {i.name for t in schema.metadata.sorted_tables for i in t.indexes}
    assert declared <= live_index_names
    assert {"uq_documents_channel_message", "ix_steps_ready"} <= declared
