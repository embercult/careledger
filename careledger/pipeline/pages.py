"""`pages` step: one stored PNG per page (PDF pages at 200 DPI; photos with EXIF orientation applied)."""
from __future__ import annotations

from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine

from careledger import schema
from careledger.audit import append as audit, write_anchor
from careledger.blobs import store
from careledger.pdf import PDFIUM_LOCK
from careledger.runner.fencing import fenced
from careledger.runner.queue import Claim, enqueue
from careledger.sources.guard import sniff

RENDER_DPI = 200


def render_pages(data: bytes) -> list[Image.Image]:
    if sniff(data) == "pdf":
        import pypdfium2 as pdfium

        with PDFIUM_LOCK:
            pdf = pdfium.PdfDocument(data)
            try:
                images = []
                for i in range(len(pdf)):
                    page = pdf[i]
                    try:
                        images.append(page.render(scale=RENDER_DPI / 72).to_pil().convert("RGB"))
                    finally:
                        page.close()
                return images
            finally:
                pdf.close()
    image = Image.open(BytesIO(data))
    return [ImageOps.exif_transpose(image).convert("RGB")]


def _png(image: Image.Image) -> bytes:
    buf = BytesIO()
    image.save(buf, format="PNG", optimize=False)
    return buf.getvalue()


def handle_pages(engine: Engine, claim: Claim, *, data_dir: Path) -> str | None:
    with engine.connect() as c:
        blob_ref = c.execute(select(schema.documents.c.blob_ref).where(schema.documents.c.id == claim.document_id)).scalar_one()
    data = (Path(data_dir) / blob_ref).read_bytes()
    images = render_pages(data)
    refs = [(store(data_dir, _png(img)), img.width, img.height) for img in images]  # content-addressed: safe to redo
    with fenced(engine, claim) as c:
        for page_no, (ref, w, h) in enumerate(refs, start=1):
            c.execute(insert(schema.pages).values(document_id=claim.document_id, page_no=page_no, image_ref=ref,
                                                  width_px=w, height_px=h)
                      .on_conflict_do_nothing(constraint="uq_pages_document_page"))
        c.execute(update(schema.documents).where(schema.documents.c.id == claim.document_id)
                  .values(page_count=len(refs), status="processing"))
        enqueue(c, claim.document_id, "words")
        audit(c, actor="worker:pages", action="pipeline.pages", entity_ref=f"document:{claim.document_id}",
              document_id=claim.document_id, reason=f"{len(refs)} pages")
    write_anchor(engine, Path(data_dir) / "audit_anchor")
    return f"{len(refs)} pages"
