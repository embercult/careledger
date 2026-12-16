"""Spike: OCR adapters (RapidOCR, PaddleOCR) returning the same PageWords shape as the PDF path,
plus a bake-off over the EkaCare sample images.

Findings so far (see docs/spikes):
- PaddleOCR 3.8 / paddlepaddle 3.3.1 on Windows CPU crashes inside oneDNN
  (`ConvertPirAttribute2RuntimeAttribute not support`) unless enable_mkldnn=False,
  and is then very slow (~290 s for one A4 page at 200 DPI on the first call).
- RapidOCR returns word-level boxes directly (`return_word_box=True`).
"""
from __future__ import annotations

import os
import sys
import time
from functools import lru_cache
from pathlib import Path

from PIL import Image

from spike.words import PageWords, Word, draw_overlay, save_pages

os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")


def _box(poly) -> tuple[float, float, float, float]:
    xs = [float(p[0]) for p in poly]
    ys = [float(p[1]) for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


def _page(image_path: str, items: list[tuple[str, float, object]]) -> PageWords:
    with Image.open(image_path) as im:
        width, height = im.size
    words: list[Word] = []
    for text, score, poly in items:
        text = text.strip()
        if not text:
            continue
        x0, y0, x1, y1 = _box(poly)
        x0, y0 = max(0.0, x0), max(0.0, y0)
        x1, y1 = min(float(width), x1), min(float(height), y1)
        if x1 <= x0 or y1 <= y0:
            continue
        words.append(Word(f"w{len(words)}", text, round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1),
                          None if score is None else round(float(score), 4)))
    return PageWords(1, width, height, image_path, words)


@lru_cache(maxsize=1)
def _rapid():
    from rapidocr import RapidOCR

    return RapidOCR()


def ocr_rapid(image_path: str) -> PageWords:
    result = _rapid()(image_path, return_word_box=True)
    items = [(text, score, poly) for line in (result.word_results or ()) for text, score, poly in line]
    return _page(image_path, items)


@lru_cache(maxsize=1)
def _paddle():
    from paddleocr import PaddleOCR

    return PaddleOCR(lang="en", use_doc_orientation_classify=False, use_doc_unwarping=False,
                     use_textline_orientation=False, enable_mkldnn=False)


def ocr_paddle(image_path: str) -> PageWords:
    r = _paddle().predict(image_path, return_word_box=True)[0]
    items: list[tuple[str, float, object]] = []
    for line_words, line_regions, score in zip(r["text_word"], r["text_word_region"], r["rec_scores"]):
        for text, region in zip(line_words, line_regions):
            items.append((text, score, region))  # Paddle scores lines, not words
    return _page(image_path, items)


def main() -> None:
    engines = {"rapidocr": ocr_rapid}
    if os.environ.get("RUN_PADDLE") == "1":
        engines["paddleocr"] = ocr_paddle
    images = sorted(Path("data/raw/eka").glob("*.png"))
    paddle_max = int(os.environ.get("PADDLE_MAX", "3"))  # ~5 min/page on CPU: compare on a few images only
    if not images:
        sys.exit("No images in data/raw/eka — run spike/fetch_eka.py first.")
    out_dir = Path("spike/out/eka_ocr")
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = ["| Image | Engine | Words | Seconds (CPU) | Mean confidence | Values read exactly (of 5, manual) |",
            "|---|---|---|---|---|---|"]
    for image in images:
        for name, fn in engines.items():
            if name == "paddleocr" and images.index(image) >= paddle_max:
                continue
            start = time.perf_counter()
            page = fn(str(image))
            secs = time.perf_counter() - start
            confs = [w.confidence for w in page.words if w.confidence is not None]
            save_pages([page], out_dir / f"{image.stem}_{name}.json")
            draw_overlay(page, str(out_dir / f"{image.stem}_{name}_overlay.png"))
            mean = sum(confs) / len(confs) if confs else 0
            rows.append(f"| {image.name} | {name} | {len(page.words)} | {secs:.1f} | {mean:.3f} | _ |")
            print(rows[-1], flush=True)
    report = Path(os.environ.get("BAKEOFF_OUT", "spike/out/ocr_bakeoff.md"))
    report.write_text(
        "# OCR bake-off on EkaCare lab-report images (spike)\n\n" + "\n".join(rows) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
