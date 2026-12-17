from sqlalchemy import insert, text

from careledger import schema
from tests.api.test_review import seed_report


def _ask(db, new, old):
    with db.begin() as c:
        return c.execute(insert(schema.review_items).values(kind="grouping", report_id=new, other_report_id=old,
                                                            reason="same_report: test").returning(schema.review_items.c.id)).scalar_one()


def test_grouping_question_comes_first_with_both_pages(logged_in, db, settings):
    _, old, _, _ = seed_report(db, settings, patient=1)
    _, new, _, _ = seed_report(db, settings, patient=1)
    item = _ask(db, new, old)
    body = logged_in.get("/api/review/next").json()
    assert body["item_id"] == item and body["kind"] == "grouping"
    assert body["page"]["page_image_url"].startswith("/api/pages/") and body["other_page"]["page_id"] != body["page"]["page_id"]


def test_answer_grouping_then_409_on_a_second_answer(logged_in, db, settings):
    _, old, _, _ = seed_report(db, settings, patient=1)
    _, new, _, _ = seed_report(db, settings, patient=1)
    item = _ask(db, new, old)
    assert logged_in.post(f"/api/review/{item}/grouping", json={"same": False}).json() == {"item_id": item, "merged": False}
    assert logged_in.post(f"/api/review/{item}/grouping", json={"same": True}).status_code == 409
    with db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM reports")).scalar() == 2


def test_documents_list_says_duplicate_or_amendment(logged_in, db, settings):
    _, old, _, _ = seed_report(db, settings, patient=1)
    dup_doc, dup, _, _ = seed_report(db, settings, patient=1)
    amend_doc, amend, _, _ = seed_report(db, settings, patient=1)
    with db.begin() as c:
        c.execute(text("UPDATE reports SET duplicate_of = :o WHERE id = :d"), {"o": old, "d": dup})
        c.execute(text("UPDATE reports SET amends = :o WHERE id = :d"), {"o": old, "d": amend})
    notes = {r["id"]: r["reports_note"] for r in logged_in.get("/api/documents").json()}
    assert notes[str(dup_doc)] == "same report as an earlier upload; its values are not repeated"
    assert notes[str(amend_doc)] == "amends an earlier report; changed values need a check"
