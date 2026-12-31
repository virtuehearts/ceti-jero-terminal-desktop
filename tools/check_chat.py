"""Chat-only Chromium contracts. Synthetic conversation snapshots, no model or audio."""
from pathlib import Path
import os
import re
from unittest.mock import patch

from playwright.sync_api import sync_playwright
from capture_fixture import fixture_state, init_js, serve
import app


def check(page, width):
    js = page.evaluate
    page.set_default_timeout(4000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda e: errors.append(e.text) if e.type == "error" else None)
    page.add_init_script(init_js(fixture_state()) + """
      window.sample = {model:'fixture-9b', provider:'ollama', state:'configured · untested'};
      window.pywebview.api.conversation = async (op,args) => {
        if(op==='status') return sample;
        if(op==='stop') return {...response,done:true,state:'stopped'};
        return window.response;
      };
    """)
    page.goto(f"http://127.0.0.1:{port}/")
    js("window.dispatchEvent(new Event('pywebviewready'))")
    page.locator('#nchat').click()
    page.locator('#chatMeta[data-brain]').wait_for()
    page.wait_for_timeout(250)
    for name in ('thread', 'sidebarHelper', 'presenceRail', 'prompt','send'):
        print(width, name, page.locator('#'+name).bounding_box(), flush=True)

    def send(status='online', text='Project notes.', done=True):
        js("""([state,text,done])=>window.response={...sample,id:1,state,text,done,tokens:8,
            latency_ms:20,retrieval:'fts-fallback',citations:['Genesis:1 · seed','memory/file.md:2 · curated · Project notes']}""",
           [status, text, done])
        page.fill('#prompt', 'What is in the notes?')
        page.click('#send')
        page.wait_for_timeout(160)

    send()
    out = Path(os.environ.get('CETI_CAPTURE_DIR', '../shots'))
    page.screenshot(path=out/f'chat-{width}-collapsed.png')
    badge = page.inner_text('#chatMeta')
    print(badge, errors, flush=True)
    assert 'fixture reply — no model' in badge
    assert not re.search(r'\b[A-Z]{2,}\s+[A-Z]{2,}\b', badge)
    assert page.locator('.assistant details:not([open])').count() == 1
    assert '20 ms' in page.text_content('.assistant details')
    assert page.inner_text('.assistant .source-line') == 'From: Genesis seed · Project notes'
    rect = lambda name: page.locator('#'+name).bounding_box()
    assert rect('thread')['width'] > (1090 if width==1366 else 330)
    assert rect('thread')['height'] >= 160
    assert not rect('sidebarHelper') and rect('presenceRail')
    assert rect('send')['y']+rect('send')['height'] <= page.viewport_size['height']
    assert rect('thread')['y']+rect('thread')['height'] <= rect('prompt')['y']
    page.click('#chatSuggestions')
    assert rect('sidebarHelper')
    page.click('#chatSuggestions')
    assert not rect('sidebarHelper')
    assert js("document.body.scrollWidth<=innerWidth")
    assert not errors, errors


if __name__ == '__main__':
    server, port = serve(app.html())
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ.get("CHROME"))
            for w, h in ((1366, 768), (390, 844)):
                p = browser.new_page(viewport=dict(width=w, height=h))
                check(p, w)
                p.close()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
