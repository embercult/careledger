"""The third read (decision 062, amended in step 10): OCR of the page image under each value on a text page.

The model read and the table read both start from the PDF's text layer, so a fault in that text (a wrong digit,
a moved decimal point) fools both. The pixels are the page as a person sees it: when the text under a value's
box does not say the same value, the value goes to review. This module never sees the model's answer beyond the
value it checks, and imports neither the model read nor the table read.
"""
from __future__ import annotations

from PIL import Image

from careledger.grounding import normalise_token
from careledger.pipeline.ocr import ocr_words

PAD = 4  # pixels around the value's box


def read_boxes(image: Image.Image, boxes: list[tuple[float, float, float, float] | None]) -> list[str | None]:
    """The OCR text whose centres fall inside each box (one OCR pass over the page), or None."""
    if not any(boxes):
        return [None] * len(boxes)
    words = ocr_words(image)
    out = []
    for box in boxes:
        if box is None:
            out.append(None)
            continue
        x0, y0, x1, y1 = box[0] - PAD, box[1] - PAD, box[2] + PAD, box[3] + PAD
        inside = sorted((w for w in words if x0 <= (w.x0 + w.x1) / 2 <= x1 and y0 <= (w.y0 + w.y1) / 2 <= y1),
                        key=lambda w: w.x0)
        out.append(" ".join(w.text for w in inside) or None)
    return out


def pixels_gate(value_raw: str, pixel_text: str | None) -> dict:
    if pixel_text is None:
        return {"result": "fail", "detail": "no text found in the page's pixels under the value"}
    if normalise_token(pixel_text.replace(" ", "")) == normalise_token(value_raw.replace(" ", "")):
        return {"result": "pass"}
    return {"result": "fail", "detail": f"the page's pixels read '{pixel_text}', the text layer '{value_raw}'"}
