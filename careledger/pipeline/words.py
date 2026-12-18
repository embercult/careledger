"""`words` step: the PDF text layer when it is usable, otherwise OCR on the stored page image."""
from __future__ import annotations

from io import BytesIO
from pathlib import Path

from PIL import Image
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine

from careledger import schema
from careledger.audit import append as audit, write_anchor
from careledger.grounding import normalise_token
from careledger.pipeline.ocr import ocr_words
from careledger.runner.fencing import fenced
from careledger.runner.queue import Claim, enqueue
from careledger.sources.guard import sniff
from careledger.words import Word

MIN_TEXT_LAYER_WORDS = 20


def _is_rotated(char: dict) -> bool:
    # Diagonal watermarks ("SYNTHETIC") would merge into values; pdfminer's `upright` misses 30°, so check
    # the text matrix's rotation/shear terms (spike finding).
    matrix = char.get("matrix") or (1, 0, 0, 1, 0, 0)
    return abs(matrix[1]) > 0.01 or abs(matrix[2]) > 0.01


def text_layer_words(pdf_bytes: bytes, page_no: int, dpi: int = 200) -> list[Word]:
    import pdfplumber

    scale = dpi / 72
    with pdfplumber.open(BytesIO(pdf_bytes)) as pdf:
        page = pdf.pages[page_no - 1]
        upright = page.filter(lambda o: o.get("object_type") != "char" or not _is_rotated(o))
        raw = upright.extract_words(keep_blank_chars=False, use_text_flow=False)
    return [Word(f"w{n}", w["text"], round(w["x0"] * scale, 1), round(w["top"] * scale, 1),
                 round(w["x1"] * scale, 1), round(w["bottom"] * scale, 1)) for n, w in enumerate(raw)]


def text_layer_ok(words: list[Word]) -> bool:
    return len(words) >= MIN_TEXT_LAYER_WORDS and not any("\ufffd" in w.text for w in words)


MAX_IMAGE_COVERAGE = 0.5  # more than this under the text: a scan with another app's text layer, i.e. a photo


def page_image_coverage(pdf_bytes: bytes, page_no: int) -> float:
    """Share of the page covered by its largest image."""
    import pdfplumber

    with pdfplumber.open(BytesIO(pdf_bytes)) as pdf:
        page = pdf.pages[page_no - 1]
        area = float(page.width * page.height) or 1.0
        best = 0.0
        for im in page.images:
            w = max(0.0, min(im["x1"], page.width) - max(im["x0"], 0))
            h = max(0.0, min(im["bottom"], page.height) - max(im["top"], 0))
            best = max(best, w * h / area)
    return best


def text_layer_usable(words: list[Word], *, coverage: float) -> bool:
    return text_layer_ok(words) and coverage <= MAX_IMAGE_COVERAGE


def handle_words(engine: Engine, claim: Claim, *, data_dir: Path) -> str | None:
    data_dir = Path(data_dir)
    with engine.connect() as c:
        blob_ref = c.execute(select(schema.documents.c.blob_ref).where(schema.documents.c.id == claim.document_id)).scalar_one()
        pages = c.execute(select(schema.pages).where(schema.pages.c.document_id == claim.document_id)
                          .order_by(schema.pages.c.page_no)).all()
    original = (data_dir / blob_ref).read_bytes()
    is_pdf = sniff(original) == "pdf"
    results = []
    for p in pages:
        words, source, ok = [], "ocr", None
        if is_pdf:
            words = text_layer_words(original, p.page_no)
            ok = text_layer_usable(words, coverage=page_image_coverage(original, p.page_no))
            source = "text_layer" if ok else "ocr"
        if source == "ocr":
            words = ocr_words(Image.open(data_dir / p.image_ref))
        results.append((p, words, source, ok))
    with fenced(engine, claim) as c:
        for p, words, source, ok in results:
            if words:
                c.execute(insert(schema.words).values([
                    dict(page_id=p.id, word_id=w.id, text=w.text, norm_text=normalise_token(w.text), x0=w.x0,
                         y0=w.y0, x1=w.x1, y1=w.y1, angle=w.angle, ocr_confidence=w.confidence) for w in words])
                    .on_conflict_do_nothing(constraint="uq_words_page_word"))
            c.execute(update(schema.pages).where(schema.pages.c.id == p.id)
                      .values(word_source=source, text_layer_ok=ok))
        enqueue(c, claim.document_id, "extract")
        summary = ", ".join(f"p{p.page_no}:{src}:{len(ws)}" for p, ws, src, _ in results)
        audit(c, actor="worker:words", action="pipeline.words", entity_ref=f"document:{claim.document_id}",
              document_id=claim.document_id, reason=summary)
    write_anchor(engine, data_dir / "audit_anchor")
    return summary


def load_words(conn, page_id: int) -> dict[str, Word]:
    rows = conn.execute(select(schema.words).where(schema.words.c.page_id == page_id)).all()
    return {r.word_id: Word(r.word_id, r.text, r.x0, r.y0, r.x1, r.y1, r.angle, r.ocr_confidence) for r in rows}
