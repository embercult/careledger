"""Per-document trace (design §2 goal 9): every step attempt, every Gemini call, every value's gates."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.engine import Engine

from careledger import schema

STEP_ORDER = {"pages": 0, "words": 1, "extract": 2, "route": 3}


class NotFound(Exception):
    pass


def _iso(ts):
    return ts.isoformat() if ts else None


def document_trace(engine: Engine, document_id) -> dict:
    d, s, a, c_, f, r = (schema.documents, schema.steps, schema.step_attempts, schema.llm_calls, schema.report_values,
                         schema.reports)
    with engine.connect() as c:
        doc = c.execute(select(d).where(d.c.id == document_id)).first()
        if doc is None:
            raise NotFound(str(document_id))
        steps = []
        for st in sorted(c.execute(select(s).where(s.c.document_id == document_id)),
                         key=lambda x: (STEP_ORDER.get(x.step, 9), x.id)):
            attempts = c.execute(select(a).where(a.c.step_id == st.id).order_by(a.c.id)).all()
            steps.append({"step": st.step, "status": st.status, "attempts": st.attempts, "deferrals": st.deferrals,
                          "last_error": st.last_error, "output": st.output_ref, "run_after": _iso(st.run_after),
                          "attempts_detail": [{"attempt": x.attempt, "started_at": _iso(x.started_at),
                                               "ended_at": _iso(x.ended_at), "outcome": x.outcome, "error": x.error,
                                               "worker": x.worker} for x in attempts]})
        calls = [{"page_no": x.page_no, "model": x.model, "cache_hit": x.cache_hit, "latency_s": x.latency_s,
                  "input_tokens": x.input_tokens, "output_tokens": x.output_tokens, "outcome": x.outcome,
                  "error": x.error, "ts": _iso(x.ts)}
                 for x in c.execute(select(c_).where(c_.c.document_id == document_id).order_by(c_.c.id))]
        report_values = [{"id": str(x.id), "label": x.label_text or x.label_raw, "value": x.value_raw,
                  "unit": x.unit_text or x.unit_raw, "status": x.status, "gates": x.gates}
                 for x in c.execute(select(f).join(r, f.c.report_id == r.c.id)
                                    .where(r.c.document_id == document_id).order_by(f.c.page_id, f.c.row_index))]
    return {"document": {"id": str(doc.id), "status": doc.status, "source": doc.source,
                         "received_at": _iso(doc.received_at)},
            "steps": steps, "llm_calls": calls, "report_values": report_values}
