import pytest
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
    _seed(db, settings, unknown_parent=True)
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


def _trusted_assigned(db, settings, seed_no=11):
    report, fp = _seed(db, settings, seed=seed_no)
    _trust(db, fp)
    _assign(db, report)
    _reroute(db, report)
    return report


def _auto(db):
    return [f for f in _facts(db) if f.status == "auto_accepted"]


def _set(db, fact_id, **cols):
    sets = ", ".join(f"{k} = :{k}" for k in cols)
    with db.begin() as c:
        c.execute(text(f"UPDATE facts SET {sets} WHERE id = :id"), {"id": fact_id, **cols})


def test_dropped_flag_and_wrong_range_cannot_auto_accept(db, settings):
    """Read A drops the lab's 'L' and misreads the range: read B still sees both, so the value is reviewed."""
    report = _trusted_assigned(db, settings)
    flagged = next(f for f in _facts(db) if f.flag_raw)
    _set(db, flagged.id, flag_raw=None, range_raw="0 - 100000")
    _reroute(db, report)
    after = next(f for f in _facts(db) if f.id == flagged.id)
    assert after.status == "needs_review"
    assert after.gates["read_b_agrees"]["result"] == "fail" and after.gates["always_review"]["abnormal"] is True


@pytest.mark.parametrize("gate, change", [
    ("approved_source", ("UPDATE documents SET source_ok = false", {})),
    ("dates_valid", ("UPDATE reports SET collection_date = NULL", {})),
    ("unit_valid", ("UPDATE facts SET unit_text = 'mg/dL', unit_raw = 'mg/dL' WHERE id = :id", {})),
    ("value_plausible", ("UPDATE facts SET value_raw = '99999' WHERE id = :id", {})),
    ("read_b_agrees", ("UPDATE facts SET label_text = 'Some Other Test' WHERE id = :id", {})),
    ("unit_matches_evidence", ("UPDATE facts SET gates = jsonb_set(gates, '{unit_matches_evidence}', '{\"result\": \"fail\"}') WHERE id = :id", {})),
])
def test_each_gate_blocks_auto_accept(db, settings, gate, change):
    report = _trusted_assigned(db, settings)
    target = _auto(db)[0]
    sql, _ = change
    with db.begin() as c:
        c.execute(text(sql), {"id": target.id})
        c.execute(text("UPDATE facts SET status = 'needs_review' WHERE id = :id"), {"id": target.id})
    _reroute(db, report)
    after = next(f for f in _facts(db) if f.id == target.id)
    assert after.status == "needs_review" and after.gates[gate]["result"] != "pass", after.gates[gate]


def test_reject_during_routing_is_never_undone(db, settings):
    import threading

    from careledger import review
    from careledger.review import Conflict
    from careledger.users import seed_users

    seed_users(db, "pw")
    report, _ = _seed(db, settings)
    victim = _facts(db)[0]
    outcome = []
    conn = db.connect()
    tx = conn.begin()
    route_report(conn, report)  # holds the report's fact locks until commit

    def reject():
        try:
            review.reject(db, victim.id, 1, version=victim.version, reason="Duplicate row")
            outcome.append("rejected")
        except Conflict:
            outcome.append("conflict")

    t = threading.Thread(target=reject)
    t.start()
    t.join(1.0)
    assert t.is_alive(), "the reject should wait for routing to finish"
    tx.commit()
    conn.close()
    t.join(10)
    after = next(f for f in _facts(db) if f.id == victim.id)
    if outcome == ["rejected"]:
        assert after.status == "rejected"
    else:
        assert outcome == ["conflict"] and after.reviewed_by is None


def test_correction_keeps_the_analyte(db, settings):
    from careledger import review
    from careledger.users import seed_users

    seed_users(db, "pw")
    _seed(db, settings)
    f = next(x for x in _facts(db) if x.analyte_key)
    out = review.verify(db, f.id, 1, version=f.version, value=f.value_raw + "1")
    new = next(x for x in _facts(db) if str(x.id) == out["fact_id"])
    assert new.analyte_key == f.analyte_key and new.loinc == f.loinc and new.value_num is not None


def test_revoked_facts_show_why(db, settings):
    from careledger import layouts

    report = _trusted_assigned(db, settings)
    auto_ids = {f.id for f in _auto(db)}
    with db.begin() as c:
        layouts.revoke(c, report, "user:test", "test")
    after = [f for f in _facts(db) if f.id in auto_ids]
    assert all(f.status == "needs_review" and f.gates["layout_trusted"]["result"] == "fail" for f in after)
    assert all("revoked" in f.gates["layout_trusted"]["detail"] for f in after)


def test_no_lab_name_means_no_trust(db, settings):
    report = _trusted_assigned(db, settings)
    with db.begin() as c:
        c.execute(text("UPDATE reports SET lab_name = NULL"))
    _reroute(db, report)
    assert _auto(db) == []
    assert _facts(db)[0].gates["layout_trusted"]["result"] == "fail"


@pytest.mark.parametrize("result", ["fail", "n/a", None])
def test_decide_every_gate(result):
    for g in GATES:
        gates = {x: {"result": "pass"} for x in GATES}
        if result is None:
            del gates[g]
        else:
            gates[g] = {"result": result}
        assert decide(gates, {}) == "needs_review", g
