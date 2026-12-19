import pytest
from datetime import datetime, timedelta, timezone

import httpx2
from sqlalchemy import select, text

from careledger import schema
from careledger.audit import verify_chain
from careledger.llm.gemini import GeminiClient
from careledger.pipeline.extract import handle_extract
from careledger.pipeline.pages import handle_pages
from careledger.pipeline.words import handle_words
from careledger.runner.worker import run_once
from tests.llm.fakes import FakeSdk, quota_error, response
from tests.pipeline.conftest import claim_step, upload


def _prepare(db, settings, data):
    doc = upload(db, settings, data)
    handle_pages(db, claim_step(db, "pages"), data_dir=settings.data_dir)
    handle_words(db, claim_step(db, "words"), data_dir=settings.data_dir)
    return doc


def _page_words(db, doc, page_no):
    with db.connect() as c:
        pid = c.execute(select(schema.pages.c.id).where(schema.pages.c.document_id == doc,
                                                       schema.pages.c.page_no == page_no)).scalar_one()
        return c.execute(select(schema.words).where(schema.words.c.page_id == pid)).all()


def answer_from_truth(db, doc, truth, page_no, *, wrong_value_for: int | None = None):
    """What a perfect model read would return for this page, built from the generator's ground truth."""
    words = _page_words(db, doc, page_no)
    rows = []
    truth_rows = [r for r in truth["rows"] if r["page_no"] == page_no]
    for i, r in enumerate(truth_rows):
        value = next(w for w in words if w.text == r["value_text"])
        band = [w for w in words if abs((w.y0 + w.y1) / 2 - (value.y0 + value.y1) / 2) < 8]
        label = [w for w in band if w.x1 < value.x0 - 20 and w.x0 < 700]
        unit = [w for w in band if w.text == r["unit"] and w.x0 > value.x1]
        value_ids = [value.word_id]
        value_raw = r["value_text"]
        if wrong_value_for == i:  # cite the next row's value instead
            nxt = next(w for w in words if w.text == truth_rows[i + 1]["value_text"])
            value_ids, value_raw = [nxt.word_id], nxt.text
        rows.append({"label_raw": r["label"], "value_raw": value_raw, "unit_raw": r["unit"], "range_raw": r["range_text"],
                     "flag_raw": r["flag"], "label_ids": [w.word_id for w in sorted(label, key=lambda w: w.x0)],
                     "value_ids": value_ids, "unit_ids": [w.word_id for w in unit][:1], "range_ids": []})
    from careledger.pipeline.extract import date_word_ids

    return {"doc_type": "lab_report", "lab_name": truth["lab_name"], "collection_date": truth["collection_date"],
            "collection_date_ids": date_word_ids(words, truth["collection_date"]),
            "report_date": truth["report_date"], "patient": {"name": ""}, "rows": rows}


def _factory(sdk):
    return lambda engine: GeminiClient(engine, model="fake", api_key="x", sdk_client=sdk)


def _report_values(db):
    with db.connect() as c:
        return c.execute(select(schema.report_values).order_by(schema.report_values.c.page_id, schema.report_values.c.row_index)).all()


def _q(db, sql):
    with db.connect() as c:
        return c.execute(text(sql)).all()


def test_synthetic_report_becomes_values_for_review(db, settings, report18):
    pdf, truth = report18
    doc = _prepare(db, settings, pdf)
    sdk = FakeSdk(response(answer_from_truth(db, doc, truth, 1)), response(answer_from_truth(db, doc, truth, 2)))
    handle_extract(db, claim_step(db, "extract"), data_dir=settings.data_dir, client_factory=_factory(sdk))
    report_values = _report_values(db)
    assert len(report_values) == 18 and {f.status for f in report_values} == {"needs_review"}
    assert all(f.gates["grounded"]["result"] == "pass" for f in report_values), [f.gates for f in report_values if f.gates["grounded"]["result"] != "pass"]
    assert [f.label_text for f in report_values] == [r["label"] for r in truth["rows"]]
    assert [f.value_raw for f in report_values] == [r["value_text"] for r in truth["rows"]]
    assert sdk.calls == 2
    kinds = _q(db, "SELECT kind, reason FROM review_queue ORDER BY id")
    assert [k for k, _ in kinds].count("patient") == 1 and [k for k, _ in kinds].count("value") == 18
    (report,) = _q(db, "SELECT lab_name, collection_date FROM reports")
    assert report.lab_name == truth["lab_name"] and report.collection_date is not None
    assert _q(db, f"SELECT status FROM documents WHERE id = '{doc}'")[0].status == "done"
    assert verify_chain(db).ok
    assert len(_q(db, "SELECT 1 FROM audit_events WHERE action = 'value.extracted'")) == 18


