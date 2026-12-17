from io import BytesIO

from PIL import Image

from careledger.sources.qr import decode_qr, qr_png, sign_payload, verify_payload

SECRET = b"k" * 32


def test_sign_verify_roundtrip():
    p = sign_payload("SYN-abc", 2, SECRET)
    assert p.startswith("CLSYN1|SYN-abc|2|")
    assert verify_payload(p, SECRET) == ("SYN-abc", 2)


def test_verify_rejects_wrong_secret():
    assert verify_payload(sign_payload("SYN-abc", 1, SECRET), b"x" * 32) is None


def test_verify_rejects_tampered_page_no():
    p = sign_payload("SYN-abc", 1, SECRET).split("|")
    p[2] = "2"
    assert verify_payload("|".join(p), SECRET) is None


def test_verify_rejects_foreign_text():
    for text in ("hello", "CLSYN1|x", "CLSYN1|a|b|c", "", "CLSYN1|a|1|" + "0" * 32 + "|extra"):
        assert verify_payload(text, SECRET) is None


def test_qr_png_decodes():
    p = sign_payload("SYN-abc", 1, SECRET)
    assert decode_qr(Image.open(BytesIO(qr_png(p)))) == [p]
