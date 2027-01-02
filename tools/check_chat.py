"""Chat-only Chromium contracts. Synthetic conversation snapshots, no model or audio."""
from pathlib import Path
import os
import re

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
            latency_ms:20,retrieval:'fts-fallback',citations:text!=='Project notes.'?[]:['Genesis:1 · seed','memory/file.md:2 · curated · Project notes']}""",
           [status, text, done])
        page.fill('#prompt', 'What is in the notes?')
        page.click('#send')
        page.wait_for_timeout(160)

    send()
    out = Path(os.environ.get('CETI_CAPTURE_DIR', '../shots'))
    def shot(name):
        page.wait_for_timeout(220)
        assert js("document.body.scrollWidth<=innerWidth && thread.scrollWidth<=thread.clientWidth")
        assert js("Array.from(document.images).filter(i=>i.getAttribute('src')).every(i=>i.complete && i.naturalWidth)")
        assert js("document.getElementById('send').getBoundingClientRect().bottom<=innerHeight")
        page.screenshot(path=out/f'chat-{width}-{name}.png')

    shot("collapsed")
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
    page.focus('#prompt')
    page.keyboard.press('Shift+Enter')
    assert '\n' in page.input_value('#prompt')
    js("document.getElementById('prompt').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',isComposing:true}))")
    assert page.input_value('#prompt'), 'IME Enter consumed'
    long = 'A small change can make a long reply easier to follow. '*86
    js("text=>window.response={...sample,state:'streaming',text,id:2,done:false}", long)
    page.fill('#prompt', 'Walk me through the changes.')
    page.keyboard.press('Enter')
    page.wait_for_timeout(650)
    assert js("document.activeElement.id==='prompt'")
    js("window.partial=document.querySelector('.assistant:last-child .reply-body'); document.getElementById('thread').scrollTop=20")
    js("response.text+=' Next.'")
    page.wait_for_timeout(160)
    assert js("partial.isConnected && document.getElementById('thread').scrollTop<35")
    page.click('#jumpLatest')
    shot("streaming")
    assert page.get_attribute("#presenceRail","data-state") == "thinking"
    before = js("partial.textContent")
    assert len(before)>=4000 and (long+' Next.').startswith(before)
    page.click('#stop')
    page.wait_for_timeout(55)
    assert js("partial.isConnected && !document.getElementById('route').disabled")
    assert js("partial.textContent").startswith(before)
    assert 'stopped' in page.inner_text('.assistant:last-child')
    send(text='Next question.')
    assert 'Next question.' in page.inner_text('.assistant:last-child')
    assert js("document.activeElement.id==='prompt'")
    assert page.get_attribute('#presenceRail','data-state') == 'idle'
    send('parked', 'Parked for Jero. Nothing executed.')
    assert page.get_attribute('#presenceRail','data-state') == 'parked'
    assert js("document.querySelector('.assistant:last-child img').src===ASSETS.headWorried")
    shot("parked")
    page.emulate_media(reduced_motion='reduce')
    page.wait_for_timeout(300)
    assert not page.locator('#ccHeadStage video.on').count()
    assert js("chatLevel({speaking:true,enabled:true,analyser:{},rms:.024})===0")
    assert js("chatLevel({speaking:true,enabled:true,analyser:{},rms:.025})===.025")
    assert js("chatLevel({speaking:true,enabled:true,rms:.1})===0")
    send("local model offline — deterministic mode", "Offline fallback.")
    assert page.get_attribute('#presenceRail','data-state') == 'offline'
    assert 'No other provider' in page.inner_text('#chatSetup')
    assert rect('send')['y']+rect('send')['height'] <= page.viewport_size['height']
    shot("offline")
    for state in ('invalid configuration','off'):
        js("state=>{brainState={state};document.getElementById('route').onchange()}",state)
        assert page.is_disabled('#send')
        assert 'Home' in page.inner_text('#chatSetup') and 'Review & save' in page.inner_text('#chatSetup')
        assert not page.locator('#chatSetup a').count()
    page.click('#openChatSettings')
    assert page.is_visible('#useChat')
    js("go('chat')")
    # Sample each injected voice state in the same browser task. The HUD
    # refreshes from the real (silent) analyser between Playwright calls.
    unavailable, muted, ready, speaking, silent = js("""() => {
        const label = () => document.getElementById("chatVoice").innerText;
        const status = (tts_always_on, muted) => {
            syncVoice({tts_always_on, muted});
            return label();
        };
        const sampleLevel = rms => {
            updateChatVoice({speaking:true, enabled:true, analyser:{}, rms});
            return label();
        };
        return [status(false,false), status(true,true), status(true,false),
                sampleLevel(.125), sampleLevel(0)];
    }""")
    assert "Voice unavailable — text only" in unavailable
    assert "muted" in muted
    assert "Voice on" in ready
    assert "Fixture audio · Speaking · RMS" in speaking
    assert "Speaking" not in silent
    js("brainState=sample;document.getElementById('route').onchange()")
    js("window.startEpoch=voiceEpoch;window.pywebview.api.execute=async a=>{if(a.interrupt)window.wasCut=true;return {}};true")
    send("streaming","Still writing.",False)
    page.click("#chatCut")
    assert js("voiceEpoch===startEpoch+1 && window.wasCut && brainActive")
    page.click("#stop")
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
