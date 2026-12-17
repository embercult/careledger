import hashlib
import random

import pypdfium2 as pdfium
from PIL import Image

from careledger.sources.guard import SourceGuard
from careledger.sources.manifest import ManifestEntry
from tests.sources.conftest import SECRET, page_image, png_bytes


def _guard(manifest=None):
    return SourceGuard(SECRET, manifest or {})


def test_generated_pdf_approved_as_synthetic(synthetic_pdf):
    v = _guard().check(synthetic_pdf, "application/pdf")
    assert v.approved and v.source == "synthetic" and v.reason == "ok"


def test_photo_of_synthetic_page_approved(synthetic_pdf):
    img = page_image(synthetic_pdf)
    img = img.resize((int(img.width * 0.75), int(img.height * 0.75))).rotate(4, expand=True, fillcolor="white")
    v = _guard().check(png_bytes(img), "image/png")
    assert v.approved and v.source == "synthetic"


def test_unreadable_qr_is_rejected_not_approved(synthetic_pdf):
    img = page_image(synthetic_pdf)
    img = img.resize((int(img.width * 0.15), int(img.height * 0.15)))
    v = _guard().check(png_bytes(img), "image/png")
    assert not v.approved and v.source == "none" and v.reason == "qr_unreadable"


def test_tampered_qr_rejected(foreign_pdf):
    v = _guard().check(png_bytes(page_image(foreign_pdf)), "image/png")
    assert not v.approved and v.reason == "qr_bad_signature"
    assert _guard().check(foreign_pdf, "application/pdf").reason == "qr_bad_signature"


def test_pdf_with_one_unsigned_page_rejected(synthetic_pdf):
    doc = pdfium.PdfDocument(synthetic_pdf)
    doc.new_page(595, 842)  # a blank page 2 without a QR
    import io
    buf = io.BytesIO()
    doc.save(buf)
    v = _guard().check(buf.getvalue(), "application/pdf")
    assert not v.approved and v.reason == "qr_missing" and v.detail["page_no"] == 2


def test_manifest_image_needs_pii_check():
    data = png_bytes(Image.new("RGB", (40, 40), (random.Random(1).randrange(255), 10, 10)))
    sha = hashlib.sha256(data).hexdigest()
    entry = ManifestEntry("eka_999.png", 999, sha, "Lab-report", False, "")
    v = _guard({sha: entry}).check(data, "image/png")
    assert not v.approved and v.reason == "pii_not_checked"
    checked = ManifestEntry("eka_999.png", 999, sha, "Lab-report", True, "checked")
    v = _guard({sha: checked}).check(data, "image/png")
    assert v.approved and v.source == "public_dataset" and v.detail["file"] == "eka_999.png"


def test_random_png_rejected():
    v = _guard().check(png_bytes(Image.new("RGB", (300, 300), "white")), "image/png")
    assert not v.approved and v.reason == "qr_unreadable"


def test_text_file_rejected():
    v = _guard().check(b"hello, not a report", "text/plain")
    assert not v.approved and v.reason == "unsupported_type"


def test_corrupt_pdf_rejected_not_crashing():
    v = _guard().check(b"%PDF-1.7 garbage", "application/pdf")
    assert not v.approved and v.reason == "unreadable_file"
