"""Capture 1366 x 768 chat evidence with the real bridge and disposable HTTP fixtures."""
import os
from pathlib import Path
import sys
from unittest.mock import patch

from playwright.sync_api import sync_playwright
from capture_fixture import fixture_state, init_js, serve

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from test_local_chat import LocalChat
import app


def capture(browser, port, case):
    fixture = LocalChat()
    fixture.setUp()
    page = browser.new_page(viewport={"width": 1366, "height": 768})
    try:
        bridge = fixture.configure(timeout=15)
        fixture.pieces = ["Jero has built darknet.ca since November 2002. [seed]"]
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
        page.wait_for_function('document.querySelector("#route").value==="Genesis"')
        page.evaluate("""()=>{
            const d=document.createElement('div');
            d.style.cssText='position:fixed;top:0;left:0;right:0;z-index:99999;background:#0b2a3a;color:#9fe8ff;font:12px monospace;padding:3px 10px';
            d.textContent='FIXTURE   /   MYA    ·    synthetic desktop state + loopback fixture    ·    no weights or GPU inference';
            document.body.appendChild(d);
        }""")
        if case == "suggests":
            page.wait_for_selector("#morningHelper .helper-option")
            page.wait_for_function('document.querySelector("#ccPortrait").naturalWidth > 0')
            print(page.locator("#morningHelper").inner_text())
        else:
            page.click("#nchat")
            page.fill("#prompt", "When did I start darknet.ca?")
            page.click("#send")
            page.locator("#chatMeta", has_text="online").wait_for()
            page.wait_for_selector(".brain-face")
        page.screenshot(path=ROOT / "docs/screenshots" / f"persona-{case}.png")
        assert not errors, errors
    finally:
        fixture.doCleanups()
        page.close()


if __name__ == "__main__":
    server, port = serve(app.html())
    try:
        with sync_playwright() as pl, patch.object(app.VOICE, "enqueue", return_value=None):
            browser = pl.chromium.launch(executable_path=os.getenv("CHROME"))
            for case in ('suggests', 'chat'):
                capture(browser, port, case)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
