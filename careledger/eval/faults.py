"""Fault injection (design §9, secondary): corrupt a report on a trusted layout and see whether the gates catch it.

Kinds:
- model_read_only: model read reports a different number than the page shows (words intact).
- word_digit: one digit of a value word is changed in the stored words (an OCR-style misread both reads share).
- word_decimal: the decimal point of a value word moves one place.
- both_reads_shift: the value words of two adjacent rows are swapped, so both reads take the neighbour's value.
'caught' = the faulted value went to review (or never became a value); 'escaped' = auto-checked with the wrong
value; 'no_effect' = auto-checked and still correct (the fault did not change the value); 'not_tested' = the layout was not
trusted when the fault arrived. Every escape is published. Fault reports are not reviewed here: a person correcting a
caught fault would (rightly) revoke the layout's trust, and then the next fault would test nothing.
"""
from __future__ import annotations

import copy
import random
import re
import uuid
from dataclasses import dataclass

from sqlalchemy import select, text

from careledger import schema
from careledger.devseed import GroundTruthClient, value_word
from careledger.eval.cases import synthetic_cases
from careledger.eval.metrics import same_value
from careledger.eval.review_sim import choose_patient, review_report
from careledger.intake import ingest
from careledger.pipeline.extract import handle_extract
from careledger.pipeline.pages import handle_pages
from careledger.pipeline.words import handle_words
from careledger.route import handle_route
from careledger.runner.queue import claim
from careledger.runner.worker import run_once
from careledger.sources.guard import SourceGuard
from careledger.users import seed_users

FAULT_KINDS = ("model_read_only", "word_digit", "word_decimal", "both_reads_shift")
FAULT_NAMES = {  # what RESULTS.md and the video say; the code keeps the short keys
    "model_read_only": "Model misreads a number (the page is right)",
    "word_digit": "Page text has a wrong digit",
    "word_decimal": "Page text has a moved decimal point",
    "both_reads_shift": "Two rows' numbers swapped in the page text",
}


@dataclass
class FaultResult:
    kind: str
    report: str
    lab_test_key: str
    printed: str
    injected: str
    outcome: str
    gates: dict


def classify(*, routed: str | None, value_ok: bool, trusted: bool = True) -> str:
    if not trusted:
        return "not_tested"  # the layout was not trusted, so review was certain whatever the gates saw
    if routed == "auto_checked":
        return "no_effect" if value_ok else "escaped"
    return "caught"


def _corrupt_digit(s: str, rng: random.Random) -> str:
    idx = [i for i, ch in enumerate(s) if ch.isdigit()]
    i = rng.choice(idx)
    return s[:i] + str((int(s[i]) + rng.randint(1, 8)) % 10) + s[i + 1:]


def _move_decimal(s: str) -> str:
    if "." in s:
        a, b = s.split(".")
        return (a + b[:1] + "." + b[1:]) if len(b) > 1 else (a[:-1] + "." + a[-1] + b) if len(a) > 1 else a + b + "0"
    plain = s.replace(",", "")
    return plain[:-1] + "." + plain[-1] if len(plain) > 1 else plain + "0"


def _run_step(engine, step, fn):
    c = claim(engine, "faults")
    assert c is not None and c.step == step, (step, c)
    fn(engine, c)
    from careledger.runner.queue import complete

    complete(engine, c)


