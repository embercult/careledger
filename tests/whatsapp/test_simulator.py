from sqlalchemy import text

from careledger.whatsapp import simulator
from careledger.whatsapp.webhook import signature_ok
from tests.whatsapp.conftest import APP_SECRET, MUM


def test_simulator_signs_like_meta():
    raw, headers = simulator.signed(simulator.payload("wamid.x", MUM, "m1", "application/pdf", "r.pdf"), APP_SECRET)
    assert signature_ok(APP_SECRET, raw, headers["X-Hub-Signature-256"])
    assert not signature_ok("other", raw, headers["X-Hub-Signature-256"])


def test_a_report_sent_on_whatsapp_reaches_review_and_gets_a_reply(client, db, settings, tmp_path):
    import random

    from careledger.data import load_lab_tests
    from careledger.devseed import GroundTruthClient
    from careledger.generator import PATIENTS, ground_truth, make_report, render_pdf
    from careledger.pipeline.extract import handle_extract
    from careledger.pipeline.pages import handle_pages
    from careledger.pipeline.words import handle_words
    from careledger.route import handle_route
    from careledger.runner.worker import run_once
    from careledger.sources.guard import SourceGuard
    from careledger.whatsapp.inbox import FolderMedia, OutboxMessenger, process_inbox

    spec = make_report(random.Random(91), load_lab_tests(), "basic", PATIENTS[0], n_rows=6)
    pdf = render_pdf(spec, tmp_path / "r.pdf", settings.qr_secret)
    sent = simulator.send(pdf, family_phone=MUM, data_dir=settings.data_dir, secret=APP_SECRET,
                          post=lambda url, content, headers: client.post("/api/whatsapp/webhook", content=content,
                                                                         headers=headers))
    assert sent["status_code"] == 200
    process_inbox(db, settings, SourceGuard(settings.qr_secret, {}),
                  FolderMedia(settings.data_dir / "whatsapp-sim" / "media"), OutboxMessenger())
    with db.connect() as c:
        doc = c.execute(text("SELECT id FROM documents WHERE channel = 'whatsapp'")).scalar()
    truths = {doc: ground_truth(spec)}
    gt = GroundTruthClient(db, truths)
    handlers = {"pages": lambda e, cl: handle_pages(e, cl, data_dir=settings.data_dir),
                "words": lambda e, cl: handle_words(e, cl, data_dir=settings.data_dir),
                "extract": lambda e, cl: handle_extract(e, cl, data_dir=settings.data_dir, client_factory=lambda _e: gt),
                "route": lambda e, cl: handle_route(e, cl)}
    while run_once(db, "w", handlers=handlers):
        pass
    with db.connect() as c:
        report_values = c.execute(text("SELECT count(*) FROM report_values")).scalar()
        parent = c.execute(text("SELECT p.display_name FROM reports r JOIN patients p ON p.id = r.patient_id")).scalar()
    assert report_values == 6 and parent == "Sushila Devi"
    assert "received" in simulator.outbox(db, MUM)[-1].lower()


def test_family_phones_are_stored_as_digits(db):
    from careledger.whatsapp.__main__ import add_sender, list_senders

    add_sender(db, "+91 98000 00002", "Dad")
    assert ("919800000002", "Dad") in list_senders(db)
