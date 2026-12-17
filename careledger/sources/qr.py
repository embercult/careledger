"""The signed QR printed on every synthetic page.

Payload: CLSYN1|<report_id>|<page_no>|<sig>, sig = first 32 hex chars of HMAC-SHA256(secret, "<report_id>|<page_no>").
This is an accident guard (decision 033): it stops a real report reaching the pipeline by mistake, not an
attacker, because anyone with the repo's .env can sign pages.
"""
from __future__ import annotations

import hashlib
import hmac
from io import BytesIO

from PIL import Image

QR_PREFIX = "CLSYN1"
_SIG_HEX = 32


def _sig(report_id: str, page_no: int, secret: bytes) -> str:
    return hmac.new(secret, f"{report_id}|{page_no}".encode(), hashlib.sha256).hexdigest()[:_SIG_HEX]


def sign_payload(report_id: str, page_no: int, secret: bytes) -> str:
    if "|" in report_id:
        raise ValueError("report_id may not contain '|'")
    return f"{QR_PREFIX}|{report_id}|{page_no}|{_sig(report_id, page_no, secret)}"


def verify_payload(text: str, secret: bytes) -> tuple[str, int] | None:
    parts = text.split("|")
    if len(parts) != 4 or parts[0] != QR_PREFIX or not (parts[2].isascii() and parts[2].isdigit()):
        return None  # isdigit() alone accepts '²' and Arabic-Indic digits
    report_id, page_no, sig = parts[1], int(parts[2]), parts[3]
    if not hmac.compare_digest(sig.encode("utf-8"), _sig(report_id, page_no, secret).encode("ascii")):
        return None
    return report_id, page_no


def qr_png(payload: str, box_size: int = 4) -> bytes:
    import qrcode

    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=box_size, border=4)
    qr.add_data(payload)
    qr.make(fit=True)
    buf = BytesIO()
    qr.make_image(fill_color="black", back_color="white").save(buf, format="PNG")
    return buf.getvalue()


def decode_qr(image: Image.Image) -> list[str]:
    import zxingcpp

    return [r.text for r in zxingcpp.read_barcodes(image.convert("L"),
                                                   formats=zxingcpp.BarcodeFormat.QRCode)]
