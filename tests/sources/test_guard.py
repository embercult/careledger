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


def test_concurrent_pdf_checks_do_not_crash(synthetic_pdf):
    """PDFium is not thread-safe; unguarded, two threads rendering at once crash the interpreter."""
    import threading

    guard = _guard()
    for _ in range(6):
        barrier, results = threading.Barrier(4), []

        def go():
            barrier.wait()
            results.append(guard.check(synthetic_pdf, "application/pdf").approved)

        threads = [threading.Thread(target=go) for _ in range(4)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        assert results == [True] * 4


def _corrupt_page_pdf(synthetic_pdf):
    """A PDF that opens but whose page object is broken."""
    i = synthetic_pdf.index(b"/Type /Page") if b"/Type /Page" in synthetic_pdf else synthetic_pdf.index(b"/Type/Page")
    return synthetic_pdf[:i] + b"/Type /Pxge" + synthetic_pdf[i + len(b"/Type /Page"):]


def test_hostile_inputs_are_rejections_not_crashes(synthetic_pdf):
    import io

    from PIL import Image

    guard = _guard()
    bomb = io.BytesIO()
    Image.new("1", (20000, 20000)).save(bomb, format="PNG")
    huge = pdfium.PdfDocument.new()
    huge.new_page(14000, 14000)  # ~38,900 px square at 200 DPI
    huge_buf = io.BytesIO()
    huge.save(huge_buf)
    cases = {"png_bomb": bomb.getvalue(), "huge_page": huge_buf.getvalue(), "broken_page": _corrupt_page_pdf(synthetic_pdf)}
    for name, data in cases.items():
        v = guard.check(data, "")
        assert not v.approved and v.reason in ("unreadable_file", "page_too_large", "qr_missing"), (name, v)


def test_foreign_qr_shapes_are_bad_signatures_not_errors():
    from careledger.sources.qr import verify_payload

    for text in ("CLSYN1|x|1|é", "CLSYN1|x|²|abc", "CLSYN1|SYN-abc|١|" + "0" * 32):
        assert verify_payload(text, SECRET) is None
