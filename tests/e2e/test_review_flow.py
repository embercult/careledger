"""End to end in a real browser: built UI served by FastAPI, real database, real pipeline (pages, words,
extract), Gemini replaced by the ground-truth stand-in from careledger.devseed."""
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import pytest
from sqlalchemy import text

pytestmark = [pytest.mark.e2e, pytest.mark.slow]
ROOT = Path(__file__).resolve().parents[2]
# Screenshots go to docs/img only when asked (they carry dates and timestamps, so they change every run).
UPDATE_SHOTS = __import__("os").environ.get("CARELEDGER_UPDATE_SCREENSHOTS") == "1"


@pytest.fixture(scope="module")
def built_ui():
    if shutil.which("npm") is None:
        pytest.skip("Node/npm not installed")
    subprocess.run("npm run build", cwd=ROOT / "ui", shell=True, check=True, capture_output=True)
    return ROOT / "ui" / "dist"


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture
def server(db, db_url, tmp_path, built_ui):
    import uvicorn

    from careledger.api.app import create_app
    from careledger.settings import Settings
    from careledger.users import seed_users

    seed_users(db, "pw-e2e")
    settings = Settings(database_url=db_url, data_dir=tmp_path / "var", qr_secret=b"k" * 32,
                        session_secret="e2e", seed_password="pw-e2e")
    port = _free_port()
    srv = uvicorn.Server(uvicorn.Config(create_app(settings, manifest={}), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    deadline = time.time() + 30
    while not srv.started:
        assert time.time() < deadline, "API server did not start"
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}", settings
    srv.should_exit = True
    thread.join(10)


def _cited_word_visible(page) -> bool:
    """Is a highlighted (cited) word inside the visible part of the crop frame?"""
    return page.evaluate("""() => {
        const frame = document.querySelector('.crop-frame').getBoundingClientRect();
        const word = document.querySelector('rect.cited').getBoundingClientRect();
        return word.height > 0 && word.top >= frame.top && word.bottom <= frame.bottom;
    }""")


def test_review_flow(server, db, tmp_path):
    from playwright.sync_api import expect, sync_playwright

    from careledger.audit import verify_chain
    from careledger.devseed import seed

    base, settings = server
    seeded = seed(db, settings, n=1, seed=5)
    n_values = seeded[0]["report_values"]
    assert n_values >= 6
    shots = ROOT / "docs" / "img" if UPDATE_SHOTS else tmp_path
    shots.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1400, "height": 900})
        page.goto(base + "/review")
        page.get_by_label("Name").fill("Viplav")
        page.get_by_label("Password").fill("pw-e2e")
        page.get_by_role("button", name="Log in").click()
        expect(page.get_by_role("region", name="Extracted value")).to_be_visible()
        page.wait_for_function("document.querySelector('.crop-page img')?.complete")
        assert _cited_word_visible(page), "the highlighted row is not in view"
        page.screenshot(path=str(shots / "review.png"))
        panel = page.get_by_role("region", name="Extracted value")
        for i in range(n_values):
            before = panel.locator("h2").inner_text() + panel.locator(".value").inner_text()
            assert _cited_word_visible(page), f"value {i}: the highlighted row is not in view"
            page.wait_for_timeout(350)  # Enter is ignored for 300 ms after a value appears
            page.keyboard.press("Enter")
            if i < n_values - 1:
                page.wait_for_function(
                    "b => { const p = document.querySelector('[aria-label=\\'Extracted value\\']');"
                    " return p && (p.querySelector('h2').innerText + p.querySelector('.value').innerText) !== b; }",
                    arg=before)
        # The parent was chosen from the report's own header (step 5), so no "Whose report is this?" question.
        expect(page.get_by_text("Nothing to review")).to_be_visible()

        # Upload through the Inbox in the browser (multipart via the typed client), then a rejected one.
        pdf = next((settings.data_dir / "seed").glob("*.pdf"))
        page.get_by_role("link", name="Inbox").click()
        page.get_by_label("Choose a report").set_input_files(str(pdf))
        expect(page.get_by_role("status")).to_contain_text("already uploaded")  # the seed uploaded it first
        page.get_by_label("Choose a report").set_input_files(
            files=[{"name": "photo.png", "mimeType": "image/png", "buffer": _blank_png()}])
        expect(page.get_by_role("alert")).to_contain_text("no readable CareLedger test code")
        page.screenshot(path=str(shots / "inbox.png"), full_page=True)

        page.get_by_role("link", name="Sushila Devi").first.click()
        expect(page.get_by_role("heading", name="Sushila Devi — timeline")).to_be_visible()
        expect(page.locator(".lab-test").first).to_be_visible()
        page.screenshot(path=str(shots / "timeline.png"), full_page=True)
        page.get_by_role("link", name="Doctor brief →").click()
        expect(page.get_by_text("Only values checked by a family member")).to_be_visible()
        rows = page.locator(".brief tbody tr")
        expect(rows).to_have_count(n_values)
        page.screenshot(path=str(shots / "brief.png"), full_page=True)
        browser.close()

    with db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM report_values WHERE status = 'verified'")).scalar() == n_values
        assert c.execute(text("SELECT actor FROM audit_events WHERE action = 'report.patient_assigned'")).scalar() \
            == "worker:group"
    assert verify_chain(db, settings.data_dir / "audit_anchor").ok


