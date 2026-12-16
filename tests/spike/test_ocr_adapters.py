import os

import pytest

from spike.words import PageWords

IMAGE = "spike/out/pages/synth_basic_p1.png"


def _check(page: PageWords) -> None:
    assert isinstance(page, PageWords)
    assert len(page.words) >= 50
    assert all(0 <= w.x0 < w.x1 <= page.width_px and 0 <= w.y0 < w.y1 <= page.height_px for w in page.words)
    assert [w.id for w in page.words][:2] == ["w0", "w1"]
    texts = {w.text for w in page.words}
    assert "Haemoglobin" in texts  # a word OCR must get right on a clean render


def test_rapid_adapter_returns_pagewords():
    from spike.ocr_bakeoff import ocr_rapid

    _check(ocr_rapid(IMAGE))


@pytest.mark.skipif(os.environ.get("RUN_PADDLE") != "1", reason="PaddleOCR takes minutes per page on CPU; set RUN_PADDLE=1")
def test_paddle_adapter_returns_pagewords():
    pytest.importorskip("paddleocr")
    from spike.ocr_bakeoff import ocr_paddle

    _check(ocr_paddle(IMAGE))
