"""python -m careledger.eval [--slices A,B,C,G] [--n-a 24] [--n-b 12] [--faults 5] [--variance] [--flash-sample N]
python -m careledger.eval --models gemini:gemini-3.5-flash-lite,nim:qwen/qwen3.5-122b-a10b [--compare-n 10,6,8]

Slices: A known layouts, B new layouts, C real images, G grouping check. The gemini-3.8-flash comparison runs only
with --flash-sample (decision 039 already records why Flash-Lite was chosen).

Runs the evaluation against real Gemini (GEMINI_MODEL, default gemini-3.5-flash-lite) in throwaway databases on
the local Postgres, then writes eval/RESULTS.md and eval/values.csv. Never touches the dev database.

--models runs only the model comparison (decision 076): the same sample (known layouts, new layouts, real images)
read by each `provider:model`, written to eval/MODELS.md. Each provider reads its own key from .env.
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
from careledger.eval.faults import FAULT_NAMES, run_faults
from careledger.eval.grouping import render_grouping, run_grouping
from careledger.eval.report import render
from careledger.eval.run import IncompleteRun, run_slice
from careledger.generator.layouts import DEV_LAYOUTS, HELDOUT_LAYOUTS
from careledger.llm.providers import make_client, parse_spec
from careledger.settings import load_settings

OUT = Path("eval")
SLICES = {"A": "Known layouts", "B": "New layouts", "C": "Real images", "G": "Grouping check"}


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


def _client_factory(model: str):
    """A client factory for a model spec (`provider:model`; a bare id is Gemini)."""
    provider, name = parse_spec(model)
    return lambda engine, truths: make_client(engine, provider, name)


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m careledger.eval")
    ap.add_argument("--slices", default="A,B,C,G")
    ap.add_argument("--n-a", type=int, default=24)
    ap.add_argument("--n-b", type=int, default=12)
    ap.add_argument("--flash-sample", type=int, default=0, help="also run N pages on gemini-3.8-flash (off by default)")
    ap.add_argument("--faults", type=int, default=5)
    ap.add_argument("--variance", action="store_true", help="rerun 10 known-layout pages twice with the cache off")
    ap.add_argument("--models", default="", help="comma-separated provider:model specs: run only the model comparison")
    ap.add_argument("--compare-n", default="10,6,8", help="pages per model: known layouts, new layouts, real images")
    return ap


def compare_models(base, specs: list[str], n_known: int, n_new: int, n_real: int) -> str:
    """Decision 076: the same sample through each model. Writes eval/MODELS.md and returns its text."""
    from sqlalchemy import text as sql

    from careledger.eval.models import ModelRun, render_models

    secret = base.qr_secret
    sample = {SLICES["A"]: synthetic_cases(list(DEV_LAYOUTS), n_known, 101, secret, Path("var/eval/cases/A")),
              SLICES["B"]: synthetic_cases(list(HELDOUT_LAYOUTS), n_new, 202, secret, Path("var/eval/cases/B")),
              SLICES["C"]: eka_cases()[:n_real]}
    runs = []
    for i, spec in enumerate(specs):
        parse_spec(spec)  # fail fast on an unknown provider
        run = ModelRun(spec)
        for code, (name, cases) in zip("ABC", sample.items()):
            if not cases:
                continue
            url = _fresh_db(base.database_url, f"careledger_eval_model_{i}_{code.lower()}")
            engine = make_engine(url)
            settings = replace(base, database_url=url, data_dir=Path("var/eval/models") / f"{i}_{code}")
            try:
                run.slices[name] = run_slice(engine, settings, cases, client_factory=_client_factory(spec), slice_name=name)
            except IncompleteRun as exc:
                run.note = f"{name}: {exc}"
            finally:
                with engine.connect() as c:
                    failed, ok, ok_s = c.execute(sql(
                        "SELECT count(*) FILTER (WHERE outcome <> 'ok'), count(*) FILTER (WHERE outcome = 'ok' AND NOT "
                        "cache_hit), coalesce(sum(latency_s) FILTER (WHERE outcome = 'ok' AND NOT cache_hit), 0) "
                        "FROM llm_calls")).one()
                run.failed_calls += failed
                run.ok_calls += ok
                run.ok_latency_s += float(ok_s)
                engine.dispose()
            if run.note:
                break
        runs.append(run)
        print(f"{spec}: {'not completed: ' + run.note if run.note else 'done'}")
    md = render_models(runs, sample=f"{n_known} known-layout, {n_new} new-layout and {n_real} real pages, "
                                    f"{datetime.now(timezone.utc):%Y-%m-%d}")
    OUT.mkdir(exist_ok=True)
    (OUT / "MODELS.md").write_text(md, encoding="utf-8")
    return md


def main(argv: list[str] | None = None) -> None:
    args = parser().parse_args(argv)
    base = load_settings()
    if args.models:
        n_known, n_new, n_real = (int(x) for x in args.compare_n.split(","))
        print(compare_models(base, [m.strip() for m in args.models.split(",") if m.strip()], n_known, n_new, n_real))
        return
    model = os.environ.get("GEMINI_MODEL_EVAL") or "gemini-3.5-flash-lite"
    OUT.mkdir(exist_ok=True)
    results, notes = {}, []

    def slice_run(name, cases, mdl):
        url = _fresh_db(base.database_url, f"careledger_eval_{name.lower().replace(' ', '_').replace('-', '_')}")
        engine = make_engine(url)
        settings = replace(base, database_url=url, data_dir=Path("var/eval") / name.replace(" ", "_"))
        try:
            return run_slice(engine, settings, cases, client_factory=_client_factory(mdl), slice_name=name)
        except IncompleteRun as exc:
            notes.append(f"- Slice {name} not reported: {exc}")
            return None
        finally:
            engine.dispose()

    secret = base.qr_secret
    wanted = args.slices.split(",")
    codes = {}  # display name -> slice code, for results_name
    if "A" in wanted:
        results[SLICES["A"]] = slice_run("A", synthetic_cases(list(DEV_LAYOUTS), args.n_a, 101, secret,
                                                               Path("var/eval/cases/A")), model)
        codes[SLICES["A"]] = "A"
    if "B" in wanted:
        results[SLICES["B"]] = slice_run("B", synthetic_cases(list(HELDOUT_LAYOUTS), args.n_b, 202, secret,
                                                               Path("var/eval/cases/B")), model)
        codes[SLICES["B"]] = "B"
    if "C" in wanted:
        results[SLICES["C"]] = slice_run("C", eka_cases(), model)
        codes[SLICES["C"]] = "C"
        if results[SLICES["C"]]:
            for capture in ("digital", "photo"):
                part = [d for d in results[SLICES["C"]] if d.capture == capture]
                if part:
                    results[f"{SLICES['C']} ({capture})"] = part
    if args.flash_sample:
        half = args.flash_sample // 2
        sample = synthetic_cases(list(DEV_LAYOUTS), half, 101, secret, Path("var/eval/cases/A"))[:half] + eka_cases()[:half]
        results["Sample on gemini-3.8-flash"] = slice_run("flash sample", sample, "gemini-3.8-flash")
    variance_md = ""
    if args.variance:  # two uncached runs of the same known-layout pages (about 20 calls)
        from careledger.eval.variance import VARIANCE_PAGES, render_variance, run_variance

        pages = synthetic_cases(list(DEV_LAYOUTS), VARIANCE_PAGES, 101, secret, Path("var/eval/cases/A"))
        n = iter(range(2))

        def fresh():
            url = _fresh_db(base.database_url, f"careledger_eval_variance_{next(n)}")
            return make_engine(url), replace(base, database_url=url, data_dir=Path("var/eval/variance"))

        try:
            variance_md = render_variance(run_variance(fresh, pages, factories=[_client_factory(model), _client_factory(model)]))
        except IncompleteRun as exc:
            notes.append(f"- Variance check not reported: {exc}")
    stem = results_name(wanted, [codes[k] for k, v in results.items() if v and k in codes])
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
        lines = ["", "## Fault injection (ground-truth model read, no quota)", "",
                 "Errors planted on a trusted layout. Caught: it went to review. Escaped: auto-checked with the wrong "
                 "value (an escaped fault). No effect: auto-checked, still right. Not tested: the layout was not "
                 "trusted.", "",
                 "| Fault | Planted | Caught | Escaped | No effect | Not tested |",
                 "|---|---|---|---|---|---|"]
        for kind in sorted({f.kind for f in faults}):
            ks = [f for f in faults if f.kind == kind]
            lines.append(f"| {FAULT_NAMES.get(kind, kind)} | {len(ks)} | {sum(f.outcome == 'caught' for f in ks)} | "
                         f"{sum(f.outcome == 'escaped' for f in ks)} | {sum(f.outcome == 'no_effect' for f in ks)} | "
                         f"{sum(f.outcome == 'not_tested' for f in ks)} |")
        lines += ["", "Every escaped fault:", ""]
        esc = [f for f in faults if f.outcome == "escaped"]
        lines += [f"- {FAULT_NAMES.get(f.kind, f.kind)}: {f.lab_test_key} printed {f.printed} → planted {f.injected}; gates "
                  f"{', '.join(k + '=' + str(v) for k, v in f.gates.items())}" for f in esc] or ["None."]
        faults_md = "\n".join(lines) + "\n"
        with (OUT / ("faults.partial.csv" if partial else "faults.csv")).open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["kind", "report", "lab_test_key", "printed", "injected", "outcome"])
            w.writeheader()
            for f in faults:
                w.writerow({k: v for k, v in asdict(f).items() if k != "gates"})
    reported = {k: v for k, v in results.items() if v}
    meta = {"model": f"{model} (model read); simulated caregiver; {datetime.now(timezone.utc):%Y-%m-%d}",
            "labels": "known and new layouts from the generator; real images labelled by an AI (Claude), not a person, "
                      "blind to the system's output (decision 058)"}
    limits = ["", "## Stated limitations", "",
              "- Synthetic PDFs have perfect text layers; real lab PDFs are messier.",
              "- New layouts are 3 layouts, written by a separate agent after the table read was frozen.",
              "- Real images are few (single labeller) and their labelled truth is AI-made: shared blind spots would hide errors.",
              "- Real-image collection dates were added later by a second blind AI labeller: 22 of 31 images print one; 9 (blanked or not printed) are left out of the date check. Where only a registration, received or result-column date was printed (6 images), that date was used.",
              "- The simulated caregiver always fixes what it is shown; real caregivers make mistakes (not measured).",
              "- Photos never auto-check by design, so real images measure model read accuracy and review load, not auto-checking.",
              "- Where nothing auto-checks, a zero means nothing slipped past review (the first run found one way it did: decision 061); the model's own accuracy is its own table.",
              "- Gemini calls count failed attempts too; a run during a 503 outage shows more calls.",
              "- One run per slice; the variance check (when run) reruns 10 known-layout pages twice with the cache off.",
              "- After the parser freeze, grounding and extraction changed once (decision 061, unit shown on photos) in response to the first run of B and C; the published B and C numbers are from a rerun on the same documents. Table read was not changed.",
              "- Real-image labels record one line per test (conventional units, the current column of cumulative tables); the model's S.I. lines and older columns are real rows, counted as extras in precision and rejected as repeated rows in review.",
              "- Fault injection edits the stored words of text-layer PDFs; the page image is not changed, so the pixel read (decision 062, amended in step 10) sees the original. Real faults in a page's pixels as well as its text would not be caught this way."]
    md = render(reported, meta, extra=variance_md + grouping_md + faults_md + "\n".join(limits + ([""] + notes if notes else [])) + "\n")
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
