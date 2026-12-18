"""python -m careledger.eval [--slices A,B,C] [--n-a 24] [--n-b 12] [--flash-sample 20] [--faults 5]

Runs the evaluation against real Gemini (GEMINI_MODEL, default gemini-3.5-flash-lite) in throwaway databases on
the local Postgres, then writes eval/RESULTS.md and eval/values.csv. Never touches the dev database.
"""
from __future__ import annotations

import argparse
import csv
import os
from dataclasses import asdict, replace
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from careledger.db import make_engine, migrate
from careledger.eval.cases import eka_cases, synthetic_cases
from careledger.eval.faults import run_faults
from careledger.eval.grouping import render_grouping, run_grouping
from careledger.eval.report import render
from careledger.eval.run import IncompleteRun, run_slice
from careledger.generator.layouts import DEV_LAYOUTS, HELDOUT_LAYOUTS
from careledger.llm.gemini import GeminiClient
from careledger.settings import load_settings

OUT = Path("eval")


def _fresh_db(base_url: str, name: str) -> str:
    admin = create_engine(make_url(base_url).set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))
        c.execute(text(f"CREATE DATABASE {name}"))
    admin.dispose()
    url = make_url(base_url).set(database=name).render_as_string(hide_password=False)
    migrate(url)
    return url


def results_name(wanted: list[str], reported: list[str]) -> str:
    """A run missing any slice that needs Gemini (quota, outage) never overwrites the published results: it goes to
    RESULTS.partial.md instead. The 3.8 Flash sample is optional and does not count."""
    needed = [x for x in wanted if x in ("A", "B", "C")]
    return "RESULTS.md" if all(x in reported for x in needed) else "RESULTS.partial.md"


