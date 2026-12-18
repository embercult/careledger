import threading
import uuid
from datetime import date

import pytest
from sqlalchemy import insert, select, text

from careledger import schema
from careledger.audit import verify_chain
from careledger.review import Conflict, verify
from careledger.users import verify_login
from tests.runner.helpers import make_document


def seed_report(db, settings, n=3, statuses=None, patient=1, collection=date(2026, 2, 15)):
    """A document with one page, one report and n values (and their review items), without running the pipeline.
    `patient=None` leaves "whose report is this?" open, as when no name was read."""
    doc = make_document(db)
    from careledger.blobs import store

    ref = store(settings.data_dir, b"\x89PNG\r\n\x1a\n page image bytes")
    report = uuid.uuid4()
    report_values = []
    with db.begin() as c:
        c.execute(text("UPDATE documents SET hmac_key = :k WHERE id = :id"), {"k": b"\x03" * 32, "id": doc})
        page = c.execute(insert(schema.pages).values(document_id=doc, page_no=1, image_ref=ref, width_px=1654,
                                                     height_px=2339).returning(schema.pages.c.id)).scalar_one()
        for i in range(n):
            c.execute(insert(schema.words).values(page_id=page, word_id=f"w{i}", text=f"{10 + i}.5", norm_text=f"{10 + i}.5",
                                                  x0=900, y0=300 + 40 * i, x1=960, y1=330 + 40 * i))
        c.execute(insert(schema.reports).values(id=report, document_id=doc, patient_id=patient, collection_date=collection))
        if patient is None:
            c.execute(insert(schema.review_queue).values(kind="patient", report_id=report, reason="choose_patient"))
        for i in range(n):
            fid = uuid.uuid4()
            status = (statuses or ["needs_review"] * n)[i]
            c.execute(insert(schema.report_values).values(
                id=fid, report_id=report, page_id=page, row_index=i, label_raw=f"Test{i}", value_raw=f"{10 + i}.5",
                unit_raw="mg/dL", label_text=f"Test{i}", unit_text="mg/dL",
                provenance={"page_no": 1, "bbox": [200, 300 + 40 * i, 1300, 330 + 40 * i], "word_ids": {"value": [f"w{i}"]}},
                model_read={"attempt": 1}, gates={"grounded": {"result": "pass", "reasons": []}}, status=status))
            if status == "needs_review":
                c.execute(insert(schema.review_queue).values(kind="value", value_id=fid, report_id=report,
                                                             reason="step2_review_all"))
            report_values.append(fid)
    return doc, report, page, report_values


def _report_value(db, fid):
    with db.connect() as c:
        return c.execute(select(schema.report_values).where(schema.report_values.c.id == fid)).one()


def test_review_queue_order(logged_in, db, settings):
    _, report, _, report_values = seed_report(db, settings)
    item = logged_in.get("/api/review/next").json()
    assert item["kind"] == "value" and item["report_value"]["id"] == str(report_values[0])
    assert item["report_value"]["bbox"] and item["report_value"]["page_image_url"].startswith("/api/pages/")


def test_verify_unchanged(logged_in, db, settings):
    _, _, _, report_values = seed_report(db, settings)
    r = logged_in.post(f"/api/values/{report_values[0]}/verify", json={"version": 1})
    assert r.status_code == 200
    f = _report_value(db, report_values[0])
    assert f.status == "verified" and f.reviewed_by == 1 and f.version == 2
    assert logged_in.get("/api/review/next").json()["report_value"]["id"] == str(report_values[1])


def test_correction_supersedes_and_keeps_provenance(logged_in, db, settings):
    _, _, _, report_values = seed_report(db, settings)
    r = logged_in.post(f"/api/values/{report_values[0]}/verify", json={"version": 1, "value": "10.8"})
    assert r.status_code == 200
    new_id = r.json()["value_id"]
    old, new = _report_value(db, report_values[0]), _report_value(db, uuid.UUID(new_id))
    assert old.status == "replaced" and new.status == "verified" and new.replaces == old.id
    assert new.value_raw == "10.8" and new.provenance == old.provenance and new.gates["corrected_by_human"] is True


