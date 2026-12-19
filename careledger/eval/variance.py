"""The variance check (step 10): would you get the same numbers tomorrow? A fixed set of known-layout pages is read
twice, each run in a fresh database so no cached answer is reused, and the values the model read are compared.
It costs about 20 free-tier calls for 10 pages, instead of rerunning every slice."""
from __future__ import annotations

from collections import Counter

from sqlalchemy import select

from careledger import schema
from careledger.eval.metrics import norm_label
from careledger.eval.run import _drain
from careledger.grounding import normalise_token
from careledger.intake import ingest
from careledger.pipeline.extract import handle_extract
from careledger.pipeline.pages import handle_pages
from careledger.pipeline.words import handle_words
from careledger.route import handle_route
from careledger.sources.guard import SourceGuard
from careledger.sources.manifest import load_manifest

VARIANCE_PAGES = 10


def read_once(engine, settings, cases, client_factory) -> dict[str, list[tuple]]:
    """Each case's values as the model read them: (test name, value, unit), before any gate or review."""
    guard = SourceGuard(settings.qr_secret, load_manifest())
    truths: dict = {}
    client = None
    handlers = {"pages": lambda e, cl: handle_pages(e, cl, data_dir=settings.data_dir),
                "words": lambda e, cl: handle_words(e, cl, data_dir=settings.data_dir),
                "extract": lambda e, cl: handle_extract(e, cl, data_dir=settings.data_dir, client_factory=lambda _e: client),
                "route": lambda e, cl: handle_route(e, cl)}
    out = {}
    for case in cases:
        res = ingest(engine, settings, guard, data=case.data, filename=case.name, mime=case.mime, channel="eval",
                     channel_message_id=None, family_phone=None, user_id=None)
        truths[res.document_id] = case.truth
        client = client_factory(engine, truths)
        _drain(engine, handlers)
        with engine.connect() as c:
            rows = c.execute(select(schema.report_values.c.label_raw, schema.report_values.c.value_raw,
                                    schema.report_values.c.unit_raw)
                             .join(schema.reports, schema.reports.c.id == schema.report_values.c.report_id)
                             .where(schema.reports.c.document_id == res.document_id,
                                    schema.report_values.c.replaces.is_(None))).all()
        out[case.name] = [(norm_label(r.label_raw), normalise_token(r.value_raw or ""), norm_label(r.unit_raw))
                          for r in rows]
    return out


def compare(a: dict[str, list[tuple]], b: dict[str, list[tuple]]) -> dict:
    """Values read in one run but not, identically, in the other (per page, as a multiset)."""
    changed = values = 0
    for name in a:
        ca, cb = Counter(a[name]), Counter(b.get(name, []))
        values += len(a[name])
        changed += max(sum((ca - cb).values()), sum((cb - ca).values()))
    return {"pages": len(a), "values": values, "changed": changed}


def run_variance(fresh, cases, *, factories) -> dict:
    """`fresh()` -> (engine, settings) on an empty database; `factories`: the model-read client for each of two runs."""
    runs = []
    for factory in factories:
        engine, settings = fresh()
        runs.append(read_once(engine, settings, cases, factory))
    return compare(runs[0], runs[1])


def render_variance(v: dict) -> str:
    return ("\n## Variance check\n\n"
            f"The same {v['pages']} known-layout pages were read twice, each run in a fresh database so no cached "
            f"answer was reused: {v['changed']} of {v['values']} values changed between two runs.\n")
