"""Capture two Home snapshots during a controlled loopback fixture, without weights."""
import os
from pathlib import Path
import sys
import threading

from playwright.sync_api import sync_playwright
from capture_fixture import fixture_state, init_js, serve, PORTRAIT_JS

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from test_model_caller import LocalHTTP, plan
from test_thinking_loop import FAIL, LOW, URL, draft
import app


def render(browser, port, home, phase):
    data = home.status()
    assert data["thinking"]["phase"] == phase
    data["fixture"] = True
    page = browser.new_page(viewport={"width": 1366, "height": 1100})
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    try:
        page.add_init_script(init_js(fixture_state({"mya_home": data})))
        page.goto(f"http://127.0.0.1:{port}/")
        page.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
        page.wait_for_function('s=>document.querySelector("#homeThinking").innerText.includes(s)',
                               arg=phase.upper(), timeout=10000)
        page.evaluate("""()=>{
            const d=document.createElement('div');
            d.style.cssText='position:fixed;top:0;left:0;right:0;z-index:99999;background:#0b2a3a;color:#9fe8ff;font:12px monospace;padding:4px 10px';
            d.textContent='FIXTURE   /   MYA HOME    ·    loopback HTTP fixture    ·    no weights or GPU inference';
            document.body.appendChild(d);
        }""")
        page.wait_for_function("document.querySelector('#ccPortrait').naturalWidth > 0", timeout=8000)
        portrait = page.evaluate(PORTRAIT_JS)
        assert portrait["visible"] and portrait["complete"] and not errors, errors
        print(page.locator("#homeThinking").inner_text(), portrait)
        page.screenshot(path=ROOT / "docs/screenshots" / f"thinking-{phase}.png")
    finally:
        page.close()


def capture(browser, port):
    fixture = LocalHTTP()
    fixture.setUp()
    waiting, release = threading.Event(), threading.Event()

    def answer(body):
        if len(fixture.calls) == 4:
            waiting.set()
            release.wait(45)
            return LOW
        return [plan(), FAIL, draft(URL)][len(fixture.calls)-1]

    try:
        home = fixture.home()
        fixture.content = answer
        thread = threading.Thread(target=lambda: home.goals.heartbeat(dispatch_fn=home._dispatch_goal))
        thread.start()
        try:
            assert waiting.wait(20)
            render(browser, port, home, "check")
        finally:
            release.set()
            thread.join(60)
        assert not thread.is_alive() and not home.queue.entries()
        render(browser, port, home, "parked")
    finally:
        fixture.doCleanups()


if __name__ == "__main__":
    server, port = serve(app.html())
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.environ.get("CHROME"))
            capture(browser, port)
            browser.close()
    finally:
        server.shutdown()
