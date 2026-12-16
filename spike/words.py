"""Spike: page images + words with pixel boxes from a text-layer PDF.

Rendering: pypdfium2. Words: pdfplumber. Both permissive licences (see docs/spikes/licences.md).
Coordinates are pixels on the rendered page image (origin top-left), so a crop drawn on the image
lands exactly on the word. pdfplumber reports PDF points (1/72 in) with origin top-left.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pdfplumber
import pypdfium2 as pdfium
from PIL import Image, ImageDraw


@dataclass
class Word:
    id: str
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    confidence: float | None = None


@dataclass
class PageWords:
    page_no: int
    width_px: int
    height_px: int
    image_path: str
    words: list[Word] = field(default_factory=list)


def _is_rotated(char: dict) -> bool:
    matrix = char.get("matrix") or (1, 0, 0, 1, 0, 0)
    return abs(matrix[1]) > 0.01 or abs(matrix[2]) > 0.01


def extract_pdf(pdf_path: str, out_dir: str, dpi: int = 200) -> list[PageWords]:
    scale = dpi / 72
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    stem = Path(pdf_path).stem
    pages: list[PageWords] = []
    doc = pdfium.PdfDocument(pdf_path)
    try:
        with pdfplumber.open(pdf_path) as plumb:
            for i, (pdfium_page, plumb_page) in enumerate(zip(doc, plumb.pages), start=1):
                image: Image.Image = pdfium_page.render(scale=scale).to_pil()
                image_path = out / f"{stem}_p{i}.png"
                image.save(image_path)
                # Drop rotated characters (diagonal watermarks such as "SYNTHETIC"/"COPY"); otherwise
                # pdfplumber merges a watermark letter into an adjacent value, e.g. "Y0.21".
                # pdfminer's `upright` flag is only False for 90-degree turns, so a 30-degree watermark
                # still reads as upright; check the text matrix's shear/rotation terms instead.
                upright = plumb_page.filter(lambda o: o.get("object_type") != "char" or not _is_rotated(o))
                raw = upright.extract_words(keep_blank_chars=False, use_text_flow=False)
                words = [
                    Word(
                        id=f"w{n}",
                        text=w["text"],
                        x0=round(w["x0"] * scale, 1),
                        y0=round(w["top"] * scale, 1),
                        x1=round(w["x1"] * scale, 1),
                        y1=round(w["bottom"] * scale, 1),
                    )
                    for n, w in enumerate(raw)
                ]
                pages.append(PageWords(i, image.width, image.height, str(image_path), words))
    finally:
        doc.close()
    return pages


def save_pages(pages: list[PageWords], path: str | Path) -> None:
    Path(path).write_text(json.dumps([asdict(p) for p in pages], ensure_ascii=False, indent=1), encoding="utf-8")


def load_pages(path: str | Path) -> list[PageWords]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [PageWords(**{**p, "words": [Word(**w) for w in p["words"]]}) for p in data]


def draw_overlay(page: PageWords, out_png: str) -> None:
    image = Image.open(page.image_path).convert("RGB")
    draw = ImageDraw.Draw(image)
    for w in page.words:
        draw.rectangle([w.x0, w.y0, w.x1, w.y1], outline=(220, 0, 0), width=1)
    image.save(out_png)