def test_concurrent_verify_one_wins(db, settings):
    from careledger.users import seed_users

    seed_users(db, "pw")
    _, _, _, report_values = seed_report(db, settings, n=1)
    barrier, results = threading.Barrier(2), []

    def go():
        barrier.wait()
        try:
            verify(db, report_values[0], 1, version=1)
            results.append("ok")
        except Conflict:
            results.append("conflict")

    threads = [threading.Thread(target=go) for _ in range(2)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(results) == ["conflict", "ok"]
    with db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM audit_events WHERE action = 'value.verified'")).scalar() == 1


def test_stale_version_is_409(logged_in, db, settings):
    _, _, _, report_values = seed_report(db, settings)
    assert logged_in.post(f"/api/values/{report_values[0]}/verify", json={"version": 1}).status_code == 200
    assert logged_in.post(f"/api/values/{report_values[0]}/verify", json={"version": 1}).status_code == 409


def test_reject_requires_reason(logged_in, db, settings):
    _, _, _, report_values = seed_report(db, settings)
    assert logged_in.post(f"/api/values/{report_values[0]}/reject", json={"version": 1, "reason": " "}).status_code == 422
    assert logged_in.post(f"/api/values/{report_values[0]}/reject", json={"version": 1, "reason": "free text"}).status_code == 422
    assert logged_in.post(f"/api/values/{report_values[0]}/reject", json={"version": 1, "reason": "not_a_test_result"}).status_code == 200
    assert _report_value(db, report_values[0]).status == "rejected"


def test_assign_patient_resolves_item(logged_in, db, settings):
    _, report, _, _ = seed_report(db, settings, n=0, patient=None)
    patients = logged_in.get("/api/patients").json()
    sushila = next(p for p in patients if p["display_name"] == "Sushila Devi")
    assert logged_in.get("/api/review/next").json()["kind"] == "patient"
    r = logged_in.post(f"/api/reports/{report}/patient", json={"patient_id": sushila["id"]})
    assert r.status_code == 200 and logged_in.get("/api/review/next").json() is None


def test_timeline_labels_unverified(logged_in, db, settings):
    with db.connect() as c:
        pid = c.execute(text("SELECT id FROM patients WHERE display_name = 'Ramesh Kumar'")).scalar()
    seed_report(db, settings, n=3, statuses=["verified", "auto_checked", "needs_review"], patient=pid)
    points = logged_in.get(f"/api/patients/{pid}/timeline").json()
    assert sorted((p["label"], p["human_verified"]) for p in points) == [("Test0", True), ("Test1", False)]
    assert all(p["collection_date"] == "2026-02-15" for p in points)


def test_brief_is_verified_only(logged_in, db, settings):
    with db.connect() as c:
        pid = c.execute(text("SELECT id FROM patients WHERE display_name = 'Ramesh Kumar'")).scalar()
    _, _, _, report_values = seed_report(db, settings, n=3, statuses=["needs_review", "auto_checked", "needs_review"], patient=pid)
    logged_in.post(f"/api/values/{report_values[0]}/verify", json={"version": 1})
    brief = logged_in.get(f"/api/patients/{pid}/brief").json()
    labels = [entry["label"] for entry in brief["lab_tests"]]
    assert labels == ["Test0"]
    (entry,) = brief["lab_tests"]
    assert entry["values"][0]["reviewed_by"] == "Viplav" and entry["values"][0]["page_no"] == 1


def test_page_image_requires_login(client, logged_in, db, settings):
    _, _, page, _ = seed_report(db, settings, n=1)
    assert logged_in.get(f"/api/pages/{page}/image").status_code == 200
    logged_in.post("/api/logout")
    assert logged_in.get(f"/api/pages/{page}/image").status_code == 401


def test_audit_chain_verifies_after_review_actions(logged_in, db, settings):
    _, report, _, report_values = seed_report(db, settings)
    logged_in.post(f"/api/values/{report_values[0]}/verify", json={"version": 1})
    logged_in.post(f"/api/values/{report_values[1]}/verify", json={"version": 1, "value": "99"})
    logged_in.post(f"/api/values/{report_values[2]}/reject", json={"version": 1, "reason": "duplicate_row"})
    logged_in.post(f"/api/reports/{report}/patient", json={"patient_id": 1})
    report_ = verify_chain(db, settings.data_dir / "audit_anchor")
    assert report_.ok and report_.anchor_ok and report_.rows == 4
    with db.connect() as c:
        actions = [r[0] for r in c.execute(text("SELECT action FROM audit_events ORDER BY id"))]
        actors = {r[0] for r in c.execute(text("SELECT actor FROM audit_events"))}
    assert actions == ["value.verified", "value.corrected", "value.rejected", "report.patient_assigned"]
    assert actors == {"user:Viplav"}


def test_http_concurrent_verify_one_409(settings, db):
    from fastapi.testclient import TestClient

    from careledger.api.app import create_app

    _, _, _, report_values = seed_report(db, settings, n=1)
    clients = [TestClient(create_app(settings, manifest={})) for _ in range(2)]
    for c in clients:
        c.__enter__()
        assert c.post("/api/login", json={"name": "Viplav", "password": "pw-test"}).status_code == 200
    barrier, codes = threading.Barrier(2), []

    def go(c):
        barrier.wait()
        codes.append(c.post(f"/api/values/{report_values[0]}/verify", json={"version": 1}).status_code)

    threads = [threading.Thread(target=go, args=(c,)) for c in clients]
    [t.start() for t in threads]
    [t.join() for t in threads]
    for c in clients:
        c.__exit__(None, None, None)
    assert sorted(codes) == [200, 409]


def test_empty_correction_is_refused(logged_in, db, settings):
    _, _, _, report_values = seed_report(db, settings, n=1)
    r = logged_in.post(f"/api/values/{report_values[0]}/verify", json={"version": 1, "value": "   "})
    assert r.status_code == 422 and _report_value(db, report_values[0]).status == "needs_review"


def test_empty_unit_on_a_unitless_value_is_not_a_correction(logged_in, db, settings):
    _, _, _, report_values = seed_report(db, settings, n=1)
    with db.begin() as c:
        c.execute(text("UPDATE report_values SET unit_raw = NULL, unit_text = NULL WHERE id = :id"), {"id": report_values[0]})
    r = logged_in.post(f"/api/values/{report_values[0]}/verify", json={"version": 1, "unit": ""})
    assert r.status_code == 200 and r.json()["corrected"] is False and _report_value(db, report_values[0]).status == "verified"


def test_patient_item_carries_the_first_page(logged_in, db, settings):
    _, report, page, _ = seed_report(db, settings, n=0, patient=None)
    item = logged_in.get("/api/review/next").json()
    assert item["kind"] == "patient" and item["page"]["page_id"] == page and item["page"]["page_width_px"] == 1654


def test_value_view_counts_printed_times(db, settings):
    from careledger.review import value_view

    _, report, page, report_values = seed_report(db, settings, n=2)
    with db.begin() as c:  # the same test printed again on the page (e.g. in S.I. units)
        c.execute(text("UPDATE report_values SET label_text = 'Test0', label_raw = 'Test0' WHERE id = :v"),
                  {"v": report_values[1]})
    with db.connect() as c:
        assert value_view(c, report_values[0])["printed_times"] == 2
