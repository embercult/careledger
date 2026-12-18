import random

import pypdfium2 as pdfium

from careledger.data import load_lab_tests
from careledger.generator import PATIENTS, make_report, render_pdf
from careledger.sources.qr import decode_qr, verify_payload

SECRET = b"k" * 32


def test_same_seed_same_report():
    a = make_report(random.Random(7), load_lab_tests(), "basic", PATIENTS[0])
    b = make_report(random.Random(7), load_lab_tests(), "basic", PATIENTS[0])
    assert a == b and a.rows


def test_flags_follow_reference_range():
    lab_tests = {a.key: a for a in load_lab_tests()}
    for seed in range(30):
        spec = make_report(random.Random(seed), list(lab_tests.values()), "basic", PATIENTS[1])
        for row in spec.rows:
            a = lab_tests[row.lab_test_key]
            v = row.value
            expected = "L" if a.ref_low is not None and v < a.ref_low else (
                "H" if a.ref_high is not None and v > a.ref_high else "")
            assert row.flag == expected, (row, a)


def test_indian_digit_grouping_for_counts():
    lab_tests = [a for a in load_lab_tests() if a.key == "wbc"]
    spec = make_report(random.Random(3), lab_tests, "basic", PATIENTS[0], n_rows=1)
    text = spec.rows[0].value_text
    assert "," in text and float(text.replace(",", "")) == spec.rows[0].value


def _pages(pdf_path):
    pdf = pdfium.PdfDocument(str(pdf_path))
    return [pdf[i].render(scale=200 / 72).to_pil() for i in range(len(pdf))]


def test_rendered_pdf_has_verifiable_qr_on_every_page(tmp_path):
    spec = make_report(random.Random(11), load_lab_tests(), "basic", PATIENTS[0], n_rows=18)
    pdf = render_pdf(spec, tmp_path / "r.pdf", SECRET)
    pages = _pages(pdf)
    assert len(pages) == 2  # basic layout: 12 rows per page
    for page_no, image in enumerate(pages, start=1):
        payloads = [verify_payload(t, SECRET) for t in decode_qr(image)]
        assert (spec.report_id, page_no) in payloads


def test_values_present_in_text_layer(tmp_path):
    from spike.words import extract_pdf  # watermark-aware word extraction from the spike

    spec = make_report(random.Random(5), load_lab_tests(), "dense", PATIENTS[1], n_rows=18)
    pdf = render_pdf(spec, tmp_path / "d.pdf", SECRET)
    words = {w.text for p in extract_pdf(str(pdf), str(tmp_path / "pages")) for w in p.words}
    missing = [r.value_text for r in spec.rows if r.value_text not in words]
    assert missing == []
