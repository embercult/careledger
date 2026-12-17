import json

from spike.words import extract_pdf, save_pages

A4_WIDTH_PX = round(595.28 * 200 / 72)  # ~1654 px at 200 DPI


def test_bbox_scaled_to_pixels(tmp_path):
    p = extract_pdf("spike/out/synth_basic.pdf", str(tmp_path))[0]
    assert abs(p.width_px - A4_WIDTH_PX) <= 2
    assert p.words, "no words extracted"
    assert all(0 <= w.x0 < w.x1 <= p.width_px and 0 <= w.y0 < w.y1 <= p.height_px for w in p.words)
    # A word near the top-left in PDF points must land near the top-left in pixels too
    first = min(p.words, key=lambda w: (w.y0, w.x0))
    assert first.y0 < p.height_px * 0.1


def test_ground_truth_values_present_as_tokens(tmp_path):
    gt = json.load(open("spike/synth/ground_truth.json", encoding="utf-8"))
    for name in ("synth_basic.pdf", "synth_dense.pdf"):
        texts = {w.text for pg in extract_pdf(f"spike/out/{name}", str(tmp_path)) for w in pg.words}
        missing = [r["printed"] for r in gt[name] if r["printed"] not in texts]
        assert missing == [], missing


def test_unicode_roundtrip(tmp_path):
    pages = extract_pdf("spike/out/synth_basic.pdf", str(tmp_path))
    save_pages(pages, tmp_path / "w.json")
    assert "µ" in (tmp_path / "w.json").read_text(encoding="utf-8")


def test_dense_page_word_count(tmp_path):
    pages = extract_pdf("spike/out/synth_dense.pdf", str(tmp_path))
    assert len(pages[0].words) >= 400


def test_word_ids_unique_per_page(tmp_path):
    for p in extract_pdf("spike/out/synth_dense.pdf", str(tmp_path)):
        ids = [w.id for w in p.words]
        assert len(ids) == len(set(ids)) and ids[0] == "w0"


def test_word_box_equals_pdf_points_times_200_over_72(tmp_path):
    """Pins the scale exactly: the right-most word's box must be pdfplumber's box x 200/72."""
    import pdfplumber

    p = extract_pdf("spike/out/synth_basic.pdf", str(tmp_path))[0]
    right = max(p.words, key=lambda w: w.x1)
    with pdfplumber.open("spike/out/synth_basic.pdf") as pdf:
        raw = [w for w in pdf.pages[0].extract_words() if w["text"] == right.text]
    assert raw, right.text
    k = 200 / 72
    assert any(abs(w["x1"] * k - right.x1) < 1 and abs(w["top"] * k - right.y0) < 1 for w in raw)
    assert right.x1 > 0.6 * p.width_px
