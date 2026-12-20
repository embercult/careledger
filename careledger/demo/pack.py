"""The demo set and its replay pack (decision 067).

`demo_files` renders a fixed set of synthetic reports, the ones the video walks through:
- four reports of one layout (three earn its trust, the fourth is auto-checked);
- the first one sent again as another file;
- an amended version of it;
- two reports in one PDF;
- one report sent as two files;
- a photo-like page: one report rendered to an image, tilted 3° and slightly blurred, its test code in frame
  (the video follows one value from a WhatsApp photo; a real photo could not be committed).

`record` runs them through the real pipeline with a live model read, wrapped so every answer lands in the pack. `load`
runs them again with any client, normally the ReplayClient, so a fresh machine shows Gemini's real answers without
a key.
"""
from __future__ import annotations

import dataclasses
import random
import time
from dataclasses import dataclass
from pathlib import Path

from careledger.data import load_lab_tests
from careledger.demo.replay import RecordingClient
from careledger.generator import (
    PATIENTS,
    ground_truth,
    ground_truth_multi,
    make_report,
    render_pdf,
)
from careledger.intake import ingest
from careledger.pipeline.extract import handle_extract
from careledger.pipeline.pages import handle_pages
from careledger.pipeline.words import handle_words
from careledger.route import handle_route
from careledger.runner.worker import run_once
from careledger.sources.guard import SourceGuard


@dataclass
class DemoFile:
    name: str
    path: Path
    truth: dict


def _specs() -> list[tuple[str, object, dict]]:
    lab_tests = load_lab_tests()

    def rep(seed, patient=0, n=8):
        return make_report(random.Random(seed), lab_tests, "basic", PATIENTS[patient], n_rows=n)

    basic = [rep(700 + i, patient=0) for i in range(4)]
    resent = dataclasses.replace(basic[0], layout="dense")
    row = basic[0].rows[0]
    bumped = dataclasses.replace(row, value_text=_bump(row.value_text))
    amended = dataclasses.replace(basic[0], report_id=basic[0].report_id + "-R", layout="dense",
                                  rows=(bumped, *basic[0].rows[1:]))
    a, b = rep(710, patient=0), rep(711, patient=1)
    whole = rep(712, patient=1, n=12)
    p1, p2 = dataclasses.replace(whole, rows=whole.rows[:6]), dataclasses.replace(whole, rows=whole.rows[6:])
    out = [(f"basic_{i + 1}", s, ground_truth(s)) for i, s in enumerate(basic)]
    out += [("resent", resent, ground_truth(resent)), ("amended", amended, ground_truth(amended)),
            ("two_reports", [a, b], ground_truth_multi([a, b])),
            ("part_1", p1, ground_truth(p1)), ("part_2", p2, ground_truth(p2))]
    snap = rep(720, patient=1, n=8)
    out.append(("photo", snap, ground_truth(snap)))
    return out


def _photo_png(pdf: Path, out: Path) -> None:
    """Render the first page, tilt it 3° and blur it a little, as a phone photo of a printout would look."""
    import pypdfium2 as pdfium
    from PIL import ImageFilter

    from careledger.pdf import PDFIUM_LOCK

    with PDFIUM_LOCK:
        doc = pdfium.PdfDocument(str(pdf))
        image = doc[0].render(scale=200 / 72).to_pil().convert("RGB")
        doc.close()
    image = image.rotate(3, resample=3, expand=True, fillcolor=(236, 232, 224)).filter(ImageFilter.GaussianBlur(0.8))
    image.save(out, format="PNG")


def _bump(value_text: str) -> str:
    from careledger.eval.grouping import _bump as bump

    return bump(value_text)


def demo_files(out_dir: Path, secret: bytes, only: list[str] | None = None) -> list[DemoFile]:
    out = []
    for name, spec, truth in _specs():
        if only and name not in only:
            continue
        path = Path(out_dir) / (f"{name}.png" if name == "photo" else f"{name}.pdf")
        if not path.exists():
            if name == "photo":
                pdf = path.with_suffix(".source.pdf")
                render_pdf(spec, pdf, secret)
                _photo_png(pdf, path)
                pdf.unlink()
            else:
                render_pdf(spec, path, secret)
        out.append(DemoFile(name, path, truth))
    return out


