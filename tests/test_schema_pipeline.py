import pytest
from sqlalchemy import inspect, insert, select
from sqlalchemy.exc import IntegrityError

from careledger import schema
from tests.runner.helpers import make_document

PIPELINE_TABLES = {"pages", "words", "patients", "reports", "report_pages", "report_values", "review_queue",
                   "audit_events", "llm_cache", "llm_calls"}


def test_tables_exist(db):
    assert PIPELINE_TABLES <= set(inspect(db).get_table_names())


def test_patients_seeded(db):
    # the db fixture truncates tables; the seed lives in the migration, so re-seed via the helper
    from careledger.patients import seed_patients

    seed_patients(db)
    seed_patients(db)
    with db.connect() as c:
        names = sorted(r.display_name for r in c.execute(select(schema.patients)))
    assert names == ["Ramesh Kumar", "Sushila Devi"]


def test_page_unique_per_document(db):
    doc = make_document(db)
    with pytest.raises(IntegrityError), db.begin() as c:
        c.execute(insert(schema.pages).values(document_id=doc, page_no=1, image_ref="x", width_px=1, height_px=1))
        c.execute(insert(schema.pages).values(document_id=doc, page_no=1, image_ref="y", width_px=1, height_px=1))
