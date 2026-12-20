"""What a caregiver can do to a value (step 10): questions first, plausible corrections, reopen, keep both,
and "not one of ours"."""
import pytest
from sqlalchemy import select, text

from careledger import review, schema
from careledger.devseed import seed
from careledger.users import seed_users


def _setup(db, settings, n=1, **kw):
    seed_users(db, "pw")
    return seed(db, settings, n=n, seed=5, **kw)


def _values(db, document_id):
    with db.connect() as c:
        return c.execute(select(schema.report_values).join(schema.reports, schema.reports.c.id == schema.report_values.c.report_id)
                         .where(schema.reports.c.document_id == document_id)
                         .order_by(schema.report_values.c.row_index)).all()


def _report(db, document_id):
    with db.connect() as c:
        return c.execute(text("SELECT id FROM reports WHERE document_id = :d"), {"d": document_id}).scalar()


def test_cannot_verify_before_whose_report_is_answered(db, settings):
    (d,) = _setup(db, settings, unknown_parent=True)
    first = _values(db, d["document_id"])[0]
    with pytest.raises(review.Conflict, match="whose report"):
        review.verify(db, first.id, 1, version=first.version)
    with pytest.raises(review.Conflict, match="whose report"):
        review.reject(db, first.id, 1, version=first.version, reason="other")
    assert _values(db, d["document_id"])[0].status == first.status
    review.assign_patient(db, _report(db, d["document_id"]), 1, 1)
    first = _values(db, d["document_id"])[0]
    assert review.verify(db, first.id, 1, version=first.version)["status"] == "verified"


def test_cannot_verify_while_same_report_is_open(db, settings):
    (d,) = _setup(db, settings)
    rid = _report(db, d["document_id"])
    with db.begin() as c:
        c.execute(text("INSERT INTO review_queue (kind, report_id, reason) VALUES ('grouping', :r, 'same_report: test')"),
                  {"r": rid})
    first = _values(db, d["document_id"])[0]
    with pytest.raises(review.Conflict, match="same report"):
        review.verify(db, first.id, 1, version=first.version)


def test_implausible_correction_needs_confirmation(db, settings):
    (d,) = _setup(db, settings)
    hb = next((v for v in _values(db, d["document_id"]) if v.lab_test_key == "haemoglobin"), None)
    if hb is None:
        pytest.skip("this seed has no haemoglobin row")
    with pytest.raises(review.Implausible):
        review.verify(db, hb.id, 1, version=hb.version, value="135")
    assert _values(db, d["document_id"])[hb.row_index].status == hb.status
    out = review.verify(db, hb.id, 1, version=hb.version, value="135", confirm=True)
    assert out["corrected"]


def test_reopen_verified_returns_to_review_and_leaves_brief(db, settings):
    (d,) = _setup(db, settings)
    first = _values(db, d["document_id"])[0]
    review.verify(db, first.id, 1, version=first.version)
    patient = 1 if d.get("patient_id") is None else d["patient_id"]
    with db.connect() as c:
        patient = c.execute(text("SELECT patient_id FROM reports WHERE id = :r"), {"r": first.report_id}).scalar()
    assert any(t["values"] for t in review.doctor_brief(db, patient)["lab_tests"])
    now = _values(db, d["document_id"])[0]
    review.reopen(db, now.id, 1, version=now.version)
    after = _values(db, d["document_id"])[0]
    assert after.status == "needs_review"
    with db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM review_queue WHERE value_id = :v AND resolved_at IS NULL "
                              "AND reason = 'reopened'"), {"v": now.id}).scalar() == 1
        assert c.execute(text("SELECT count(*) FROM audit_events WHERE action = 'value.reopened'")).scalar() == 1
    brief_values = [v for t in review.doctor_brief(db, patient)["lab_tests"] for v in t["values"]]
    assert all(v.get("value_id") != str(now.id) for v in brief_values)
    with pytest.raises(review.Conflict):
        review.reopen(db, now.id, 1, version=after.version)  # only a verified value can be reopened