def _run(engine, settings, files: list[DemoFile], client_for, progress=lambda line: None) -> list:
    guard, docs = SourceGuard(settings.qr_secret, {}), []
    for f in files:
        mime = "image/png" if f.path.suffix == ".png" else "application/pdf"
        doc = ingest(engine, settings, guard, data=f.path.read_bytes(), filename=f.path.name, mime=mime,
                     channel="demo", channel_message_id=None, family_phone=None, user_id=None).document_id
        client = client_for(doc, f)
        handlers = {"pages": lambda e, c: handle_pages(e, c, data_dir=settings.data_dir),
                    "words": lambda e, c: handle_words(e, c, data_dir=settings.data_dir),
                    "extract": lambda e, c, cl=client: handle_extract(e, c, data_dir=settings.data_dir,
                                                                      client_factory=lambda _e: cl),
                    "route": lambda e, c: handle_route(e, c, data_dir=settings.data_dir)}
        while run_once(engine, "demo", handlers=handlers, document_id=doc,
                       anchor=settings.data_dir / "audit_anchor") or _wait_for_retry(
                engine, doc, lambda line, n=f.name: progress(f"{n}: {line}")):
            pass
        progress(f"{f.name}: {'not finished' if _unfinished(engine, [doc]) else 'done'}")
        docs.append(doc)
    return docs


MAX_WAIT_S = 660  # the runner's longest backoff is 10 min; a longer wait is the daily quota, so give up


def _wait_for_retry(engine, doc, progress=lambda line: None) -> bool:
    """A busy model (503, timeout, per-minute quota) leaves the step queued for later: wait for it, don't move on."""
    from sqlalchemy import text

    with engine.connect() as c:
        row = c.execute(text("SELECT extract(epoch FROM run_after - now()) AS wait, step, attempts, last_error "
                             "FROM steps WHERE document_id = :d AND status = 'queued' ORDER BY run_after LIMIT 1"),
                        {"d": doc}).first()
    if row is None or row.wait is None:
        return False
    why = (row.last_error or "queued").splitlines()[0][:120]
    if row.wait > MAX_WAIT_S:
        progress(f"{row.step}: {why}; next try in {row.wait / 3600:.1f} h, stopping here")
        return False
    progress(f"{row.step}: {why}; retry in {max(0, round(row.wait))} s (attempt {row.attempts + 1})")
    wait = row.wait
    time.sleep(max(0.0, float(wait)) + 0.1)
    return True


class IncompleteRecording(Exception):
    """A demo file did not finish (quota, outage); the previous pack is kept."""


def _unfinished(engine, docs) -> list:
    from sqlalchemy import text

    with engine.connect() as c:
        return [str(d) for d in docs if c.execute(text(
            "SELECT count(*) FROM steps WHERE document_id = :d AND status <> 'done'"), {"d": d}).scalar()
            or c.execute(text("SELECT status FROM documents WHERE id = :d"), {"d": d}).scalar() != "done"]


def record(engine, settings, files: list[DemoFile], pack_path: Path, *, client_factory, progress=print) -> list:
    """client_factory(engine, truths) -> a live model-read client (GeminiClient in use; a stand-in in tests).

    Resumes: answers an unfinished recording already wrote (same model) are reused, never asked for again."""
    pack_path = Path(pack_path)
    tmp = pack_path.with_suffix(".recording")
    truths: dict = {}
    live = client_factory(engine, truths)
    rec = RecordingClient(live, tmp)

    def client_for(doc, f):
        truths[doc] = f.truth
        return rec

    if rec.recorded:
        progress(f"resuming: {len(rec.recorded)} answers already recorded on {rec.model}")
    docs = _run(engine, settings, files, client_for, progress)
    unfinished = _unfinished(engine, docs)
    if unfinished:
        raise IncompleteRecording(f"{len(unfinished)} of {len(docs)} demo files did not finish; kept {pack_path}, "
                                  f"answers so far are in {tmp} and the next recording resumes from them")
    tmp.replace(pack_path)  # all or nothing: never a partial pack
    return docs


def load(engine, settings, files: list[DemoFile], *, client) -> list:
    docs = _run(engine, settings, files, lambda doc, f: client)
    unfinished = _unfinished(engine, docs)
    if unfinished:
        from sqlalchemy import text

        with engine.connect() as c:
            misses = c.execute(text("SELECT count(*) FROM llm_calls WHERE outcome = 'demo_miss' "
                                    "AND document_id = ANY(:d)"), {"d": list(docs)}).scalar()
        why = ("the demo pack does not match the demo files: re-record it" if misses
               else "is the pack recorded?")
        raise IncompleteRecording(f"{len(unfinished)} of {len(docs)} demo files did not finish ({why})")
    return docs
