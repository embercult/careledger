"""RapidOCR (decision 036) with per-word line angles. One engine per process."""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np
from PIL import Image

from careledger.words import Word


@lru_cache(maxsize=1)
def _engine():
    from rapidocr import RapidOCR

    return RapidOCR()


def _angle(poly) -> float:
    """Degrees of a polygon's top edge (points tl, tr, br, bl); negative = rising to the right."""
    (x0, y0), (x1, y1) = poly[0], poly[1]
    return math.degrees(math.atan2(float(y1) - float(y0), float(x1) - float(x0))) if x1 != x0 else 0.0


def ocr_words(image: Image.Image) -> list[Word]:
    result = _engine()(np.asarray(image.convert("RGB")), return_word_box=True)
    line_polys = list(result.boxes) if result.boxes is not None else []
    out: list[Word] = []
    for i, line in enumerate(result.word_results or ()):
        angle = _angle(line_polys[i]) if i < len(line_polys) else 0.0
        for text, score, poly in line:
            text = (text or "").strip()
            if not text:
                continue
            xs, ys = [float(p[0]) for p in poly], [float(p[1]) for p in poly]
            x0, y0 = max(0.0, min(xs)), max(0.0, min(ys))
            x1, y1 = min(float(image.width), max(xs)), min(float(image.height), max(ys))
            if x1 <= x0 or y1 <= y0:
                continue
            out.append(Word(f"w{len(out)}", text, round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1),
                            angle=round(angle, 3), confidence=None if score is None else round(float(score), 4)))
    return out