def run_faults(engine, settings, *, n_per_kind: int = 5, seed: int = 0) -> list[FaultResult]:
    rng = random.Random(seed)
    seed_users(engine, "eval")
    with engine.begin() as c:
        c.execute(text("INSERT INTO users (name, password_hash) VALUES ('Evaluator', 'x') ON CONFLICT DO NOTHING"))
        user_id = c.execute(text("SELECT id FROM users WHERE name = 'Evaluator'")).scalar_one()
    guard = SourceGuard(settings.qr_secret, {})
    truths: dict = {}
    client = GroundTruthClient(engine, truths)
    handlers = {"pages": lambda e, cl: handle_pages(e, cl, data_dir=settings.data_dir),
                "words": lambda e, cl: handle_words(e, cl, data_dir=settings.data_dir),
                "extract": lambda e, cl: handle_extract(e, cl, data_dir=settings.data_dir, client_factory=lambda _e: client),
                "route": lambda e, cl: handle_route(e, cl)}

    def ingest_case(case):
        res = ingest(engine, settings, guard, data=case.data, filename=case.name, mime=case.mime, channel="eval",
                     channel_message_id=None, family_phone=None, user_id=None)
        truths[res.document_id] = case.truth
        return res.document_id

    # 1. earn trust: three clean basic reports, reviewed
    for case in synthetic_cases(["basic"], n=3, seed=seed, secret=settings.qr_secret, out_dir=settings.data_dir / "faults"):
        doc = ingest_case(case)
        while run_once(engine, "faults", handlers=handlers):
            pass
        rid = _report(engine, doc)
        choose_patient(engine, rid, 1, user_id)
        review_report(engine, rid, case.truth_rows, 1, user_id)

    results = []
    cases = synthetic_cases(["basic"], n=n_per_kind * len(FAULT_KINDS), seed=seed + 1, secret=settings.qr_secret,
                            out_dir=settings.data_dir / "faults")
    for i, case in enumerate(cases):
        kind = FAULT_KINDS[i % len(FAULT_KINDS)]
        doc = ingest_case(case)
        _run_step(engine, "pages", handlers["pages"])
        _run_step(engine, "words", handlers["words"])
        truth = copy.deepcopy(case.truth)
        truths[doc] = truth
        rows = [r for r in truth["rows"] if r["page_no"] == 1 and re.search(r"[0-9]", r["value_text"])]
        target = rng.choice(rows[:-1] if kind == "both_reads_shift" else rows)
        printed = target["value_text"]
        if kind == "model_read_only":
            injected = _corrupt_digit(printed, rng)
            client_override = (target["lab_test_key"], injected)
        else:
            client_override = None
            if kind == "both_reads_shift":
                other = rows[rows.index(target) + 1]
                injected = other["value_text"]
                _swap_words(engine, doc, target["label"], printed, other["label"], injected)
                target["value_text"], other["value_text"] = injected, printed
            else:
                injected = _corrupt_digit(printed, rng) if kind == "word_digit" else _move_decimal(printed)
                _set_word(engine, doc, target["label"], printed, injected)
                target["value_text"] = injected
        fault_client = _OverrideClient(client, client_override)
        c = claim(engine, "faults")
        handle_extract(engine, c, data_dir=settings.data_dir, client_factory=lambda _e: fault_client)
        from careledger.runner.queue import complete

        complete(engine, c)
        _run_step(engine, "route", handlers["route"])
        rid = _report(engine, doc)
        choose_patient(engine, rid, 1, user_id)
        with engine.connect() as conn:
            report_value = conn.execute(select(schema.report_values).where(schema.report_values.c.report_id == rid,
                                                           schema.report_values.c.lab_test_key == target["lab_test_key"])).first()
        value_ok = report_value is not None and same_value(report_value.value_raw, printed)
        gates = {k: v.get("result") for k, v in (report_value.gates or {}).items()
                 if isinstance(v, dict) and "result" in v} if report_value else {}
        results.append(FaultResult(kind, case.name, target["lab_test_key"], printed, injected,
                                   classify(routed=report_value.status if report_value else None, value_ok=value_ok,
                                            trusted=_layout_trusted(engine, rid)), gates))
    return results


class _OverrideClient:
    def __init__(self, inner, override):
        self.inner, self.override = inner, override

    def generate_json(self, **kw):
        answer = self.inner.generate_json(**kw)
        if self.override:
            key, value = self.override
            for row in answer["rows"]:
                if _key_of(row["label_raw"]) == key:
                    row["value_raw"] = value
        return answer


def _key_of(label: str) -> str | None:
    from careledger.data import load_lab_tests

    for a in load_lab_tests():
        if label in a.aliases or label == a.display_name:
            return a.key
    return None


def _layout_trusted(engine, report_id) -> bool:
    with engine.connect() as c:
        gates = c.execute(select(schema.report_values.c.gates).where(schema.report_values.c.report_id == report_id)).scalars().all()
    return any((g or {}).get("layout_trusted", {}).get("result") == "pass" for g in gates)


def _report(engine, document_id) -> uuid.UUID:
    with engine.connect() as c:
        return c.execute(select(schema.reports.c.id).where(schema.reports.c.document_id == document_id)).scalar_one()


def _page_words(engine, document_id):
    with engine.connect() as c:
        pid = c.execute(select(schema.pages.c.id).where(schema.pages.c.document_id == document_id,
                                                       schema.pages.c.page_no == 1)).scalar_one()
        return pid, c.execute(select(schema.words).where(schema.words.c.page_id == pid)).all()


def _set_word(engine, document_id, label: str, old: str, new: str) -> None:
    pid, words = _page_words(engine, document_id)
    w = value_word(words, label, old, set())
    with engine.begin() as c:
        c.execute(text("UPDATE words SET text = :t, norm_text = :t WHERE id = :id"), {"t": new, "id": w.id})


def _swap_words(engine, document_id, label_a: str, a: str, label_b: str, b: str) -> None:
    pid, words = _page_words(engine, document_id)
    wa = value_word(words, label_a, a, set())
    wb = value_word(words, label_b, b, {wa.word_id})
    with engine.begin() as c:
        c.execute(text("UPDATE words SET text = :t, norm_text = :t WHERE id = :id"), {"t": b, "id": wa.id})
        c.execute(text("UPDATE words SET text = :t, norm_text = :t WHERE id = :id"), {"t": a, "id": wb.id})
