"""Capture 1366 x 768 chat evidence with the real bridge and disposable HTTP fixtures."""
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

from playwright.sync_api import sync_playwright
from capture_fixture import fixture_state, init_js, serve

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from test_local_chat import LocalChat
import app


def wait_for(page, expression, arg=None):
    # Playwright 1.51 wait_for_function evaluates strings inside the page.
    deadline = time.monotonic() + 8
    while not page.evaluate(expression, arg):
        if time.monotonic() >= deadline:
            raise TimeoutError("Desktop fixture condition timed out")
        page.wait_for_timeout(50)


def capture(browser, port, case):
    fixture = LocalChat()
    fixture.setUp()
    page = browser.new_page(viewport={"width": 1366, "height": 768})
    try:
        bridge = fixture.configure(timeout=15)
        if case == "streaming":
            fixture.pieces = ["Jero, darknet.ca has been yours since November 2002. ",
                              "That’s in the Genesis seed."]
            fixture.resume.clear()
        else:
            fixture.code = 503
        errors = []
        page.set_default_timeout(8000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.expose_function("desktopChat", bridge.conversation)
        page.add_init_script(init_js(fixture_state()) + """
            window.pywebview.api.conversation = (op,args) => window.desktopChat(op,args);
            window.pywebview.api.persist = async copy => {window.savedChat = !!copy.messages?.Genesis};
        """)
        page.goto(f"http://127.0.0.1:{port}/")
        page.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
        wait_for(page, '()=>document.querySelector("#route").value==="Genesis"')
        page.click("#nchat")

        def send(text, expected):
            page.fill("#prompt", text)
            page.click("#send")
            wait_for(page, 's=>document.querySelector("#chatMeta").textContent.includes(s)',
                                   arg=expected)

        send("When did I start darknet.ca?" if case == "streaming" else "What can you do?", case)
        wait_for(page, """()=>{const f=document.querySelector('.brain-face');
            return f && f.naturalWidth && f.offsetWidth}""")
        page.evaluate("""()=>{
            const d=document.createElement('div');
            d.style.cssText='position:fixed;top:0;left:0;right:0;z-index:99999;background:#0b2a3a;color:#9fe8ff;font:12px monospace;padding:3px 10px';
            d.textContent='FIXTURE   /   MYA LOCAL CHAT    ·    desktop bridge + loopback HTTP fixture    ·    no weights or GPU inference';
            document.body.appendChild(d);
        }""")
        print(page.locator("#chatMeta").inner_text())
        page.screenshot(path=Path(os.getenv("CETI_CAPTURE_DIR", ROOT / "docs/screenshots")) / f"chat-{case}.png")
        if case == "streaming":
            page.click("#stop")
            wait_for(page, '()=>document.querySelector("#chatMeta").textContent.includes("stopped")')
            assert fixture.disconnect.wait(2)
        send("publish this", "parked")
        send("research CETI", "proposed")
        page.evaluate("persist()")
        assert page.evaluate("window.savedChat") is False
        page.get_by_text("Review in Home", exact=True).click()
        assert page.input_value("#homeGoal") == "research CETI"
        assert not errors, errors
    finally:
        fixture.doCleanups()
        page.close()


if __name__ == "__main__":
    server, port = serve(app.html())
    try:
        with sync_playwright() as pl, patch.object(app.VOICE, "enqueue", return_value=None):
            browser = pl.chromium.launch(executable_path=os.getenv("CHROME"))
            for case in ("streaming", "offline"):
                capture(browser, port, case)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
