"""Spike: run read A on the synthetic pages and up to 3 PII-checked EkaCare images, measure grounding.

Stops at the first 429 (that call count is itself a quota finding). Every call is appended to
spike/out/gemini_calls.jsonl; the summary goes to spike/out/read_a_results.md.
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from dataclasses import asdict, dataclass, field
from pathlib import Path

import httpx
import httpx2
from google.genai import errors

from spike.grounding import check_row, estimate_skew, normalise_token, summarise
from spike.read_a import read_page
from spike.words import Word, load_pages

OUT = Path("spike/out")
MAX_EKA = 3
# google-genai 3.11 talks through httpx2 by default; its timeouts are not httpx subclasses.
TIMEOUTS = (httpx.TimeoutException, httpx2.TimeoutException)
RETRY_WAITS = (30, 90, 180)  # seconds between attempts after a 503 'high demand'


@dataclass
class RunSummary:
    stopped_on_429: bool = False
    calls_made: int = 0
    results: list[dict] = field(default_factory=list)


def _log(log_path: Path | None, entry: dict, model: str | None = None) -> None:
    if log_path:
        entry = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 "model": model or os.environ.get("GEMINI_MODEL", "?"), **entry}
        with log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def run_pages(pages: list[tuple[str, list[Word]]], client=None, model: str | None = None,
              log_path: Path | None = None, sleep=time.sleep) -> RunSummary:
    """429 stops the whole run (quota is gone); 503 is retried with backoff, then recorded and skipped."""
    summary = RunSummary()
    for image_path, words in pages:
        print(f"reading {Path(image_path).name}", flush=True)
        result, error = None, None
        for attempt in range(len(RETRY_WAITS) + 1):
            summary.calls_made += 1
            try:
                result = read_page(image_path, words, source_ok=True, client=client, model=model)
                break
            except errors.ClientError as exc:
                _log(log_path, {"image": image_path, "error": f"{exc.code}: {exc}"}, model)
                if exc.code == 429:
                    summary.stopped_on_429 = True
                    return summary
                error = str(exc)
                break
            except (errors.ServerError, *TIMEOUTS) as exc:
                kind = f"{exc.code}: {exc}" if isinstance(exc, errors.ServerError) else f"timeout: {exc}"
                _log(log_path, {"image": image_path, "attempt": attempt + 1, "error": kind}, model)
                print(f"  {Path(image_path).name} attempt {attempt + 1} failed: {kind}", flush=True)
                error = kind
                if attempt < len(RETRY_WAITS):
                    sleep(RETRY_WAITS[attempt])
        if result is None:
            summary.results.append({"image": image_path, "result": None, "error": error})
            continue
        _log(log_path, {"image": image_path, **{k: v for k, v in asdict(result).items() if k != "data"},
                        "rows": len((result.data or {}).get("rows", []))}, model)
        summary.results.append({"image": image_path, "result": result, "words": words})
    return summary


def _recall(rows: list[dict], truth: list[dict]) -> str:
    got = {normalise_token(r.get("value_raw", "")) for r in rows}
    hit = sum(1 for t in truth if normalise_token(t["value"]) in got)
    return f"{hit}/{len(truth)}"


def main() -> None:
    gt = json.loads(Path("spike/synth/ground_truth.json").read_text(encoding="utf-8"))
    pages: list[tuple[str, list[Word]]] = []
    truths: dict[str, list[dict]] = {}
    synth = () if os.environ.get("SKIP_SYNTH") else ("synth_basic", "synth_dense")
    for name in synth:
        page = load_pages(OUT / f"{name}_words.json")[0]
        pages.append((page.image_path, page.words))
        truths[page.image_path] = gt[f"{name}.pdf"]
    manifest_path = OUT / "eka_manifest.json"
    if manifest_path.exists():
        checked = [m for m in json.loads(manifest_path.read_text(encoding="utf-8")) if m.get("pii_checked")]
        for m in checked[:MAX_EKA]:
            stem = Path(m["file"]).stem
            page = load_pages(OUT / "eka_ocr" / f"{stem}_rapidocr.json")[0]
            pages.append((page.image_path, page.words))

    suffix = os.environ.get("RESULTS_SUFFIX", "")  # e.g. "_lite" when GEMINI_MODEL is overridden for a comparison run
    summary = run_pages(pages, log_path=OUT / "gemini_calls.jsonl")
    lines = [f"# Read A results (spike) — model {os.environ.get('GEMINI_MODEL', '?')}\n",
             "| Page | Complete JSON | finish_reason | Rows | Recall vs truth | Grounded | Value exact | Same row | "
             "Latency s | In tokens | Out tokens |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for item in summary.results:
        r = item["result"]
        if r is None:
            lines.append(f"| {Path(item['image']).name} | error | — | — | — | — | — | — | — | — | — |")
            continue
        rows = (r.data or {}).get("rows", [])
        words_by_id = {w.id: w for w in item["words"]}
        is_photo = item["image"] not in truths  # synthetic pages have a text layer: tilt is 0 by construction
        skew = estimate_skew(rows, words_by_id) if is_photo else 0.0
        s = summarise([check_row(row, words_by_id, skew=skew) for row in rows])
        truth = truths.get(item["image"])
        lines.append(
            f"| {Path(item['image']).name} | {r.ok} | {r.finish_reason} | {len(rows)} | "
            f"{_recall(rows, truth) if truth else 'n/a (hand-label)'} | {s['grounded_rate']} | {s['value_ok_rate']} | "
            f"{s['same_row_rate']} | {r.latency_s} | {r.input_tokens} | {r.output_tokens} |")
        (OUT / f"read_a_{Path(item['image']).stem}{suffix}.json").write_text(
            json.dumps(r.data, ensure_ascii=False, indent=1), encoding="utf-8")
    lines.append(f"\nCalls made: {summary.calls_made}. Stopped on 429: {summary.stopped_on_429}.")
    (OUT / f"read_a_results{suffix}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
