"""Approved-source guard (design §3, decision 033 — an accident guard, not security).

A file is approved only if it is a PII-checked EkaCare image (by SHA-256 in the manifest) or a synthetic
report whose every page carries a valid signed QR. Anything else is rejected with one of these reasons:
pii_not_checked, qr_missing, qr_bad_signature, qr_unreadable, unsupported_type, unreadable_file,
too_many_pages, page_too_large. It never approves by fallback.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Literal

from careledger.pdf import PDFIUM_LOCK
from careledger.sources.manifest import ManifestEntry
from careledger.sources.qr import decode_qr, verify_payload

MAX_PDF_PAGES = 50
RENDER_DPI = 200
MAX_PIXELS = 60_000_000  # ~A2 at 200 DPI; bigger pages or images are refused before decoding


@dataclass(frozen=True)
class Verdict:
    approved: bool
    source: Literal["synthetic", "public_dataset", "none"]
    reason: str
    detail: dict = field(default_factory=dict)


def sniff(data: bytes) -> Literal["pdf", "png", "jpeg"] | None:
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    return None


def _reject(reason: str, **detail) -> Verdict:
    return Verdict(False, "none", reason, detail)


DEMO_LIST = Path(__file__).resolve().parents[2] / "demo" / "files.sha256"


@lru_cache(maxsize=1)
def demo_files() -> dict[str, str]:
    """sha256 -> file name of the committed demo files (nine PDFs and one photo-like PNG) (`sha256  name` per line, as sha256sum writes it). They carry
    a QR signed with the author's secret, so on a fresh clone the QR check alone would refuse them."""
    if not DEMO_LIST.exists():
        return {}
    out = {}
    for line in DEMO_LIST.read_text(encoding="utf-8").splitlines():
        if line.strip():
            sha, name = line.split(maxsplit=1)
            out[sha] = name.lstrip("*")
    return out


class SourceGuard:
    def __init__(self, secret: bytes, manifest: dict[str, ManifestEntry]):
        self._secret = secret
        self._manifest = manifest

    def _page_verdict(self, image) -> tuple[str, list[tuple[str, int]]]:
        codes = decode_qr(image)
        valid = [v for v in (verify_payload(c, self._secret) for c in codes) if v]
        if valid:
            return "ok", valid
        return ("qr_bad_signature" if codes else "qr_unreadable"), []

    def check(self, data: bytes, mime: str = "") -> Verdict:
        """`mime` is informational; the type is decided from the file's own bytes."""
        sha = hashlib.sha256(data).hexdigest()
        if sha in demo_files():  # the ten committed synthetic demo files, approved by exact bytes (decision 067)
            return Verdict(True, "synthetic", "ok", {"demo_file": demo_files()[sha], "sha256": sha})
        entry = self._manifest.get(sha)
        if entry is not None:
            if not entry.pii_checked:
                return _reject("pii_not_checked", file=entry.file)
            return Verdict(True, "public_dataset", "ok", {"file": entry.file, "sha256": sha})

        kind = sniff(data)
        if kind is None:
            return _reject("unsupported_type", mime=mime)
        if kind == "pdf":
            return self._check_pdf(data)
        return self._check_image(data)

    def _check_image(self, data: bytes) -> Verdict:
        from PIL import Image, UnidentifiedImageError

        try:
            image = Image.open(BytesIO(data))
            if image.width * image.height > MAX_PIXELS:
                return _reject("page_too_large", pixels=image.width * image.height)
            image.load()
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
            return _reject("unreadable_file", error=str(exc))
        reason, valid = self._page_verdict(image)
        if reason != "ok":
            return _reject(reason)
        return Verdict(True, "synthetic", "ok", {"pages": [{"report_id": r, "page_no": p} for r, p in valid[:1]]})

    def _check_pdf(self, data: bytes) -> Verdict:
        images = self._render_pages(data)
        if isinstance(images, Verdict):
            return images
        pages = []
        for i, image in enumerate(images):
            reason, valid = self._page_verdict(image)
            if reason != "ok":
                return _reject("qr_missing" if reason == "qr_unreadable" else reason, page_no=i + 1)
            report_id, page_no = valid[0]
            pages.append({"report_id": report_id, "page_no": page_no})
        return Verdict(True, "synthetic", "ok", {"pages": pages})

    @staticmethod
    def _render_pages(data: bytes) -> "list | Verdict":
        """Render every page at RENDER_DPI under the PDFium lock; any failure is a rejection, never a crash."""
        import pypdfium2 as pdfium

        scale = RENDER_DPI / 72
        with PDFIUM_LOCK:
            try:
                pdf = pdfium.PdfDocument(data)
            except pdfium.PdfiumError as exc:
                return _reject("unreadable_file", error=str(exc))
            try:
                if len(pdf) == 0:
                    return _reject("unreadable_file", error="no pages")
                if len(pdf) > MAX_PDF_PAGES:
                    return _reject("too_many_pages", pages=len(pdf))
                images = []
                for i in range(len(pdf)):
                    page = pdf[i]
                    try:
                        w, h = page.get_size()
                        if (w * scale) * (h * scale) > MAX_PIXELS:
                            return _reject("page_too_large", page_no=i + 1)
                        images.append(page.render(scale=scale).to_pil())
                    finally:
                        page.close()
                return images
            except pdfium.PdfiumError as exc:
                return _reject("unreadable_file", error=str(exc))
            finally:
                pdf.close()