def test_ungrounded_first_answer_retried_once(db, settings, report18):
    pdf, truth = report18
    doc = _prepare(db, settings, pdf)
    sdk = FakeSdk(response(answer_from_truth(db, doc, truth, 1, wrong_value_for=0)),
                  response(answer_from_truth(db, doc, truth, 1)), response(answer_from_truth(db, doc, truth, 2)))
    handle_extract(db, claim_step(db, "extract"), data_dir=settings.data_dir, client_factory=_factory(sdk))
    first = _report_values(db)[0]
    assert first.gates["grounded"]["result"] == "pass" and first.model_read["attempt"] == 2 and sdk.calls == 3
    assert "previous answer" in sdk.kwargs[1]["contents"][1] and "not_same_row" in sdk.kwargs[1]["contents"][1]


def test_ungrounded_after_retry_goes_to_review_with_reasons(db, settings, report18):
    pdf, truth = report18
    doc = _prepare(db, settings, pdf)
    bad = answer_from_truth(db, doc, truth, 1, wrong_value_for=0)
    sdk = FakeSdk(response(bad), response(bad), response(answer_from_truth(db, doc, truth, 2)))
    handle_extract(db, claim_step(db, "extract"), data_dir=settings.data_dir, client_factory=_factory(sdk))
    first = _report_values(db)[0]
    assert first.status == "needs_review" and first.gates["grounded"]["result"] == "fail"
    assert "not_same_row" in first.gates["grounded"]["reasons"] and sdk.calls == 3
    reasons = [r for _, r in _q(db, "SELECT kind, reason FROM review_queue WHERE kind = 'value' ORDER BY id")]
    assert reasons[0] == "ungrounded" and set(reasons[1:]) == {"step2_review_all"}


def test_quota_defers_without_spending_attempts(db, settings, report18):
    pdf, truth = report18
    _prepare(db, settings, pdf)
    sdk = FakeSdk(quota_error(per_day=False, retry_delay="60s"))
    handlers = {"extract": lambda e, c: handle_extract(e, c, data_dir=settings.data_dir, client_factory=_factory(sdk))}
    before = datetime.now(timezone.utc)
    run_once(db, "w", handlers=handlers)
    (row,) = _q(db, "SELECT status, attempts, deferrals, run_after FROM steps WHERE step = 'extract'")
    assert row.status == "queued" and row.attempts == 0 and row.deferrals == 1
    assert before + timedelta(seconds=55) < row.run_after < before + timedelta(seconds=70)
    assert _report_values(db) == []


def test_timeout_retries_through_runner(db, settings, report18):
    pdf, _ = report18
    _prepare(db, settings, pdf)
    sdk = FakeSdk(httpx2.ReadTimeout("stuck"))
    handlers = {"extract": lambda e, c: handle_extract(e, c, data_dir=settings.data_dir, client_factory=_factory(sdk))}
    run_once(db, "w", handlers=handlers)
    (row,) = _q(db, "SELECT status, attempts, last_error FROM steps WHERE step = 'extract'")
    assert row.status == "queued" and row.attempts == 1 and "TimedOut" in row.last_error
    assert _report_values(db) == []


def test_rerun_after_crash_does_not_duplicate_values(db, settings, report18):
    pdf, truth = report18
    doc = _prepare(db, settings, pdf)
    answers = [response(answer_from_truth(db, doc, truth, 1)), response(answer_from_truth(db, doc, truth, 2))]
    c = claim_step(db, "extract")
    handle_extract(db, c, data_dir=settings.data_dir, client_factory=_factory(FakeSdk(*answers)))
    handle_extract(db, c, data_dir=settings.data_dir, client_factory=_factory(FakeSdk()))
    assert len(_report_values(db)) == 18


