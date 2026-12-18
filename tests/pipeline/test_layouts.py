from sqlalchemy import select, text

from careledger import review, schema
from careledger.devseed import seed
from careledger.users import seed_users


def _setup(db, settings, n, start=1, **kw):
    seed_users(db, "pw")
    return seed(db, settings, n=n, seed=start, **kw)


def _report_values(db, document_id=None):
    q = select(schema.report_values, schema.reports.c.document_id).join(schema.reports, schema.report_values.c.report_id == schema.reports.c.id)
    if document_id:
        q = q.where(schema.reports.c.document_id == document_id)
    with db.connect() as c:
        return c.execute(q.order_by(schema.report_values.c.row_index)).all()


def _layout(db):
    with db.connect() as c:
        return c.execute(select(schema.layouts)).one()


def _report_of(db, document_id):
    with db.connect() as c:
        return c.execute(text("SELECT id FROM reports WHERE document_id = :d"), {"d": document_id}).scalar()


def _verify_all(db, document_id, correct_first=False):
    for i, f in enumerate(_report_values(db, document_id)):
        if f.status in ("needs_review", "auto_checked"):
            review.verify(db, f.id, 1, version=f.version, value=(f.value_raw + "1") if (correct_first and i == 0) else None)


def test_trust_after_three_clean_reports(db, settings):
    docs = _setup(db, settings, 3)
    for k, d in enumerate(docs, start=1):
        _verify_all(db, d["document_id"])
        layout = _layout(db)
        assert layout.clean_verified_reports == k
        assert layout.trusted is (k == 3)


def test_one_correction_blocks_the_count(db, settings):
    docs = _setup(db, settings, 2)
    _verify_all(db, docs[0]["document_id"])
    _verify_all(db, docs[1]["document_id"], correct_first=True)
    layout = _layout(db)
    assert layout.clean_verified_reports == 0 and not layout.trusted and layout.revoked_at is not None


def test_correction_revokes_trust_and_requeues(db, settings):
    docs = _setup(db, settings, 4, start=11, unknown_parent=True)  # nobody named on the header: a person chooses
    for d in docs[:3]:
        _verify_all(db, d["document_id"])
    assert _layout(db).trusted
    review.assign_patient(db, _report_of(db, docs[3]["document_id"]), 1, 1)
    auto = [f for f in _report_values(db, docs[3]["document_id"]) if f.status == "auto_checked"]
    assert auto, "a trusted layout with the patient chosen should auto-check the normal values"
    victim = next(f for f in _report_values(db, docs[3]["document_id"]) if f.status == "needs_review")
    review.verify(db, victim.id, 1, version=victim.version, value=victim.value_raw + "9")  # a human correction
    assert not _layout(db).trusted
    after = {f.id: f.status for f in _report_values(db, docs[3]["document_id"])}
    assert all(after[f.id] == "needs_review" for f in auto)
    with db.connect() as c:
        reasons = [r[0] for r in c.execute(text("SELECT reason FROM review_queue WHERE resolved_at IS NULL AND kind='value'"))]
        actions = [r[0] for r in c.execute(text("SELECT action FROM audit_events WHERE action LIKE 'layout.%' ORDER BY id"))]
    assert any("layout_trusted" in r for r in reasons)  # re-routed: the review item names the failing gate
    revoked = [f for f in _report_values(db, docs[3]["document_id"]) if f.id in {a.id for a in auto}]
    assert all("revoked" in f.gates["layout_trusted"]["detail"] for f in revoked)
    assert actions == ["layout.trusted", "layout.revoked"]


def test_assign_patient_reroutes(db, settings):
    docs = _setup(db, settings, 4, start=11, unknown_parent=True)  # nobody named on the header: a person chooses
    for d in docs[:3]:
        _verify_all(db, d["document_id"])
    fourth = docs[3]["document_id"]
    assert {f.status for f in _report_values(db, fourth)} == {"needs_review"}
    review.assign_patient(db, _report_of(db, fourth), 1, 1)
    assert "auto_checked" in {f.status for f in _report_values(db, fourth)}


def test_rejection_is_not_clean(db, settings):
    docs = _setup(db, settings, 1)
    first, *rest = _report_values(db, docs[0]["document_id"])
    review.reject(db, first.id, 1, version=first.version, reason="Duplicate row")
    for f in rest:
        review.verify(db, f.id, 1, version=f.version)
    assert _layout(db).clean_verified_reports == 0
