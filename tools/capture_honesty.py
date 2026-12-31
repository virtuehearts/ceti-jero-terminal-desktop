"""Chromium fixture with a real cancelled skill prompt. No Windows proof."""
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from node.loop import Notifier
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright
from capture_fixture import fixture_state, init_js, serve
import app
from node import skills
from node.autonomy_stop import DesktopChannel
from node.identity import Identity
from node.skill_review import approve

with TemporaryDirectory() as folder, sync_playwright() as pw:
    root = Path(folder)
    identity = Identity.load_or_create(root / "fixture.dat")
    skills.create_skill(root, "read-notes", "Read public project notes",
                        body="Read the project notes. List open questions.\nAsk before proposing any work.",
                        permissions=["read"], identity=identity)
    prompts = []
    try:
        approve(root, "read-notes", identity, DesktopChannel(),
                lambda title, msg: prompts.append([title, msg]) or False)
    except ValueError as exc:
        assert str(exc) == "Approval cancelled"
    browser = pw.chromium.launch(executable_path=os.environ.get("CHROME"))
    server, port = serve(app.html())
    try:
        page = browser.new_page(viewport={"width": 1366, "height": 768})
        loop = SimpleNamespace(notifier=Notifier(history_path=root / "fixture.sqlite"))
        def control(value):
            with patch.object(app, "LOOP", loop):
                return app.Bridge.notice_switch(None, value)
        page.expose_function("controlNotices", control)
        page.add_init_script(init_js(fixture_state()) +
                             "window.pywebview.api.notice_switch = window.controlNotices;")
        page.goto(f"http://127.0.0.1:{port}/")
        page.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
        page.locator("#ccPortraitStage").wait_for(state="visible", timeout=7000)
        page.evaluate("""([title, text]) => {
            const label = document.createElement('div');
            label.id='fixtureLabel';
            label.style.cssText='position:fixed;inset:0 0 auto;z-index:99999;background:#0b2a3a;color:#9fe8ff;font:13px monospace;padding:5px';
            label.textContent='FIXTURE / CANCELLED REVIEW · actual prompt, browser preview only · no native Windows dialog';
            const preview = document.createElement('div');
            preview.id='skillPreview';
            preview.style.cssText='position:fixed;right:34px;top:180px;z-index:99990;width:480px;white-space:pre-wrap;overflow-wrap:anywhere;background:#102131;color:#cbecff;border:1px solid #76f6c7;padding:24px;font:15px/1.6 monospace';
            preview.textContent=title+'\\n\\n'+text;
            document.body.append(label,preview);
        }""", prompts[0])
        if not Path("docs/screenshots/skill-review.png").exists():
            page.screenshot(path="docs/screenshots/skill-review.png")
        page.evaluate("""() => {
            document.getElementById('skillPreview').remove();
            document.getElementById('fixtureLabel').textContent =
              'FIXTURE / HOME · live switch on temporary storage · no external delivery';
        }""")
        page.get_by_role("button", name="Stop loop notices").click(timeout=8000)
        page.get_by_role("button", name="Resume loop notices").wait_for(timeout=5000)
        assert loop.notifier.stopped()
        page.evaluate("""() => {
            for (let p=document.getElementById("myaHome"); p; p=p.parentElement) p.scrollTop=0;
        }""")
        page.wait_for_timeout(400)
        assert page.locator("#noticeSwitch").bounding_box()["y"] < 710
        page.screenshot(path="docs/screenshots/notice-stop.png")
    finally:
        server.shutdown()
        server.server_close()
        browser.close()
