"""Step 5: reports formed from pages by header, the parent chosen from the header, duplicates and amendments."""
import random

import pytest
from sqlalchemy import select, text

from careledger import schema
from careledger.data import load_lab_tests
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
    return make_report(random.Random(seed), load_lab_tests(), layout, PATIENTS[patient], n_rows=n)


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
        return c.execute(text("""SELECT r.*, (SELECT count(*) FROM report_values f WHERE f.report_id = r.id) AS n_values,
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
    assert [r.n_values for r in reps] == [len(a.rows), len(b.rows)]
    with db.connect() as c:
        names = [c.execute(text("SELECT display_name FROM patients WHERE id = :i"), {"i": r.patient_id}).scalar()
                 for r in reps]
    assert names == ["Sushila Devi", "Ramesh Kumar"]  # each parent chosen from its own page's header


def test_single_report_document_unchanged(db, settings, tmp_path):
    a = _spec(3, n=18)
    doc = _run(db, settings, _pdf(tmp_path, a, "a"), ground_truth(a), {})
    [rep] = _reports(db, doc)
    assert rep.page_nos == [1, 2] and rep.n_values == 18 and rep.patient_id is not None
    with db.connect() as c:
        open_patient_items = c.execute(text("SELECT count(*) FROM review_queue WHERE kind = 'patient' "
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
        reason = c.execute(text("SELECT reason FROM review_queue WHERE kind = 'patient' AND resolved_at IS NULL")).scalar()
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


def _report_values(db, report_id):
    with db.connect() as c:
        return c.execute(select(schema.report_values).where(schema.report_values.c.report_id == report_id)
                         .order_by(schema.report_values.c.row_index)).all()


def test_resent_report_is_linked_and_not_shown_twice(db, settings, tmp_path):
    a = _spec(5)
    truths = {}
    first = _run(db, settings, _pdf(tmp_path, a, "first"), ground_truth(a), truths)
    second = _run(db, settings, _pdf(tmp_path, _resent(a), "second"), ground_truth(_resent(a)), truths)
    [orig], [dup] = _reports(db, first), _reports(db, second)
    assert dup.resent_of == orig.id and orig.resent_of is None
    assert {x.status for x in _report_values(db, dup.id)} == {"already_shown"}
    with db.connect() as c:
        open_items = c.execute(text("SELECT count(*) FROM review_queue WHERE report_id = :r AND resolved_at IS NULL"),
                               {"r": dup.id}).scalar()
        audited = c.execute(text("SELECT reason FROM audit_events WHERE action = 'report.resent'")).scalar()
    assert open_items == 0 and str(orig.id) in audited


def test_a_resend_of_a_resend_points_at_the_original(db, settings, tmp_path):
    import dataclasses

    a = _spec(6)
    truths = {}
    first = _run(db, settings, _pdf(tmp_path, a, "1"), ground_truth(a), truths)
    _run(db, settings, _pdf(tmp_path, _resent(a), "2"), ground_truth(_resent(a)), truths)
    third_spec = dataclasses.replace(a, report_id=a.report_id + "x")  # a third copy, different bytes again
    third = _run(db, settings, _pdf(tmp_path, third_spec, "3"), ground_truth(third_spec), truths)
    assert _reports(db, third)[0].resent_of == _reports(db, first)[0].id


def test_one_changed_value_is_an_amendment_not_a_duplicate(db, settings, tmp_path):
    a = _spec(7)
    b, old_row, new_row = _amended(a)
    truths = {}
    first = _run(db, settings, _pdf(tmp_path, a, "orig"), ground_truth(a), truths)
    second = _run(db, settings, _pdf(tmp_path, b, "amended"), ground_truth(b), truths)
    [orig], [amend] = _reports(db, first), _reports(db, second)
    assert amend.resent_of is None and amend.amends == orig.id
    report_values = {x.value_raw: x for x in _report_values(db, amend.id)}
    changed = report_values[new_row.value_text]
    assert changed.status == "needs_review"
    assert changed.gates["grouping_certain"]["result"] == "fail"
    assert old_row.value_text in changed.gates["grouping_certain"]["detail"]
    unchanged = [x for v, x in report_values.items() if v != new_row.value_text]
    assert unchanged and all(x.status == "already_shown" for x in unchanged)  # already on the timeline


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
    old = next(x for x in _report_values(db, orig.id) if x.value_raw == old_row.value_text)
    new = next(x for x in _report_values(db, amend.id) if x.value_raw == new_row.value_text)
    review.verify(db, new.id, 1, version=new.version)
    assert next(x for x in _report_values(db, orig.id) if x.id == old.id).status == "replaced"
    with db.connect() as c:
        why = c.execute(text("SELECT reason FROM audit_events WHERE action = 'value.replaced_by_amendment'")).scalar()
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
        return c.execute(text("SELECT * FROM review_queue WHERE kind = 'grouping'")).one()


def test_second_photo_of_a_report_asks_same_report(db, settings, tmp_path):
    first, second = _two_parts(db, settings, tmp_path)
    item = _grouping_item(db)
    assert item.report_id == second.id and item.other_report_id == first.id and item.resolved_at is None
    assert {x.gates["grouping_certain"]["result"] for x in _report_values(db, second.id)} == {"fail"}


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
    merged = _report_values(db, first.id)
    assert pages == 2 and len(merged) == 12 and audited == 1
    assert {x.gates["grouping_certain"]["result"] for x in merged if x.status == "needs_review"} == {"pass"}


def test_merge_returns_decided_values_to_review(db, settings, tmp_path):
    from careledger import review
    from careledger.users import seed_users

    seed_users(db, "pw")
    first, second = _two_parts(db, settings, tmp_path, seed=12)
    done = _report_values(db, second.id)[0]
    with db.begin() as c:  # decided before "same report?" was asked (verifying now waits for the answer)
        c.execute(text("UPDATE report_values SET status = 'verified', version = version + 1 WHERE id = :v"),
                  {"v": done.id})
    review.answer_grouping(db, _grouping_item(db).id, same=True, user_id=1)
    assert next(x for x in _report_values(db, first.id) if x.id == done.id).status == "needs_review"


def test_answer_different_keeps_both(db, settings, tmp_path):
    from careledger import review
    from careledger.users import seed_users

    seed_users(db, "pw")
    _, second = _two_parts(db, settings, tmp_path, seed=13)
    review.answer_grouping(db, _grouping_item(db).id, same=False, user_id=1)
    assert _grouping_item(db).resolved_at is not None
    assert {x.gates["grouping_certain"]["result"] for x in _report_values(db, second.id)} == {"pass"}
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
    done = _report_values(db, rep.id)[0]
    review.verify(db, done.id, 1, version=done.version)
    review.assign_patient(db, rep.id, 2, 1)  # a person says it is the other parent's report
    assert next(x for x in _report_values(db, rep.id) if x.id == done.id).status == "needs_review"
    with db.connect() as c:
        why = c.execute(text("SELECT reason FROM audit_events WHERE action = 'report.patient_changed'")).scalar()
    assert "back to review" in why


# --- independent review fixes (step 5) ---

def _users(db):
    from careledger.users import seed_users

    seed_users(db, "pw")


def test_unread_parent_names_never_link_two_reports(db, settings, tmp_path):
    # Mother and father tested at one lab on one day, names unread: the second must not hide the first's values.
    a = _spec(20)
    b, _, _ = _amended(a)
    ta, tb = ground_truth(a), ground_truth(b)
    ta["patient"] = tb["patient"] = {"name": ""}
    truths = {}
    _run(db, settings, _pdf(tmp_path, a, "m"), ta, truths)
    second = _run(db, settings, _pdf(tmp_path, b, "f"), tb, truths)
    [rep] = _reports(db, second)
    assert rep.amends is None and rep.resent_of is None
    assert "already_shown" not in {x.status for x in _report_values(db, rep.id)}


def test_a_test_printed_twice_is_never_matched_by_name(db, settings, tmp_path):
    import dataclasses

    a = _spec(21)
    twin = dataclasses.replace(a.rows[1], label=a.rows[0].label)  # e.g. 'Glucose' fasting and PP
    a = dataclasses.replace(a, rows=(a.rows[0], twin, *a.rows[2:]))
    b, _, _ = _amended(a, i=1)  # the second 'Glucose' changes
    truths = {}
    _run(db, settings, _pdf(tmp_path, a, "t1"), ground_truth(a), truths)
    second = _run(db, settings, _pdf(tmp_path, b, "t2"), ground_truth(b), truths)
    [rep] = _reports(db, second)
    assert rep.resent_of is None
    label = " ".join(a.rows[0].label.casefold().split())
    twins = [x for x in _report_values(db, rep.id) if " ".join((x.label_text or x.label_raw).casefold().split()) == label]
    assert len(twins) == 2 and all(x.status == "needs_review" for x in twins)
    assert all("printed more than once" in x.gates["grouping_certain"]["detail"] for x in twins)


def test_changing_the_patient_of_a_resent_report_shows_its_values_again(db, settings, tmp_path):
    from careledger import review

    _users(db)
    a = _spec(22)
    truths = {}
    _run(db, settings, _pdf(tmp_path, a, "c1"), ground_truth(a), truths)
    second = _run(db, settings, _pdf(tmp_path, _resent(a), "c2"), ground_truth(_resent(a)), truths)
    [dup] = _reports(db, second)
    review.assign_patient(db, dup.id, 2, 1)  # it was the other parent's report after all
    [dup] = _reports(db, second)
    assert dup.resent_of is None
    assert "already_shown" not in {x.status for x in _report_values(db, dup.id)}


def test_rejecting_the_originals_value_brings_back_the_hidden_copy(db, settings, tmp_path):
    from careledger import review

    _users(db)
    a = _spec(23)
    truths = {}
    first = _run(db, settings, _pdf(tmp_path, a, "r1"), ground_truth(a), truths)
    second = _run(db, settings, _pdf(tmp_path, _resent(a), "r2"), ground_truth(_resent(a)), truths)
    [orig], [dup] = _reports(db, first), _reports(db, second)
    target = _report_values(db, orig.id)[0]
    review.reject(db, target.id, 1, version=target.version, reason="unreadable")
    back = [x for x in _report_values(db, dup.id) if x.label_raw == target.label_raw]
    assert back and back[0].status == "needs_review"


def test_a_resend_of_a_report_whose_values_were_all_rejected_is_not_hidden(db, settings, tmp_path):
    from careledger import review

    _users(db)
    a = _spec(24)
    truths = {}
    first = _run(db, settings, _pdf(tmp_path, a, "z1"), ground_truth(a), truths)
    for x in _report_values(db, _reports(db, first)[0].id):
        review.reject(db, x.id, 1, version=x.version, reason="unreadable")
    second = _run(db, settings, _pdf(tmp_path, _resent(a), "z2"), ground_truth(_resent(a)), truths)
    assert _reports(db, second)[0].resent_of is None


def test_a_regrouped_value_waits_for_a_person_even_on_a_trusted_layout(db, settings, tmp_path):
    from careledger import review

    _users(db)
    first, second = _two_parts(db, settings, tmp_path, seed=25)
    done = _report_values(db, second.id)[0]
    with db.begin() as c:  # decided before "same report?" was asked (verifying now waits for the answer)
        c.execute(text("UPDATE report_values SET status = 'verified', version = version + 1 WHERE id = :v"),
                  {"v": done.id})
    with db.begin() as c:
        c.execute(text("UPDATE layouts SET trusted = true, clean_verified_reports = 3"))
    review.answer_grouping(db, _grouping_item(db).id, same=True, user_id=1)
    assert next(x for x in _report_values(db, first.id) if x.id == done.id).status == "needs_review"


def test_merge_repoints_other_questions_about_the_merged_report(db, settings, tmp_path):
    import dataclasses

    from careledger import review

    _users(db)
    first, second = _two_parts(db, settings, tmp_path, seed=26)
    c3 = _spec(27)
    c3 = dataclasses.replace(c3, collection_date="01/01/2020")
    third = _reports(db, _run(db, settings, _pdf(tmp_path, c3, "third"), ground_truth(c3), {}))[0]
    with db.begin() as c:
        c.execute(text("INSERT INTO review_queue (kind, report_id, other_report_id, reason) "
                       "VALUES ('grouping', :t, :s, 'same_report: test')"), {"t": third.id, "s": second.id})
        item = c.execute(text("SELECT id FROM review_queue WHERE kind = 'grouping' AND report_id = :s"),
                         {"s": second.id}).scalar()
    review.answer_grouping(db, item, same=True, user_id=1)
    with db.connect() as c:
        other = c.execute(text("SELECT other_report_id FROM review_queue WHERE report_id = :t AND kind = 'grouping'"),
                          {"t": third.id}).scalar()
    assert other == first.id


def test_an_amendment_does_not_count_towards_layout_trust(db, settings, tmp_path):
    from careledger import review

    _users(db)
    a = _spec(28)
    b, _, _ = _amended(a)
    truths = {}
    _run(db, settings, _pdf(tmp_path, a, "l1"), ground_truth(a), truths)
    [amend] = _reports(db, _run(db, settings, _pdf(tmp_path, b, "l2"), ground_truth(b), truths))
    for x in _report_values(db, amend.id):
        if x.status == "needs_review":
            review.verify(db, x.id, 1, version=x.version)
    [amend] = [r for r in _reports(db, amend.document_id)]
    assert amend.trust_counted is False


def test_date_formats_do_not_split_a_report():
    assert split_pages([H, {**H, "collection_date": "01-02-2025"}]) == [[1, 2]]
    assert split_pages([H, {**H, "collection_date": "01 Feb 2025"}]) == [[1, 2]]
    no_name = {"lab_name": "Lab", "collection_date": "01/02/2025", "patient": {"name": ""}}
    assert split_pages([H, no_name]) == [[1], [2]]  # a missing name still starts a new report: a person is asked


def _unread(truth):
    return {**truth, "patient": {"name": ""}, "page_headers": {
        k: {**v, "patient": {"name": ""}} for k, v in (truth.get("page_headers") or {}).items()}}


def test_assigning_a_patient_links_a_resent_report(db, settings, tmp_path):
    from careledger import review

    _users(db)
    a = _spec(41)
    truths = {}
    first = _reports(db, _run(db, settings, _pdf(tmp_path, a, "first"), ground_truth(a), truths))[0]
    copy_doc = _run(db, settings, _pdf(tmp_path, _resent(a), "copy"), _unread(ground_truth(_resent(a))), truths)
    copy = _reports(db, copy_doc)[0]
    assert first.patient_id is not None and copy.patient_id is None and copy.resent_of is None
    review.assign_patient(db, copy.id, first.patient_id, 1)
    copy = _reports(db, copy_doc)[0]
    assert copy.resent_of == first.id
    assert {x.status for x in _report_values(db, copy.id)} == {"already_shown"}


def test_shown_again_values_of_an_unassigned_resend_reopen_whose_report(db, settings, tmp_path):
    from careledger import review

    _users(db)
    a = _spec(42)
    truths = {}
    first = _reports(db, _run(db, settings, _pdf(tmp_path, a, "first"), ground_truth(a), truths))[0]
    copy_doc = _run(db, settings, _pdf(tmp_path, _resent(a), "copy"), ground_truth(_resent(a)), truths)
    copy = _reports(db, copy_doc)[0]
    assert copy.resent_of == first.id
    with db.begin() as c:  # the copy's patient is not known (e.g. it was linked before the patient was cleared)
        c.execute(text("UPDATE reports SET patient_id = NULL WHERE id = :r"), {"r": copy.id})
    victim = _report_values(db, first.id)[0]
    review.reject(db, victim.id, 1, version=victim.version, reason="not_a_test_result")
    with db.connect() as c:
        open_patient = c.execute(text("SELECT count(*) FROM review_queue WHERE report_id = :r AND kind = 'patient' "
                                      "AND resolved_at IS NULL"), {"r": copy.id}).scalar()
    assert open_patient == 1


def test_headerless_photo_asks_same_report(db, settings, tmp_path):
    import dataclasses

    from careledger import review

    _users(db)
    a = _spec(43, n=12)
    p1, p2 = dataclasses.replace(a, rows=a.rows[:6]), dataclasses.replace(a, rows=a.rows[6:])
    truths = {}
    first = _reports(db, _run(db, settings, _pdf(tmp_path, p1, "p1h"), ground_truth(p1), truths))[0]
    bare = {**ground_truth(p2), "lab_name": "", "collection_date": "", "report_date": "", "patient": {"name": ""}}
    second = _reports(db, _run(db, settings, _pdf(tmp_path, p2, "p2h"), bare, truths))[0]
    item = _grouping_item(db)
    assert item.report_id == second.id and item.other_report_id == first.id
    review.answer_grouping(db, item.id, same=True, user_id=1)
    moved = [x for x in _report_values(db, first.id) if x.page_id in {v.page_id for v in _report_values(db, first.id)}]
    assert len(moved) == 12
    with db.connect() as c:
        rep = c.execute(text("SELECT collection_date, patient_id FROM reports WHERE id = :r"), {"r": first.id}).one()
    assert rep.collection_date is not None and rep.patient_id == first.patient_id
