"""Synthetic desktop state, real signed settings, fixture confirmation."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from capture_fixture import fixture_state, init_js, serve
from playwright.sync_api import sync_playwright
import app
from node.identity import Identity
from node.mya_home import MyaHome

with TemporaryDirectory() as directory, sync_playwright() as pw:
    root = Path(directory)
    home = MyaHome(root, Identity.load_or_create(root / "fixture.dat"), fixture=True)
    modal = SimpleNamespace(create_confirmation_dialog=lambda *_: True)
    browser = pw.chromium.launch(executable_path=os.environ["CHROME"])
    server, port = serve(app.html())
    try:
        with patch.object(app, "HOME", home), patch.object(app, "NODE_ROOT", root), \
                patch.object(app, "window", modal, create=True):
            bridge = app.Bridge()
            page = browser.new_page(viewport={"width": 1366, "height": 768})
            page.set_default_timeout(7000)
            page.expose_function("saveLocal", bridge.local_settings)
            page.expose_function("chatLocal", bridge.conversation)
            page.expose_function("readHome", bridge.home)
            page.add_init_script(init_js(fixture_state()) + """
                window.pywebview.api.local_settings = window.saveLocal;
                window.pywebview.api.conversation = window.chatLocal;
                window.pywebview.api.home = window.readHome;
            """)
            page.goto(f"http://127.0.0.1:{port}/")
            page.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
            page.click("#localChoices summary")
            page.check("#usePlanner")
            page.check("#useThinking")
            page.check("#useChat")
            page.fill("#localModel", "fixture-local")
            page.click("#applyLocal")
            page.locator("#localNotice", has_text="Signed settings").wait_for()
            page.wait_for_function('()=>document.querySelector("#route").value==="Genesis"')
            assert home.model_caller.self_check and bridge._conversation.caller.port == 11434
            page.evaluate("""()=>{
                document.querySelector("#localChoices").scrollIntoView({block:"end"});
                const label=document.createElement("div");
                label.style.cssText="position:fixed;top:0;left:0;right:0;z-index:99999;background:#0b2a3a;color:#9fe8ff;font:13px monospace;padding:4px";
                label.textContent="FIXTURE / LOCAL CONTROLS · synthetic state and consent · no model loaded";
                document.body.appendChild(label);
            }""")
            page.screenshot(path="docs/screenshots/home-routes.png")
    finally:
        server.shutdown()
        server.server_close()
        browser.close()
