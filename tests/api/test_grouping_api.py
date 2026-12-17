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
