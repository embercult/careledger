"""Step 5: reports formed from pages by header, the parent chosen from the header, duplicates and amendments."""
import random

import pytest
from sqlalchemy import select, text

from careledger import schema
from careledger.data import load_analytes
from careledger.devseed import GroundTruthClient
from careledger.generator import (
    PATIENTS,
    ground_truth,
    ground_truth_multi,
    make_report,
    render_pdf,
)
from careledger.pipeline.extract import handle_extract
from careledger.pipeline.group import split_pages
from careledger.pipeline.pages import handle_pages
from careledger.pipeline.words import handle_words
from careledger.route import handle_route
from careledger.runner.worker import run_once
from tests.pipeline.conftest import SECRET, upload


def _spec(seed, patient=0, n=6, layout="basic"):
    return make_report(random.Random(seed), load_analytes(), layout, PATIENTS[patient], n_rows=n)


def _pdf(tmp_path, spec_or_specs, name):
    return render_pdf(spec_or_specs, tmp_path / f"{name}.pdf", SECRET).read_bytes()


def _run(db, settings, data, truth, truths):
    doc = upload(db, settings, data)
    truths[doc] = truth
    client = GroundTruthClient(db, truths)
    handlers = {"pages": lambda e, c: handle_pages(e, c, data_dir=settings.data_dir),
                "words": lambda e, c: handle_words(e, c, data_dir=settings.data_dir),
                "extract": lambda e, c: handle_extract(e, c, data_dir=settings.data_dir, client_factory=lambda _e: client),
                "route": lambda e, c: handle_route(e, c)}
    while run_once(db, "test", handlers=handlers):
        pass
    return doc


def _reports(db, doc):
    with db.connect() as c:
        return c.execute(text("""SELECT r.*, (SELECT count(*) FROM facts f WHERE f.report_id = r.id) AS n_facts,
                                 (SELECT array_agg(p.page_no ORDER BY p.page_no) FROM report_pages rp
                                  JOIN pages p ON p.id = rp.page_id WHERE rp.report_id = r.id) AS page_nos
                                 FROM reports r WHERE r.document_id = :d ORDER BY page_nos"""), {"d": doc}).all()


H = {"lab_name": "Lab", "collection_date": "01/02/2025", "patient": {"name": "Sushila Devi"}}


def test_headerless_page_joins_previous_report():
    other = {**H, "collection_date": "02/02/2025"}
    assert split_pages([H, None, {}, other, H]) == [[1, 2, 3], [4], [5]]
    assert split_pages([None, H]) == [[1, 2]]  # a leading header-less page belongs to the first report


def test_two_reports_in_one_pdf_become_two_reports(db, settings, tmp_path):
    a, b = _spec(1, patient=0), _spec(2, patient=1)
    doc = _run(db, settings, _pdf(tmp_path, [a, b], "ab"), ground_truth_multi([a, b]), {})
    reps = _reports(db, doc)
    assert [r.page_nos for r in reps] == [[1], [2]]
    assert [r.n_facts for r in reps] == [len(a.rows), len(b.rows)]
    with db.connect() as c:
        names = [c.execute(text("SELECT display_name FROM patients WHERE id = :i"), {"i": r.patient_id}).scalar()
                 for r in reps]
    assert names == ["Sushila Devi", "Ramesh Kumar"]  # each parent chosen from its own page's header


def test_single_report_document_unchanged(db, settings, tmp_path):
    a = _spec(3, n=18)
    doc = _run(db, settings, _pdf(tmp_path, a, "a"), ground_truth(a), {})
    [rep] = _reports(db, doc)
    assert rep.page_nos == [1, 2] and rep.n_facts == 18 and rep.patient_id is not None
    with db.connect() as c:
        open_patient_items = c.execute(text("SELECT count(*) FROM review_items WHERE kind = 'patient' "
                                            "AND resolved_at IS NULL")).scalar()
        actor = c.execute(text("SELECT actor FROM audit_events WHERE action = 'report.patient_assigned'")).scalar()
    assert open_patient_items == 0 and actor == "worker:group"


def test_unknown_parent_keeps_the_question(db, settings, tmp_path):
    a = _spec(4)
    truth = ground_truth(a)
    truth["patient"] = {"name": "Anita Rao"}  # model reads a name that is not one of the parents
    doc = _run(db, settings, _pdf(tmp_path, a, "u"), truth, {})
    [rep] = _reports(db, doc)
    assert rep.patient_id is None
    with db.connect() as c:
        reason = c.execute(text("SELECT reason FROM review_items WHERE kind = 'patient' AND resolved_at IS NULL")).scalar()
    assert "Anita Rao" in reason


