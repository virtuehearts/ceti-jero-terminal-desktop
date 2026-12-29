"""Optional Chromium fixture. Real desktop bridge, temporary identity, fixture provider."""
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import app
from node.autonomy import Writing
from node.identity import Identity
from tools.capture_fixture import fixture_state, init_js, serve


def check(browser, port, width, height, root):
    root.mkdir()
    key = Identity.load_or_create(root / "fixture.dat")
    runner = Writing(root, key)
    bridge = app.Bridge()

    def first(*_):
        runner.configure()
        return "01   Load local chat\n02   Check your provider and limits\n03   Queue a short brief"

    with patch.object(app, "NODE_ROOT", root), patch.object(app, "load_identity", return_value=key), \
            patch.object(app, "writing_reply", side_effect=first):
        page = browser.new_page(viewport=dict(width=width, height=height))
        errors = []
        page.on("pageerror", lambda error: errors.append(error))
        page.add_init_script(init_js(fixture_state({"pending": 0})))
        page.expose_function("fixtureWriting", bridge.writing)
        page.goto(f"http://127.0.0.1:{port}/")
        page.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
        page.wait_for_timeout(800)
        page.evaluate("""() => {
          window.pywebview.api.writing=window.fixtureWriting;
          for(const id of ['opsDrawer','ccOps','writing']) document.getElementById(id).open=true;
          const tag=document.createElement("div");
          tag.style.cssText="position:fixed;top:0;left:0;right:0;z-index:99999;background:#0b2a3a;color:#9fe8ff;font:12px monospace;padding:5px 10px";
          tag.textContent="FIXTURE  /  Paused after outline · no GPU call";
          document.body.appendChild(tag);
        }""")
        page.get_by_text("Choose a call limit", exact=False).first.wait_for(timeout=5000)
        page.locator("[data-wr=enable]").click(timeout=5000)
        page.get_by_text("Queue a brief to start.", exact=False).first.wait_for(timeout=5000)
        page.locator("#wrBrief").fill("Outline a first-run guide for the terminal.")
        page.locator("[data-wr=queue]").click(timeout=5000)
        page.locator("[data-wr=run]").click(timeout=5000)
        page.locator("#wrStatus").filter(has_text="PAUSED").wait_for(timeout=5000)
        box = page.locator("#writing")
        box.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
        page.wait_for_timeout(350)
        assert box.evaluate("e=>e.scrollWidth<=e.clientWidth")
        assert runner.status()["task"]["calls"] == 1
        assert not errors, errors
        if os.getenv("CAPTURE_DIR"):
            page.screenshot(path=Path(os.environ["CAPTURE_DIR"]) / f"writing-{width}.png")
        print(width, "PASS enabled, queued, stopped at checkpoint, no panel overflow")
        page.close()


if __name__ == "__main__":
    server, port = serve(app.html())
    try:
        with sync_playwright() as pl, TemporaryDirectory() as folder:
            browser = pl.chromium.launch(executable_path=os.getenv("CHROME"))
            for w, h in [(1366, 768), (390, 844)]:
                check(browser, port, w, h, Path(folder) / str(w))
            browser.close()
    finally:
        server.shutdown()