def test_unapproved_document_never_reaches_gemini(db, settings, report18):
    pdf, _ = report18
    doc = _prepare(db, settings, pdf)
    with db.begin() as c:
        c.execute(text("UPDATE documents SET source_ok = false WHERE id = :id"), {"id": doc})
    sdk = FakeSdk()
    handlers = {"extract": lambda e, c: handle_extract(e, c, data_dir=settings.data_dir, client_factory=_factory(sdk))}
    run_once(db, "w", handlers=handlers)
    (row,) = _q(db, "SELECT status, last_error FROM steps WHERE step = 'extract'")
    assert row.status == "dead" and "source_not_approved" in row.last_error and sdk.calls == 0


def test_report_dates_parse_indian_formats():
    from datetime import date

    from careledger.pipeline.extract import parse_report_date

    assert parse_report_date("15/02/2026") == date(2026, 2, 15)
    assert parse_report_date(":21/Apr/2021 01:09PM") == date(2021, 4, 21)
    assert parse_report_date("03 Nov 2020 12:34") == date(2020, 11, 3)
    assert parse_report_date("22-12-2023") == date(2023, 12, 22)
    assert parse_report_date("") is None and parse_report_date("soon") is None


def _extract_with(db, settings, sdk):
    from careledger.runner.worker import run_once

    handlers = {"extract": lambda e, c: handle_extract(e, c, data_dir=settings.data_dir, client_factory=_factory(sdk))}
    run_once(db, "w", handlers=handlers)


def test_unreadable_page_becomes_a_page_item_that_can_be_dismissed(db, settings, report18, logged_in_client):
    from tests.llm.fakes import response as resp

    pdf, truth = report18
    doc = _prepare(db, settings, pdf)
    sdk = FakeSdk(resp('{"rows": [', finish="MAX_TOKENS"), resp('{"rows": [', finish="MAX_TOKENS"),
                  response(answer_from_truth(db, doc, truth, 2)))
    _extract_with(db, settings, sdk)
    (item,) = _q(db, "SELECT id, kind, reason, page_id FROM review_queue WHERE kind = 'unreadable_page'")
    assert item.reason == "page_unreadable_by_model" and item.page_id is not None
    (report,) = _q(db, "SELECT id FROM reports")
    assert logged_in_client.post(f"/api/reports/{report.id}/patient", json={"patient_id": 1}).status_code == 200
    for f in _report_values(db):  # clear the value items (whose report it is was answered first)
        assert logged_in_client.post(f"/api/values/{f.id}/verify", json={"version": f.version}).status_code == 200
    nxt = logged_in_client.get("/api/review/next").json()
    assert nxt["kind"] == "unreadable_page" and nxt["item_id"] == item.id
    r = logged_in_client.post(f"/api/review/{item.id}/dismiss", json={"reason": "page_not_a_lab_table"})
    assert r.status_code == 200
    assert logged_in_client.get("/api/review/next").json() is None
    assert len(_q(db, "SELECT 1 FROM audit_events WHERE action = 'review.dismissed'")) == 1


def test_retry_that_drops_rows_is_not_used(db, settings, report18):
    pdf, truth = report18
    doc = _prepare(db, settings, pdf)
    first = answer_from_truth(db, doc, truth, 1, wrong_value_for=0)
    retry = dict(first, rows=first["rows"][1:])  # the model "fixes" row 0 by dropping it
    sdk = FakeSdk(response(first), response(retry), response(answer_from_truth(db, doc, truth, 2)))
    _extract_with(db, settings, sdk)
    report_values = _report_values(db)
    assert len(report_values) == 18 and report_values[0].gates["grounded"]["result"] == "fail"
    assert report_values[0].model_read["retry_rows"] == 11 and report_values[0].model_read["first_rows"] == 12


def test_no_rows_at_all_raises_a_page_item(db, settings, report18):
    pdf, truth = report18
    doc = _prepare(db, settings, pdf)
    empty = {"doc_type": "lab_report", "rows": []}
    sdk = FakeSdk(response(empty), response(empty), response(answer_from_truth(db, doc, truth, 2)))
    _extract_with(db, settings, sdk)
    assert [r.reason for r in _q(db, "SELECT reason FROM review_queue WHERE kind = 'unreadable_page'")] == ["no_rows_found"]


