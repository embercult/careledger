import random
from io import BytesIO

import pypdfium2 as pdfium
import pytest

from careledger.data import load_lab_tests
from careledger.generator import PATIENTS, make_report, render_pdf

SECRET = b"k" * 32
OTHER_SECRET = b"z" * 32


@pytest.fixture(scope="session")
def synthetic_pdf(tmp_path_factory) -> bytes:
    spec = make_report(random.Random(21), load_lab_tests(), "basic", PATIENTS[0], n_rows=8)
    return render_pdf(spec, tmp_path_factory.mktemp("g") / "s.pdf", SECRET).read_bytes()


@pytest.fixture(scope="session")
def foreign_pdf(tmp_path_factory) -> bytes:
    spec = make_report(random.Random(22), load_lab_tests(), "basic", PATIENTS[1], n_rows=8)
    return render_pdf(spec, tmp_path_factory.mktemp("g") / "f.pdf", OTHER_SECRET).read_bytes()


def page_image(pdf_bytes: bytes, page: int = 0, dpi: int = 200):
    return pdfium.PdfDocument(pdf_bytes)[page].render(scale=dpi / 72).to_pil()


def png_bytes(image) -> bytes:
    buf = BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()
