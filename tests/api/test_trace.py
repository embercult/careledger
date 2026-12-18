from sqlalchemy import text

from careledger import review
from careledger.devseed import seed


def test_trace_lists_steps_attempts_calls_and_gates(logged_in, db, settings):
    (d,) = seed(db, settings, n=1, seed=3)
    with db.begin() as c:  # one logged Gemini call, as the real client would write
        c.execute(text("INSERT INTO llm_calls (document_id, page_no, model, cache_hit, latency_s, input_tokens, "
                       "output_tokens, finish_reason, outcome) VALUES (:d, 1, 'm', false, 2.5, 900, 300, 'STOP', 'ok')"),
                  {"d": d["document_id"]})
    t = logged_in.get(f"/api/documents/{d['document_id']}/trace").json()
    assert [s["step"] for s in t["steps"]] == ["pages", "words", "extract", "route"]
    assert all(s["status"] == "done" and s["attempts_detail"][0]["outcome"] == "ok" for s in t["steps"])
    assert t["llm_calls"][0]["latency_s"] == 2.5
    assert len(t["report_values"]) == d["report_values"] and "layout_trusted" in t["report_values"][0]["gates"]
    assert logged_in.get("/api/documents/00000000-0000-0000-0000-000000000000/trace").status_code == 404


def test_timeline_groups_by_loinc(logged_in, db, settings):
    docs = seed(db, settings, n=2, seed=3)
    with db.begin() as c:
        c.execute(text("UPDATE reports SET patient_id = 1"))
        rows = c.execute(text("SELECT id FROM report_values WHERE lab_test_key = 'urea'")).all()
    if len(rows) < 2:  # make sure both reports carry urea under different printed names
        with db.begin() as c:
            c.execute(text("UPDATE report_values SET lab_test_key = 'urea', label_text = 'Blood Urea' WHERE id = "
                           "(SELECT id FROM report_values WHERE report_id = (SELECT id FROM reports WHERE document_id = :d) LIMIT 1)"),
                      {"d": docs[0]["document_id"]})
            c.execute(text("UPDATE report_values SET lab_test_key = 'urea', label_text = 'UREA' WHERE id = "
                           "(SELECT id FROM report_values WHERE report_id = (SELECT id FROM reports WHERE document_id = :d) LIMIT 1)"),
                      {"d": docs[1]["document_id"]})
    with db.begin() as c:
        c.execute(text("UPDATE report_values SET status = 'verified' WHERE lab_test_key = 'urea'"))
    labels = {p["label"] for p in logged_in.get("/api/patients/1/timeline").json() if p["lab_test_key"] == "urea"}
    assert labels == {"Urea"}
    brief = logged_in.get("/api/patients/1/brief").json()
    assert [a["label"] for a in brief["lab_tests"]].count("Urea") == 1


def test_defer_sets_reason_and_run_after_in_trace(db):
    from datetime import datetime, timedelta, timezone

    from careledger.runner.queue import claim, defer, enqueue
    from careledger.trace import document_trace
    from tests.runner.helpers import make_document

    doc = make_document(db)
    with db.begin() as c:
        enqueue(c, doc, "extract")
    now = datetime.now(timezone.utc)
    cl = claim(db, "w", now=now)
    defer(db, cl, now + timedelta(hours=9), "rate limited (per day)", now=now)
    (step,) = document_trace(db, doc)["steps"]
    assert step["run_after"] == (now + timedelta(hours=9)).isoformat()
    assert step["last_error"].startswith("quota wait until") and step["attempts_detail"][0]["outcome"] == "deferred"
