import random

import pypdfium2 as pdfium
import pytest

from careledger.data import load_lab_tests
from careledger.generator import PATIENTS, ground_truth, make_report, render_pdf
from careledger.generator.layouts import HELDOUT_LAYOUTS
from careledger.pipeline.words import text_layer_words
from careledger.sources.qr import decode_qr, verify_payload

SECRET = b"k" * 32


@pytest.mark.parametrize("layout", HELDOUT_LAYOUTS)
def test_heldout_layout_renders_with_qr_and_values(layout, tmp_path):
    spec = make_report(random.Random(5), load_lab_tests(), layout, PATIENTS[0], n_rows=18)
    pdf = render_pdf(spec, tmp_path / "h.pdf", SECRET)
    doc = pdfium.PdfDocument(str(pdf))
    assert len(doc) == 1
    image = doc[0].render(scale=200 / 72).to_pil()
    assert (spec.report_id, 1) in [verify_payload(t, SECRET) for t in decode_qr(image)]
    texts = " ".join(w.text for w in text_layer_words(pdf.read_bytes(), 1))
    truth = ground_truth(spec)
    assert len(truth["rows"]) == 18
    missing = [r["number_text"] for r in truth["rows"] if r["number_text"] not in texts]
    assert missing == []
