from io import BytesIO

from PIL import Image


def png_bytes(compress_level: int = 6) -> bytes:
    """A small page image; the same pixels at every compression level, in different bytes."""
    im = Image.linear_gradient("L").convert("RGB")
    buf = BytesIO()
    im.save(buf, "PNG", compress_level=compress_level)
    return buf.getvalue()