def _resent(spec):
    # The same report forwarded as a different file (here: re-rendered in the dense layout, so the bytes differ).
    import dataclasses

    return dataclasses.replace(spec, layout="dense")


def _amended(spec, i=0):
    import dataclasses

    row = spec.rows[i]
    new = dataclasses.replace(row, value=row.value + 1, value_text=f"{row.value + 1:g}" if "." not in row.value_text
                              else f"{row.value + 1:.{len(row.value_text.split('.')[1])}f}")
    return dataclasses.replace(spec, layout="dense", rows=(new, *spec.rows[1:])), row, new


def _facts(db, report_id):
    with db.connect() as c:
        return c.execute(select(schema.facts).where(schema.facts.c.report_id == report_id)
                         .order_by(schema.facts.c.row_index)).all()


def test_resent_report_is_suppressed_and_linked(db, settings, tmp_path):
    a = _spec(5)
    truths = {}
    first = _run(db, settings, _pdf(tmp_path, a, "first"), ground_truth(a), truths)
    second = _run(db, settings, _pdf(tmp_path, _resent(a), "second"), ground_truth(_resent(a)), truths)
    [orig], [dup] = _reports(db, first), _reports(db, second)
    assert dup.duplicate_of == orig.id and orig.duplicate_of is None
    assert {x.status for x in _facts(db, dup.id)} == {"suppressed_duplicate"}
    with db.connect() as c:
        open_items = c.execute(text("SELECT count(*) FROM review_items WHERE report_id = :r AND resolved_at IS NULL"),
                               {"r": dup.id}).scalar()
        audited = c.execute(text("SELECT reason FROM audit_events WHERE action = 'report.duplicate_suppressed'")).scalar()
    assert open_items == 0 and str(orig.id) in audited


def test_duplicate_of_a_duplicate_points_at_the_original(db, settings, tmp_path):
    import dataclasses

    a = _spec(6)
    truths = {}
    first = _run(db, settings, _pdf(tmp_path, a, "1"), ground_truth(a), truths)
    _run(db, settings, _pdf(tmp_path, _resent(a), "2"), ground_truth(_resent(a)), truths)
    third_spec = dataclasses.replace(a, report_id=a.report_id + "x")  # a third copy, different bytes again
    third = _run(db, settings, _pdf(tmp_path, third_spec, "3"), ground_truth(third_spec), truths)
    assert _reports(db, third)[0].duplicate_of == _reports(db, first)[0].id


def test_one_changed_value_is_an_amendment_not_a_duplicate(db, settings, tmp_path):
    a = _spec(7)
    b, old_row, new_row = _amended(a)
    truths = {}
    first = _run(db, settings, _pdf(tmp_path, a, "orig"), ground_truth(a), truths)
    second = _run(db, settings, _pdf(tmp_path, b, "amended"), ground_truth(b), truths)
    [orig], [amend] = _reports(db, first), _reports(db, second)
    assert amend.duplicate_of is None and amend.amends == orig.id
    facts = {x.value_raw: x for x in _facts(db, amend.id)}
    changed = facts[new_row.value_text]
    assert changed.status == "needs_review"
    assert changed.gates["grouping_certain"]["result"] == "fail"
    assert old_row.value_text in changed.gates["grouping_certain"]["detail"]
    unchanged = [x for v, x in facts.items() if v != new_row.value_text]
    assert unchanged and all(x.status == "suppressed_duplicate" for x in unchanged)  # already on the timeline


def test_group_step_is_idempotent(db, settings, tmp_path):
    from careledger.pipeline.group import group_document

    a = _spec(8)
    truths = {}
    _run(db, settings, _pdf(tmp_path, a, "o"), ground_truth(a), truths)
    second = _run(db, settings, _pdf(tmp_path, _resent(a), "r"), ground_truth(_resent(a)), truths)
    with db.begin() as c:
        before = c.execute(text("SELECT count(*) FROM audit_events")).scalar()
        group_document(c, second)
        group_document(c, second)
        after = c.execute(text("SELECT count(*) FROM audit_events")).scalar()
        n_reports = c.execute(text("SELECT count(*) FROM reports")).scalar()
    assert after == before and n_reports == 2