def test_quota_on_the_retry_call_defers_and_keeps_nothing(db, settings, report18):
    pdf, truth = report18
    doc = _prepare(db, settings, pdf)
    sdk = FakeSdk(response(answer_from_truth(db, doc, truth, 1, wrong_value_for=0)), quota_error(per_day=False))
    _extract_with(db, settings, sdk)
    (row,) = _q(db, "SELECT status, attempts, deferrals FROM steps WHERE step = 'extract'")
    assert row.status == "queued" and row.attempts == 0 and row.deferrals == 1 and _report_values(db) == []


def test_per_day_quota_waits_until_tomorrow(db, settings, report18):
    pdf, _ = report18
    _prepare(db, settings, pdf)
    _extract_with(db, settings, FakeSdk(quota_error(per_day=True, retry_delay=None)))
    (row,) = _q(db, "SELECT status, run_after FROM steps WHERE step = 'extract'")
    assert row.status == "queued" and row.run_after > datetime.now(timezone.utc) + timedelta(minutes=30)


def _waited_since(db, hours):
    with db.begin() as c:
        sid = c.execute(text("SELECT id FROM steps WHERE step = 'extract'")).scalar()
        c.execute(text("INSERT INTO step_attempts (step_id, attempt, started_at, ended_at, worker, outcome, error) "
                       "VALUES (:s, 0, now() - make_interval(hours => :h), now() - make_interval(hours => :h), "
                       "'w', 'deferred', 'quota wait')"), {"s": sid, "h": hours})
        c.execute(text("UPDATE steps SET quota_since = now() - make_interval(hours => :h) WHERE id = :s"),
                  {"s": sid, "h": hours})


def test_quota_waits_give_up_after_72h(db, settings, report18):
    pdf, _ = report18
    _prepare(db, settings, pdf)
    _waited_since(db, 73)
    _extract_with(db, settings, FakeSdk(quota_error(per_day=True)))
    (row,) = _q(db, "SELECT status, last_error FROM steps WHERE step = 'extract'")
    assert row.status == "dead" and "quota" in row.last_error and "72 h" in row.last_error
    (doc,) = _q(db, "SELECT status FROM documents")
    assert doc.status == "dead"


def test_quota_waits_within_72h_keep_waiting(db, settings, report18):
    pdf, _ = report18
    _prepare(db, settings, pdf)
    _waited_since(db, 47)  # two daily waits so far
    _extract_with(db, settings, FakeSdk(quota_error(per_day=True)))
    (row,) = _q(db, "SELECT status FROM steps WHERE step = 'extract'")
    assert row.status == "queued"


@pytest.mark.parametrize("code", [400, 401, 403, 404])
def test_bad_key_gives_up_on_first_attempt(db, settings, report18, code):
    from google.genai import errors

    pdf, _ = report18
    _prepare(db, settings, pdf)
    _extract_with(db, settings, FakeSdk(errors.ClientError(code, {"error": {"code": code, "message": "API key not valid",
                                                                              "status": "INVALID_ARGUMENT"}})))
    (row,) = _q(db, "SELECT status, attempts, last_error FROM steps WHERE step = 'extract'")
    assert row.status == "dead" and row.attempts == 1 and "Gemini refused the key or model" in row.last_error


def test_ocr_pages_use_photo_rules(db, settings, report18, monkeypatch):
    import careledger.pipeline.extract as ex

    pdf, truth = report18
    doc = _prepare(db, settings, pdf)
    with db.begin() as c:
        c.execute(text("UPDATE pages SET word_source = 'ocr' WHERE document_id = :d AND page_no = 1"), {"d": doc})
    seen = []
    real = ex._check
    monkeypatch.setattr(ex, "_check", lambda rows, words, image_page: seen.append(image_page) or real(rows, words, image_page))
    sdk = FakeSdk(response(answer_from_truth(db, doc, truth, 1)), response(answer_from_truth(db, doc, truth, 2)))
    _extract_with(db, settings, sdk)
    assert seen[0] is True and seen[-1] is False


