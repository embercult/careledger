import hashlib
from datetime import datetime, timedelta, timezone
from io import BytesIO

import pytest
from PIL import Image
from sqlalchemy import select

from careledger import schema
from careledger.pipeline.pages import handle_pages
from careledger.runner.fencing import LeaseLost
from careledger.runner.queue import claim
from careledger.sources.manifest import ManifestEntry
from tests.pipeline.conftest import claim_step, upload


def _pages(db, doc):
    with db.connect() as c:
        return c.execute(select(schema.pages).where(schema.pages.c.document_id == doc)
                         .order_by(schema.pages.c.page_no)).all()


def _doc(db, doc):
    with db.connect() as c:
        return c.execute(select(schema.documents).where(schema.documents.c.id == doc)).one()


def test_pdf_document_gets_one_page_row_per_page(db, settings, report18):
    doc = upload(db, settings, report18[0])
    handle_pages(db, claim_step(db, "pages"), data_dir=settings.data_dir)
    pages = _pages(db, doc)
    assert [p.page_no for p in pages] == [1, 2]
    # Chromium prints A4 as 595.92 x 842.88 pt, so 200 DPI gives ~1655 x 2341 px
    assert all(abs(p.width_px - 1654) <= 4 and abs(p.height_px - 2339) <= 4 for p in pages), [(p.width_px, p.height_px) for p in pages]
    assert all((settings.data_dir / p.image_ref).exists() for p in pages)
    d = _doc(db, doc)
    assert d.page_count == 2 and d.status == "processing"
    with db.connect() as c:
        steps = {r.step: r.status for r in c.execute(select(schema.steps.c.step, schema.steps.c.status))}
    assert steps["words"] == "queued"


def test_photo_exif_rotation_applied(db, settings):
    img = Image.new("RGB", (400, 300), "white")  # stored landscape, EXIF says rotate 90°
    exif = Image.Exif()
    exif[0x0112] = 6
    buf = BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    data = buf.getvalue()
    sha = hashlib.sha256(data).hexdigest()
    doc = upload(db, settings, data, {sha: ManifestEntry("x.jpg", 1, sha, "Lab-report", True, "ok")})
    handle_pages(db, claim_step(db, "pages"), data_dir=settings.data_dir)
    (page,) = _pages(db, doc)
    assert page.width_px == 300 and page.height_px == 400


def test_rerun_is_idempotent(db, settings, report18):
    doc = upload(db, settings, report18[0])
    c = claim_step(db, "pages")
    handle_pages(db, c, data_dir=settings.data_dir)
    handle_pages(db, c, data_dir=settings.data_dir)
    assert len(_pages(db, doc)) == 2


def test_pages_step_after_takeover_writes_nothing(db, settings, report18):
    doc = upload(db, settings, report18[0])
    now = datetime.now(timezone.utc)
    a = claim(db, "A", lease_seconds=60, now=now)
    claim(db, "B", now=now + timedelta(seconds=61))
    with pytest.raises(LeaseLost):
        handle_pages(db, a, data_dir=settings.data_dir)
    assert _pages(db, doc) == []
