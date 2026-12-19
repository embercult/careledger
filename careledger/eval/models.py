"""The model comparison (decision 076): the same sample of pages read by each model, one row per model.

Every model goes through the same pipeline, gates and simulated caregiver, so the rows differ only in the model read.
A model that could not finish (quota, key, outage) keeps its row, marked "not completed" with the reason.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from careledger.eval.metrics import DocOutcome, f1, summarise


@dataclass
class ModelRun:
    spec: str  # provider:model
    slices: dict[str, list[DocOutcome]] = field(default_factory=dict)
    failed_calls: int = 0  # calls that did not return a usable answer (rate limited, busy, timeout, bad JSON...)
    note: str = ""  # why it did not finish, if it did not


def _pct(x: float | None) -> str:
    return "—" if x is None else f"{100 * x:.0f} %"


def render_models(runs: list[ModelRun], sample: str = "") -> str:
    lines = ["# Model comparison", "",
             "The same pages read by each model, through the same grounding, gates and simulated caregiver "
             "(`python -m careledger.eval --models ...`). Only the model read differs." + (f" Sample: {sample}." if sample else ""),
             "",
             "| Model | Pages | Silent errors | Wrong after review | Precision | Recall | F1 | Review rate | "
             "Auto-check share | Calls | Seconds per call | Failed calls |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    notes = []
    for run in runs:
        docs = [d for ds in run.slices.values() for d in ds]
        if run.note or not docs:
            lines.append(f"| {run.spec} | {len(docs)} | not completed | | | | | | | | | {run.failed_calls} |")
            notes.append(f"- {run.spec}: not completed: {run.note or 'no pages read'}")
            continue
        s = summarise(docs)
        silent = f"{s['auto_critical']} of {s['auto_checked']}" if s["auto_checked"] else "nothing auto-checked"
        per_call = f"{s['latency_s'] / s['llm_calls']:.1f} s" if s["llm_calls"] else "—"
        lines.append(f"| {run.spec} | {len(docs)} | {silent} | {s['reviewed_critical']} of {s['reviewed_shown']} | "
                     f"{_pct(s['precision'])} | {_pct(s['recall'])} | {_pct(f1(s['precision'], s['recall']))} | "
                     f"{_pct(s['review_rate'])} | {_pct(s['auto_share'])} | {s['llm_calls']} | {per_call} | "
                     f"{run.failed_calls} |")
    lines += ["", "Silent errors: wrong auto-checked values (no person looked). Wrong after review: wrong values a "
              "caregiver verified, which the simulated caregiver never does, so a non-zero means a gate let a wrong "
              "value through as matching the page. Precision, recall and F1 are the model read alone, before any "
              "gate. Seconds per call counts only calls that answered. Failed calls includes retried ones.", "",
              "## Per slice (F1 · review rate)", "",
              "| Model | " + " | ".join(sorted({n for r in runs for n in r.slices})) + " |",
              "|---|" + "---|" * len({n for r in runs for n in r.slices})]
    names = sorted({n for r in runs for n in r.slices})
    for run in runs:
        cells = []
        for n in names:
            docs = run.slices.get(n)
            if not docs:
                cells.append("—")
                continue
            s = summarise(docs)
            cells.append(f"{_pct(f1(s['precision'], s['recall']))} · {_pct(s['review_rate'])}")
        lines.append(f"| {run.spec} | " + " | ".join(cells) + " |")
    if notes:
        lines += ["", "## Not completed", ""] + notes
    return "\n".join(lines) + "\n"