def test_ocr_unit_that_disagrees_with_the_model_is_evidence_not_the_shown_unit(db, settings, report18, monkeypatch):
    # Real lab images: OCR read 'g/dL' as '7p/6' while the model read it right; the app showed '7p/6'.
    import dataclasses

    import careledger.pipeline.extract as ex

    pdf, truth = report18
    doc = _prepare(db, settings, pdf)
    with db.begin() as c:
        c.execute(text("UPDATE pages SET word_source = 'ocr' WHERE document_id = :d AND page_no = 1"), {"d": doc})
    real = ex._check

    def garbled(rows, words, image_page):
        checks = real(rows, words, image_page)
        if image_page:
            checks[0] = dataclasses.replace(checks[0], unit_ok=False, unit_text="7p/6")
        return checks

    monkeypatch.setattr(ex, "_check", garbled)
    sdk = FakeSdk(response(answer_from_truth(db, doc, truth, 1)), response(answer_from_truth(db, doc, truth, 2)))
    _extract_with(db, settings, sdk)
    first = _report_values(db)[0]
    assert first.unit_text is None and first.unit_raw
    assert first.gates["unit_matches_evidence"] == {"result": "fail", "page_text": "7p/6"}


def _headers(db):
    return [h for (h,) in _q(db, "SELECT header FROM pages ORDER BY page_no")]


def test_collection_date_is_grounded_only_when_its_words_say_it(db, settings, report18):
    pdf, truth = report18
    doc = _prepare(db, settings, pdf)
    good = answer_from_truth(db, doc, truth, 1)
    elsewhere = {**answer_from_truth(db, doc, truth, 2), "collection_date_ids": good["rows"][0]["value_ids"]}
    sdk = FakeSdk(response(good), response(elsewhere))
    handle_extract(db, claim_step(db, "extract"), data_dir=settings.data_dir, client_factory=_factory(sdk))
    h1, h2 = _headers(db)
    assert h1["collection_date_grounded"] is True and h2["collection_date_grounded"] is False


def test_grounded_date_in_another_format_passes():
    from careledger.pipeline.extract import date_grounded
    from careledger.words import Word

    words = {"w1": Word("w1", "Collected:", 0, 0, 1, 1), "w2": Word("w2", "15/02/2026", 2, 0, 3, 1)}
    assert date_grounded(words, ["w2"], "15 Feb 2026") and not date_grounded(words, ["w2"], "16 Feb 2026")
    assert not date_grounded(words, [], "15/02/2026") and not date_grounded(words, ["w9"], "15/02/2026")


def test_ungrounded_collection_date_blocks_auto_check(db, settings, report18):
    from careledger.route import handle_route

    pdf, truth = report18
    doc = _prepare(db, settings, pdf)
    a1, a2 = (answer_from_truth(db, doc, truth, n) for n in (1, 2))
    a1["collection_date_ids"], a2["collection_date_ids"] = [], []
    handle_extract(db, claim_step(db, "extract"), data_dir=settings.data_dir,
                   client_factory=_factory(FakeSdk(response(a1), response(a2))))
    handle_route(db, claim_step(db, "route"))
    gates = [f.gates["dates_valid"] for f in _report_values(db)]
    assert all(g["result"] == "fail" and "not printed" in g["detail"] for g in gates), gates[0]


def test_a_misconfigured_provider_gives_up_on_first_attempt(db, settings, report18):
    """Review of decision 076: a config error raised while building the client (unknown provider, no LLM_MODEL)
    must dead-letter at once, like a refused key, not crash the step and retry."""
    from careledger.llm.gemini import NotConfigured
    from careledger.runner.worker import run_once

    pdf, _ = report18
    _prepare(db, settings, pdf)

    def factory(engine):
        raise NotConfigured("LLM_MODEL is not set for LLM_PROVIDER=nim")

    run_once(db, "w", handlers={"extract": lambda e, c: handle_extract(e, c, data_dir=settings.data_dir,
                                                                        client_factory=factory)})
    (row,) = _q(db, "SELECT status, attempts, last_error FROM steps WHERE step = 'extract'")
    assert row.status == "dead" and row.attempts == 1 and "LLM_MODEL is not set" in row.last_error
