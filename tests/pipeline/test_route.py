from sqlalchemy import select, text

from careledger import schema
from careledger.devseed import seed
from careledger.route import GATES, decide, route_report


def _seed(db, settings, **kw):
    (r,) = seed(db, settings, n=1, **kw)
    with db.connect() as c:
        report = c.execute(text("SELECT id, layout_fingerprint FROM reports")).one()
    return report.id, report.layout_fingerprint


def _facts(db):
    with db.connect() as c:
        return c.execute(select(schema.facts).order_by(schema.facts.c.row_index)).all()


def _trust(db, fingerprint):
    with db.begin() as c:
        c.execute(text("UPDATE layouts SET trusted = true, clean_verified_reports = 3 WHERE fingerprint = :f"), {"f": fingerprint})


def _assign(db, report_id):
    with db.begin() as c:
        c.execute(text("UPDATE reports SET patient_id = 1 WHERE id = :r"), {"r": report_id})


def _reroute(db, report_id):
    with db.begin() as c:
        return route_report(c, report_id)


def test_all_gates_recorded(db, settings):
    _seed(db, settings)
    for f in _facts(db):
        assert set(GATES) <= set(f.gates), set(GATES) - set(f.gates)
        assert f.read_b is not None and f.status == "needs_review"


def test_untrusted_layout_and_no_patient_mean_review(db, settings):
    _seed(db, settings)
    f = _facts(db)[0]
    assert f.gates["layout_trusted"]["result"] == "fail" and f.gates["patient_resolved"]["result"] == "fail"


def test_auto_accept_only_when_every_gate_passes(db, settings):
    report, fp = _seed(db, settings, seed=11)
    _trust(db, fp)
    _assign(db, report)
    _reroute(db, report)
    facts = _facts(db)
    normal = [f for f in facts if not f.flag_raw]
    assert normal, "fixture needs at least one normal value"
    for f in facts:
        failing = [g for g in GATES if f.gates[g]["result"] != "pass"]
        if f.flag_raw:
            assert f.status == "needs_review" and f.gates["always_review"]["abnormal"] is True
        else:
            assert failing == [] and f.status == "auto_accepted", (f.label_text, failing)
    # flip one gate: unassign the patient → nothing is auto-accepted any more
    with db.begin() as c:
        c.execute(text("UPDATE reports SET patient_id = NULL"))
    _reroute(db, report)
    assert {f.status for f in _facts(db)} == {"needs_review"}


def test_abnormal_value_always_reviewed(db, settings):
    report, fp = _seed(db, settings, seed=11)
    _trust(db, fp)
    _assign(db, report)
    _reroute(db, report)
    flagged = [f for f in _facts(db) if f.flag_raw]
    assert flagged and all(f.status == "needs_review" for f in flagged)
    with db.connect() as c:
        reasons = [r[0] for r in c.execute(text("SELECT reason FROM review_items WHERE resolved_at IS NULL AND kind = 'fact'"))]
    assert all("abnormal" in r for r in reasons)


def test_image_page_never_auto_accepts(db, settings):
    report, fp = _seed(db, settings, seed=11)
    _trust(db, fp)
    _assign(db, report)
    with db.begin() as c:
        c.execute(text("UPDATE pages SET word_source = 'ocr'"))
    _reroute(db, report)
    facts = _facts(db)
    assert {f.status for f in facts} == {"needs_review"}
    assert all(f.gates["text_layer_page"]["result"] == "fail" for f in facts)


def test_verified_facts_untouched(db, settings):
    report, fp = _seed(db, settings, seed=11)
    first = _facts(db)[0]
    with db.begin() as c:
        c.execute(text("UPDATE facts SET status = 'verified' WHERE id = :id"), {"id": first.id})
    _trust(db, fp)
    _assign(db, report)
    _reroute(db, report)
    after = next(f for f in _facts(db) if f.id == first.id)
    assert after.status == "verified" and after.version == first.version


def test_route_is_idempotent(db, settings):
    report, fp = _seed(db, settings, seed=11)
    _trust(db, fp)
    _assign(db, report)
    _reroute(db, report)
    before = [(f.id, f.status, f.version) for f in _facts(db)]
    _reroute(db, report)
    assert [(f.id, f.status, f.version) for f in _facts(db)] == before


def test_decide():
    gates = {g: {"result": "pass"} for g in GATES}
    assert decide(gates, {"abnormal": False}) == "auto_accepted"
    assert decide(gates, {"abnormal": True}) == "needs_review"
    assert decide({**gates, "read_b_agrees": {"result": "n/a"}}, {}) == "needs_review"