def _gemini(model: str):
    key = os.environ["GEMINI_API_KEY"]
    return lambda engine, truths: GeminiClient(engine, model=model, api_key=key)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--slices", default="A,B,C,G")
    ap.add_argument("--n-a", type=int, default=24)
    ap.add_argument("--n-b", type=int, default=12)
    ap.add_argument("--flash-sample", type=int, default=20)
    ap.add_argument("--faults", type=int, default=5)
    args = ap.parse_args(argv)
    base = load_settings()
    model = os.environ.get("GEMINI_MODEL_EVAL") or "gemini-3.5-flash-lite"
    OUT.mkdir(exist_ok=True)
    results, notes = {}, []

    def slice_run(name, cases, mdl):
        url = _fresh_db(base.database_url, f"careledger_eval_{name.lower().replace(' ', '_').replace('-', '_')}")
        engine = make_engine(url)
        settings = replace(base, database_url=url, data_dir=Path("var/eval") / name.replace(" ", "_"))
        try:
            return run_slice(engine, settings, cases, client_factory=_gemini(mdl), slice_name=name)
        except IncompleteRun as exc:
            notes.append(f"- Slice {name} not reported: {exc}")
            return None
        finally:
            engine.dispose()

    secret = base.qr_secret
    wanted = args.slices.split(",")
    if "A" in wanted:
        results["A"] = slice_run("A", synthetic_cases(list(DEV_LAYOUTS), args.n_a, 101, secret, Path("var/eval/cases/A")), model)
    if "B" in wanted:
        results["B"] = slice_run("B", synthetic_cases(list(HELDOUT_LAYOUTS), args.n_b, 202, secret, Path("var/eval/cases/B")), model)
    if "C" in wanted:
        c_cases = eka_cases()
        results["C"] = slice_run("C", c_cases, model)
        if results["C"]:
            for capture in ("digital", "photo"):
                part = [d for d in results["C"] if d.capture == capture]
                if part:
                    results[f"C ({capture})"] = part
    if args.flash_sample:
        half = args.flash_sample // 2
        sample = synthetic_cases(list(DEV_LAYOUTS), half, 101, secret, Path("var/eval/cases/A"))[:half] + eka_cases()[:half]
        results["Sample on gemini-3.8-flash"] = slice_run("flash sample", sample, "gemini-3.8-flash")
    stem = results_name(wanted, [k for k, v in results.items() if v])
    partial = stem != "RESULTS.md"
    grouping_md = ""
    if "G" in wanted:  # step 5 grouping check: ground-truth model read, no quota
        url = _fresh_db(base.database_url, "careledger_eval_grouping")
        engine = make_engine(url)
        grouping_md = render_grouping(run_grouping(engine, replace(base, database_url=url,
                                                                   data_dir=Path("var/eval/grouping")),
                                                   n_per_case=5, seed=9))
        engine.dispose()
    faults_md = ""
    if args.faults:
        url = _fresh_db(base.database_url, "careledger_eval_faults")
        engine = make_engine(url)
        settings = replace(base, database_url=url, data_dir=Path("var/eval/faults"))
        faults = run_faults(engine, settings, n_per_kind=args.faults, seed=7)
        engine.dispose()
        lines = ["", "## Fault injection (ground-truth model read, no quota)", "", "| Fault | Injected | Caught | Escaped | Harmless | Not tested |",
                 "|---|---|---|---|---|---|"]
        for kind in sorted({f.kind for f in faults}):
            ks = [f for f in faults if f.kind == kind]
            lines.append(f"| {kind} | {len(ks)} | {sum(f.outcome == 'caught' for f in ks)} | "
                         f"{sum(f.outcome == 'escaped' for f in ks)} | {sum(f.outcome == 'harmless' for f in ks)} | "
                         f"{sum(f.outcome == 'not_tested' for f in ks)} |")
        lines += ["", "Every escaped fault:", ""]
        esc = [f for f in faults if f.outcome == "escaped"]
        lines += [f"- {f.kind}: {f.lab_test_key} printed {f.printed} → injected {f.injected}; gates "
                  f"{', '.join(k + '=' + str(v) for k, v in f.gates.items())}" for f in esc] or ["None."]
        faults_md = "\n".join(lines) + "\n"
        with (OUT / ("faults.partial.csv" if partial else "faults.csv")).open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["kind", "report", "lab_test_key", "printed", "injected", "outcome"])
            w.writeheader()
            for f in faults:
                w.writerow({k: v for k, v in asdict(f).items() if k != "gates"})
    reported = {k: v for k, v in results.items() if v}
    meta = {"model": f"{model} (model read); simulated caregiver; {datetime.now(timezone.utc):%Y-%m-%d}",
            "labels": "slices A/B synthetic ground truth; slice C labelled by an AI (Claude), not a person (decision 058)"}
    limits = ["", "## Stated limitations", "",
              "- Synthetic PDFs have perfect text layers; real lab PDFs are messier.",
              "- Slice B has 3 held-out layouts, written by a separate agent after the parser was frozen.",
              "- Slice C is small (single labeller) and its labels are AI-made: shared blind spots would hide errors.",
              "- The simulated caregiver always fixes what it is shown; real caregivers make mistakes (not measured).",
              "- Photos never auto-check by design, so slice C measures extraction and review load, not auto-check.",
              "- Where nothing auto-checks (B, C), a zero means nothing slipped past review (the first run found one way it did: decision 061); the model's own accuracy is the extraction table.",
              "- Gemini calls count failed attempts too; a run during a 503 outage shows more calls.",
              "- One run per slice: run-to-run variance of the model is not measured.",
              "- After the parser freeze, grounding and extraction changed once (decision 061, unit shown on photos) in response to the first run of B and C; the published B and C numbers are from a rerun on the same documents. Table read was not changed.",
              "- Slice C labels record one line per test (conventional units, the current column of cumulative tables); the model's S.I. lines and older columns are real rows, counted as extras in precision and rejected as duplicates in review.",
              "- Fault injection edits the stored words of text-layer PDFs. A fault both reads share is caught only if it breaks plausibility, a flag or the printed range (decision 062)."]
    md = render(reported, meta, extra=grouping_md + faults_md + "\n".join(limits + ([""] + notes if notes else [])) + "\n")
    (OUT / stem).write_text(md, encoding="utf-8")
    if partial:
        print(f"incomplete run: wrote {OUT / stem}; the published RESULTS.md is unchanged")
    with (OUT / ("values.partial.csv" if partial else "values.csv")).open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["slice", "document", "capture", "routed", "final", "matched", "value_ok", "shown", "critical", "table_read", "image", "detail"])
        for name, docs in reported.items():
            if name.startswith("C ("):
                continue
            for d in docs:
                for f in d.report_values:
                    w.writerow([name, d.doc_id, d.capture, f.routed_status, f.final_status, f.matched, f.value_ok, f.shown,
                                f.critical, f.table_read, f.image_page, f.detail])
    print(md)


if __name__ == "__main__":
    main()