def test_not_ours_rejects_values_and_closes_questions(db, settings):
    (d,) = _setup(db, settings, unknown_parent=True)
    rid = _report(db, d["document_id"])
    review.reject_report(db, rid, 1)
    assert {v.status for v in _values(db, d["document_id"])} == {"rejected"}
    with db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM review_queue WHERE report_id = :r AND resolved_at IS NULL"),
                         {"r": rid}).scalar() == 0
        assert c.execute(text("SELECT reason FROM audit_events WHERE action = 'report.not_ours'")).scalar() == "not_ours"
    for patient in (1, 2):
        assert not [p for p in review.timeline(db, patient)]


def test_brief_marks_newer_unchecked_values(db, settings):
    old, new = _setup(db, settings, n=2)
    with db.begin() as c:  # both reports are the same patient's, the second collected later
        c.execute(text("UPDATE reports SET patient_id = 1"))
        c.execute(text("UPDATE reports SET collection_date = '2026-01-10' WHERE document_id = :d"),
                  {"d": old["document_id"]})
        c.execute(text("UPDATE reports SET collection_date = '2026-03-10' WHERE document_id = :d"),
                  {"d": new["document_id"]})
    v_old = _values(db, old["document_id"])[0]
    review.verify(db, v_old.id, 1, version=v_old.version, collection_date="2026-01-10")
    key = v_old.lab_test_key
    with db.begin() as c:  # the newer report has the same test, not yet checked by a person
        c.execute(text("UPDATE report_values SET lab_test_key = :k, status = 'auto_checked' WHERE id = :v"),
                  {"k": key, "v": _values(db, new["document_id"])[0].id})
    brief = review.doctor_brief(db, 1)
    entry = next(t for t in brief["lab_tests"] if t["lab_test_key"] == key)
    assert entry["unchecked_newer"] is True and entry["values"][0]["value_id"] == str(v_old.id)
    assert "range" in entry["values"][0] and "flag" in entry["values"][0]
    others = [t for t in brief["lab_tests"] if t["lab_test_key"] != key]
    assert all(t["unchecked_newer"] is False for t in others)


def test_a_reopened_value_is_never_auto_checked_again_by_routing(db, settings):
    from careledger.route import route_report

    (d,) = _setup(db, settings)
    first = _values(db, d["document_id"])[0]
    review.verify(db, first.id, 1, version=first.version)
    with db.begin() as c:  # every gate would pass: a trusted layout and all checks green
        c.execute(text("UPDATE layouts SET trusted = true, clean_verified_reports = 3"))
    now = _values(db, d["document_id"])[0]
    review.reopen(db, now.id, 1, version=now.version)
    # Must stay needs_review across multiple re-routes (even after the first route updates review_queue.reason).
    for _ in range(3):
        with db.begin() as c:
            route_report(c, first.report_id)
        assert _values(db, d["document_id"])[0].status == "needs_review"


def test_not_ours_refuses_a_report_whose_patient_is_known(db, settings):
    (d,) = _setup(db, settings)  # the patient was chosen from the header
    with pytest.raises(review.Conflict, match="patient"):
        review.reject_report(db, _report(db, d["document_id"]), 1)


def test_not_ours_shows_again_what_its_copies_hid(db, settings, tmp_path):
    from careledger.pipeline.group import _link_copies  # noqa: F401 - copies are linked by the pipeline

    a, b = _setup(db, settings, n=2)
    ra, rb = _report(db, a["document_id"]), _report(db, b["document_id"])
    with db.begin() as c:  # b is a copy of a, its values hidden; a's patient was never known
        c.execute(text("UPDATE reports SET resent_of = :a WHERE id = :b"), {"a": ra, "b": rb})
        c.execute(text("UPDATE report_values SET status = 'already_shown' WHERE report_id = :b"), {"b": rb})
        c.execute(text("UPDATE reports SET patient_id = NULL WHERE id = :a"), {"a": ra})
    review.reject_report(db, ra, 1)
    assert "already_shown" not in {v.status for v in _values(db, b["document_id"])}