def _blank_png() -> bytes:
    from io import BytesIO

    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (400, 400), "white").save(buf, format="PNG")
    return buf.getvalue()


def test_auto_check_flow(server, db, tmp_path):
    """3 clean reports make the layout trusted; a 4th report's normal values are auto-checked (hollow, labelled,
    never in the brief), its abnormal ones wait for review; one correction revokes trust and sends them back."""
    from playwright.sync_api import expect, sync_playwright

    from careledger.audit import verify_chain
    from careledger.devseed import seed_trusted_demo

    base, settings = server
    demo = seed_trusted_demo(db, settings, user_name="Viplav")
    with db.connect() as c:
        auto = c.execute(text("SELECT label_text, value_raw FROM report_values WHERE status = 'auto_checked'")).all()
        flagged = c.execute(text("SELECT count(*) FROM report_values WHERE status = 'needs_review' AND flag_raw <> ''")).scalar()
    assert auto and flagged and demo["trusted"]

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1400, "height": 900})
        page.goto(base + "/patients/1/timeline")
        page.get_by_label("Name").fill("Viplav")
        page.get_by_label("Password").fill("pw-e2e")
        page.get_by_role("button", name="Log in").click()
        expect(page.get_by_text("auto-checked, not yet reviewed").first).to_be_visible()
        unreviewed_rows = page.locator("tr.unreviewed")
        expect(unreviewed_rows).to_have_count(len(auto))
        page.get_by_role("link", name="Doctor brief →").click()
        expect(page.get_by_text("Only values checked by a family member")).to_be_visible()
        brief_text = page.locator(".brief tbody").inner_text()
        page.goto(base + "/review")
        why = page.get_by_role("list", name="Why this needs your review")
        expect(why).to_contain_text("outside the printed range")
        page.screenshot(path=str(tmp_path / "abnormal.png"))
        # correct the abnormal value: trust is revoked and the auto-checked values return to review
        page.wait_for_timeout(350)
        page.keyboard.press("e")
        value = page.get_by_role("textbox", name="Value")
        value.fill(value.input_value() + "0")
        value.press("Enter")
        confirm = page.get_by_role("button", name="Yes, the page says")
        try:  # ten times the value may be outside the plausible range: then the caregiver confirms it
            confirm.wait_for(timeout=3000)
            confirm.click()
        except Exception:  # noqa: BLE001 - plausible correction: saved at once
            pass
        expect(page.get_by_role("status")).to_contain_text("Corrected")
        browser.close()

    for label, value in auto:  # auto-checked values were never in the brief
        assert f"{value} " not in brief_text or label not in brief_text
    with db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM report_values WHERE status = 'auto_checked'")).scalar() == 0
        assert c.execute(text("SELECT trusted FROM layouts")).scalar() is False
    assert verify_chain(db, settings.data_dir / "audit_anchor").ok


def test_grouping_flow(server, db, tmp_path):
    """A resent report is not shown twice, an amendment says what changed, and a report sent as two files is asked
    about ('same report?'); answering yes joins them."""
    from playwright.sync_api import expect, sync_playwright

    from careledger.audit import verify_chain
    from careledger.devseed import seed_grouping_demo

    base, settings = server
    demo = seed_grouping_demo(db, settings)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1400, "height": 900})
        page.goto(base + "/review")
        page.get_by_label("Name").fill("Viplav")
        page.get_by_label("Password").fill("pw-e2e")
        page.get_by_role("button", name="Log in").click()
        expect(page.get_by_role("heading", name="Same report?")).to_be_visible()
        page.screenshot(path=str(tmp_path / "same-report.png"))
        page.wait_for_timeout(350)
        page.keyboard.press("y")
        expect(page.get_by_role("status")).to_contain_text("Joined into one report")
        page.get_by_role("link", name="Inbox").click()
        expect(page.get_by_text("same report as an earlier upload")).to_be_visible()
        expect(page.get_by_text("amends an earlier report")).to_be_visible()
        browser.close()
    with db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM reports WHERE document_id = :d"),
                         {"d": demo["second_part"]}).scalar() == 0  # joined into the first part's report
        assert c.execute(text("SELECT count(*) FROM report_values WHERE status = 'already_shown'")).scalar() > 0
    assert verify_chain(db, settings.data_dir / "audit_anchor").ok
