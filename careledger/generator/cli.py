"""python -m careledger.generator.cli --n 10 --seed 1 --out var/synthetic [--layout basic|dense]"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

from careledger.data import load_lab_tests
from careledger.generator import PATIENTS, ground_truth, make_report
from careledger.generator.layouts import LAYOUTS
from careledger.generator.render import render_pdf


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", type=Path, default=Path("var/synthetic"))
    ap.add_argument("--layout", choices=sorted(LAYOUTS), default=None, help="default: alternate layouts")
    args = ap.parse_args(argv)

    from playwright.sync_api import sync_playwright

    from careledger.settings import load_settings

    secret = load_settings().qr_secret
    rng, lab_tests = random.Random(args.seed), load_lab_tests()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for i in range(args.n):
            layout = args.layout or sorted(LAYOUTS)[i % len(LAYOUTS)]
            spec = make_report(rng, lab_tests, layout, PATIENTS[i % len(PATIENTS)])
            render_pdf(spec, args.out / f"{spec.report_id}.pdf", secret, browser=browser)
            (args.out / f"{spec.report_id}.json").write_text(
                json.dumps(ground_truth(spec), ensure_ascii=False, indent=1), encoding="utf-8")
            print(spec.report_id, layout, len(spec.rows), "rows")
        browser.close()


if __name__ == "__main__":
    main()