def test_verifying_an_amended_value_retires_the_old_one(db, settings, tmp_path):
    from careledger import review
    from careledger.users import seed_users

    seed_users(db, "pw")
    a = _spec(9)
    b, old_row, new_row = _amended(a)
    truths = {}
    first = _run(db, settings, _pdf(tmp_path, a, "o9"), ground_truth(a), truths)
    second = _run(db, settings, _pdf(tmp_path, b, "a9"), ground_truth(b), truths)
    [orig], [amend] = _reports(db, first), _reports(db, second)
    old = next(x for x in _facts(db, orig.id) if x.value_raw == old_row.value_text)
    new = next(x for x in _facts(db, amend.id) if x.value_raw == new_row.value_text)
    review.verify(db, new.id, 1, version=new.version)
    assert next(x for x in _facts(db, orig.id) if x.id == old.id).status == "superseded"
    with db.connect() as c:
        why = c.execute(text("SELECT reason FROM audit_events WHERE action = 'fact.superseded_by_amendment'")).scalar()
    assert str(new.id) in why


def _two_parts(db, settings, tmp_path, seed=10):
    """One report sent as two files (e.g. two WhatsApp photos): same header, different tests on each."""
    import dataclasses

    a = _spec(seed, n=12)
    p1, p2 = dataclasses.replace(a, rows=a.rows[:6]), dataclasses.replace(a, rows=a.rows[6:])
    truths = {}
    d1 = _run(db, settings, _pdf(tmp_path, p1, f"p1_{seed}"), ground_truth(p1), truths)
    d2 = _run(db, settings, _pdf(tmp_path, p2, f"p2_{seed}"), ground_truth(p2), truths)
    return _reports(db, d1)[0], _reports(db, d2)[0]


def _grouping_item(db):
    with db.connect() as c:
        return c.execute(text("SELECT * FROM review_items WHERE kind = 'grouping'")).one()


def test_second_photo_of_a_report_asks_same_report(db, settings, tmp_path):
    first, second = _two_parts(db, settings, tmp_path)
    item = _grouping_item(db)
    assert item.report_id == second.id and item.other_report_id == first.id and item.resolved_at is None
    assert {x.gates["grouping_certain"]["result"] for x in _facts(db, second.id)} == {"fail"}


def test_answer_same_merges_and_reroutes(db, settings, tmp_path):
    from careledger import review
    from careledger.users import seed_users

    seed_users(db, "pw")
    first, second = _two_parts(db, settings, tmp_path, seed=11)
    review.answer_grouping(db, _grouping_item(db).id, same=True, user_id=1)
    with db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM reports WHERE id = :r"), {"r": second.id}).scalar() == 0
        pages = c.execute(text("SELECT count(*) FROM report_pages WHERE report_id = :r"), {"r": first.id}).scalar()
        audited = c.execute(text("SELECT count(*) FROM audit_events WHERE action = 'report.merged'")).scalar()
    merged = _facts(db, first.id)
    assert pages == 2 and len(merged) == 12 and audited == 1
    assert {x.gates["grouping_certain"]["result"] for x in merged if x.status == "needs_review"} == {"pass"}


def test_merge_returns_decided_facts_to_review(db, settings, tmp_path):
    from careledger import review
    from careledger.users import seed_users

    seed_users(db, "pw")
    first, second = _two_parts(db, settings, tmp_path, seed=12)
    done = _facts(db, second.id)[0]
    review.verify(db, done.id, 1, version=done.version)
    review.answer_grouping(db, _grouping_item(db).id, same=True, user_id=1)
    assert next(x for x in _facts(db, first.id) if x.id == done.id).status == "needs_review"


def test_answer_different_keeps_both(db, settings, tmp_path):
    from careledger import review
    from careledger.users import seed_users

    seed_users(db, "pw")
    _, second = _two_parts(db, settings, tmp_path, seed=13)
    review.answer_grouping(db, _grouping_item(db).id, same=False, user_id=1)
    assert _grouping_item(db).resolved_at is not None
    assert {x.gates["grouping_certain"]["result"] for x in _facts(db, second.id)} == {"pass"}
    with pytest.raises(review.Conflict):
        review.answer_grouping(db, _grouping_item(db).id, same=True, user_id=1)


def test_changing_the_parent_returns_decided_values_to_review(db, settings, tmp_path):
    from careledger import review
    from careledger.users import seed_users

    seed_users(db, "pw")
    a = _spec(14)
    doc = _run(db, settings, _pdf(tmp_path, a, "p14"), ground_truth(a), {})
    [rep] = _reports(db, doc)
    assert rep.patient_id == 1  # chosen from the header
    done = _facts(db, rep.id)[0]
    review.verify(db, done.id, 1, version=done.version)
    review.assign_patient(db, rep.id, 2, 1)  # a person says it is the other parent's report
    assert next(x for x in _facts(db, rep.id) if x.id == done.id).status == "needs_review"
    with db.connect() as c:
        why = c.execute(text("SELECT reason FROM audit_events WHERE action = 'report.patient_changed'")).scalar()
    assert "back to review" in why
