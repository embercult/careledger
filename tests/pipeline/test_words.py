from io import BytesIO
from statistics import median

import pypdfium2 as pdfium
import pytest
from sqlalchemy import select

from careledger import schema
from careledger.pipeline.pages import handle_pages
from careledger.pipeline.words import handle_words, ocr_words
from tests.pipeline.conftest import claim_step, upload


def _page_image(pdf: bytes, page=0):
    return pdfium.PdfDocument(pdf)[page].render(scale=200 / 72).to_pil().convert("RGB")


def _png(img) -> bytes:
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _run(db, settings, data):
    doc = upload(db, settings, data)
    handle_pages(db, claim_step(db, "pages"), data_dir=settings.data_dir)
    handle_words(db, claim_step(db, "words"), data_dir=settings.data_dir)
    with db.connect() as c:
        pages = c.execute(select(schema.pages).where(schema.pages.c.document_id == doc)
                          .order_by(schema.pages.c.page_no)).all()
        words = {p.page_no: c.execute(select(schema.words).where(schema.words.c.page_id == p.id)).all() for p in pages}
        steps = {r.step for r in c.execute(select(schema.steps.c.step))}
    return pages, words, steps


def _truth_page1(truth):
    return [r["value_text"] for r in truth["rows"] if r["page_no"] == 1]


def test_text_layer_used_for_synthetic_pdf(db, settings, report18):
    pdf, truth = report18
    pages, words, steps = _run(db, settings, pdf)
    assert {p.word_source for p in pages} == {"text_layer"} and all(p.text_layer_ok for p in pages)
    texts = {w.text for ws in words.values() for w in ws}
    assert [r["value_text"] for r in truth["rows"] if r["value_text"] not in texts] == []
    assert not any("SYNTHETIC" in t and t != "SYNTHETIC" for t in texts if any(ch.isdigit() for ch in t))
    assert "extract" in steps


@pytest.mark.slow
def test_ocr_used_for_photo(db, settings, report18):
    pdf, truth = report18
    pages, words, _ = _run(db, settings, _png(_page_image(pdf)))
    assert pages[0].word_source == "ocr"
    texts = {w.text for w in words[1]}
    expected = _truth_page1(truth)
    found = [v for v in expected if v in texts]
    assert len(found) >= 0.8 * len(expected), (expected, sorted(texts)[:40])


@pytest.mark.slow
def test_ocr_angle_reflects_rotation(report18):
    pdf, _ = report18
    img = _page_image(pdf).rotate(2, expand=True, fillcolor="white")  # counter-clockwise: lines rise to the right
    words = ocr_words(img)
    angles = [w.angle for w in words if len(w.text) >= 3]
    assert abs(median(angles) - (-2.0)) < 0.7, median(angles)


@pytest.mark.slow
def test_scanned_pdf_falls_back_to_ocr(db, settings, report18):
    pdf, _ = report18
    buf = BytesIO()
    _page_image(pdf).save(buf, format="PDF", resolution=200)
    pages, words, _ = _run(db, settings, buf.getvalue())
    assert pages[0].word_source == "ocr" and pages[0].text_layer_ok is False and len(words[1]) > 50


def test_text_over_page_image_is_not_a_usable_text_layer(tmp_path, report18):
    from io import BytesIO

    from PIL import Image

    from careledger.pipeline.words import page_image_coverage, text_layer_usable
    from careledger.words import Word

    buf = BytesIO()
    Image.new("RGB", (1240, 1754), "white").save(buf, format="PDF")  # a scanner app's page: one full-page image
    scanned = buf.getvalue()
    pdf, _ = report18
    assert page_image_coverage(scanned, 1) > 0.9 and page_image_coverage(pdf, 1) < 0.5
    words = [Word(f"w{i}", "x", 0, 0, 1, 1) for i in range(30)]
    assert text_layer_usable(words, coverage=0.95) is False and text_layer_usable(words, coverage=0.1) is True