def test_cannot_verify_value_without_highlighted_spot(db, settings):
    """Core promise: a value with no highlighted spot on the page cannot be verified or appear in the doctor brief."""
    (d,) = _setup(db, settings)
    first, second = _values(db, d["document_id"])[:2]
    with db.begin() as c:
        c.execute(text("UPDATE report_values SET provenance = :p WHERE id = :id"),
                  {"p": '{"page_no": 1, "bbox": null, "word_ids": {"value": ["w99999"]}}', "id": first.id})
        c.execute(text("UPDATE report_values SET provenance = :p WHERE id = :id"),
                  {"p": '{"page_no": 1, "bbox": [10, 10, 50, 30], "word_ids": {"value": ["w99999"]}}', "id": second.id})
    with pytest.raises(ValueError, match="no highlighted spot"):
        review.verify(db, first.id, 1, version=first.version)
    with pytest.raises(ValueError, match="no highlighted spot"):
        review.verify(db, second.id, 1, version=second.version)
    with db.connect() as c:
        assert review.value_view(c, first.id)["has_highlight"] is False
        assert review.value_view(c, second.id)["has_highlight"] is False
    # Even if forced verified in the database, the doctor brief refuses it.
    with db.begin() as c:
        c.execute(text("UPDATE report_values SET status = 'verified', reviewed_by = 1 WHERE id = :id"), {"id": first.id})
        patient = c.execute(text("SELECT patient_id FROM reports WHERE id = :r"), {"r": first.report_id}).scalar()
    brief_ids = {v["value_id"] for t in review.doctor_brief(db, patient)["lab_tests"] for v in t["values"]}
    assert str(first.id) not in brief_ids


def test_undated_report_requires_collection_date_once_and_brief_refuses_undated(db, settings):
    """Decision 077: an undated report asks the caregiver for its collection date once; the brief refuses undated values."""
    from datetime import date

    (d,) = _setup(db, settings)
    first, second = _values(db, d["document_id"])[:2]
    with db.begin() as c:
        c.execute(text("UPDATE reports SET collection_date = NULL WHERE id = :r"), {"r": first.report_id})
    with db.connect() as c:
        assert review.value_view(c, first.id)["needs_collection_date"] is True
    with pytest.raises(ValueError, match="collection date"):
        review.verify(db, first.id, 1, version=first.version)
    with pytest.raises(ValueError, match="not plausible"):
        review.verify(db, first.id, 1, version=first.version, collection_date=date(2099, 1, 1))
    # Defense in depth: even if forced verified while undated, the doctor brief excludes it.
    with db.begin() as c:
        c.execute(text("UPDATE report_values SET status = 'verified', reviewed_by = 1 WHERE id = :id"), {"id": second.id})
        patient = c.execute(text("SELECT patient_id FROM reports WHERE id = :r"), {"r": first.report_id}).scalar()
    brief_ids = {v["value_id"] for t in review.doctor_brief(db, patient)["lab_tests"] for v in t["values"]}
    assert str(second.id) not in brief_ids
    with db.begin() as c:
        c.execute(text("UPDATE report_values SET status = 'needs_review', reviewed_by = NULL WHERE id = :id"), {"id": second.id})
    # Providing the date once on the first value records it on the report so the second value needs no prompt.
    out = review.verify(db, first.id, 1, version=first.version, collection_date="2025-11-14")
    assert out["status"] == "verified"
    with db.connect() as c:
        assert review.value_view(c, second.id)["needs_collection_date"] is False
        assert c.execute(text("SELECT count(*) FROM audit_events WHERE action = 'report.collection_date_set'")).scalar() == 1
    out2 = review.verify(db, second.id, 1, version=second.version)
    assert out2["status"] == "verified"
    brief_ids = {v["value_id"] for t in review.doctor_brief(db, patient)["lab_tests"] for v in t["values"]}
    assert {str(first.id), str(second.id)} <= brief_ids


def test_ungrounded_header_date_requires_confirmation_once(db, settings):
    """Decision 077: a collection date read by the model without grounded page words must be confirmed once per report."""
    (d,) = _setup(db, settings)
    first, second = _values(db, d["document_id"])[:2]
    with db.begin() as c:
        c.execute(text("UPDATE pages SET header = jsonb_set(header, '{collection_date_grounded}', 'false') "
                       "WHERE document_id = :d"), {"d": d["document_id"]})
    with db.connect() as c:
        view = review.value_view(c, first.id)
    assert view["needs_collection_date"] is True and view["collection_date"] is not None
    with pytest.raises(ValueError, match="collection date"):
        review.verify(db, first.id, 1, version=first.version)
    assert review.verify(db, first.id, 1, version=first.version, collection_date=view["collection_date"])["status"] == "verified"
    assert review.verify(db, second.id, 1, version=second.version)["status"] == "verified"
