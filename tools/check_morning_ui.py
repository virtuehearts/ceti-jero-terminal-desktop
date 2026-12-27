"""Run real desktop HTML in Chromium with an explicitly labelled fixture bridge.

Usage: python tools/check_morning_ui.py [output-dir]
No account, model, GPU, TTS, or desktop service is used. The API fixture
returns no audio; the test checks the request's exact queue id, not speech.
"""
import os
from pathlib import Path
import shutil
import sys
from playwright.sync_api import sync_playwright
from capture_fixture import fixture_state, init_js, serve, BROKEN_JS

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs/screenshots"
OUT.mkdir(parents=True, exist_ok=True)

BRIDGE = """
(() => {
  const f=window.__fixture, api=window.pywebview.api;
  f.calls=[]; f.seq=100;
  api.briefing=async () => {
    const voice=f.dashboard.voice;
    const line={seq:++f.seq,state:voice.muted?"muted":"queued"};
    f.calls.push({action:"briefing",seq:line.seq});
    return {lines:f.cc.briefing,voice:{...voice},voice_line:line,command_center:f.cc};
  };
  const execute=api.execute;
  api.execute=async d=>{
    f.calls.push(d);
    if(d.action==="voiceControl"){
      if("muted" in d) f.dashboard.voice.muted=f.cc.voice_muted=d.muted;
      if("always_on" in d) f.dashboard.voice.tts_always_on=f.cc.voice_on=d.always_on;
      return {...f.dashboard.voice};
    }
    if(d.action==="voiceNext")return {line:null,clip:null};
    return execute(d);
  };
})();
"""


def main():
    import app

    failures = []
    count = 0
    srv, port = serve(app.html())
    def check(name, passed):
        nonlocal count
        count += 1
        assert passed, name
        print("PASS", name)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE")
            or shutil.which("chromium") or None, args=["--no-sandbox"])
        for w,h in ((1366,768),(390,844)):
            page = browser.new_page(viewport={"width":w,"height":h})
            page.on("pageerror",lambda e:failures.append(str(e)))
            page.on("response",lambda r:failures.append(str(r.status)+" "+r.url) if r.status>=400 else None)
            page.add_init_script(init_js(fixture_state())+BRIDGE)
            page.goto(f"http://127.0.0.1:{port}/")
            page.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
            page.wait_for_function("document.querySelectorAll('.status-pill').length===4")
            page.wait_for_timeout(450)
            prefix=str(w)
            check(prefix+" portrait loaded",page.locator("#ccPortrait").evaluate("(i)=>i.naturalWidth>0 && !!i.offsetParent"))
            check(prefix+" rail portrait hidden",not page.locator("#ccMyaHead").is_visible())
            check(prefix+" no broken images",not page.evaluate(BROKEN_JS))
            check(prefix+" no horizontal overflow",page.evaluate("document.documentElement.scrollWidth<=innerWidth && document.querySelector('#home').scrollWidth<=document.querySelector('#home').clientWidth+1"))
            check(prefix+" four status pills",page.locator(".status-pill").count()==4)
            check(prefix+" status grid",page.locator("#plainStatus").evaluate("(e)=>getComputedStyle(e).gridTemplateColumns.split(' ').length")==(4 if w==1366 else 2))
            check(prefix+" approval tone",page.locator(".status-pill").nth(3).get_attribute("data-level")=="warn")
            check(prefix+" 44px targets",page.locator(".status-pill,.helper-main,.helper-dismiss,#helperSnooze,#ccVox,#readBriefing").evaluate_all("(es)=>es.every(e=>{const r=e.getBoundingClientRect();return r.width>=44 && r.height>=44})"))
            check(prefix+" one helper, three numbered cards",page.locator("#morningHelper .helper-key").all_text_contents()==["[1]","[2]","[3]"])
            check(prefix+" ops closed",not page.locator("#opsDrawer").evaluate("(e)=>e.open"))
            check(prefix+" helper reasons visible",page.locator(".helper-option .why").first.is_visible())
            check(prefix+" quick-create drawer closed",not page.locator("#ccCreate").evaluate("(e)=>e.open"))
            check(prefix+" quick-create summary",page.locator("#ccCreate > summary").inner_text()=="CREATE // QUICK-CREATE WORKBENCH — tap to open")
            check(prefix+" voice ready label",page.locator("#heroWaveLabel").inner_text()=="MYA-03 VOICE — IDLE · READY" and page.locator("#railWaveLabel").inner_text()=="VOICE · READY")
            if w==1366:
                check("desktop drawers above fold",page.evaluate("['#ccCreate > summary','#opsDrawer > summary'].every(q=>{const r=document.querySelector(q).getBoundingClientRect();return r.top>=0 && r.bottom<=document.querySelector('#home').getBoundingClientRect().bottom})"))
            # Label screenshots in the pixels, without altering the application's layout.
            page.evaluate("""t=>{const d=document.createElement('div');d.id='fixtureLabel';
              d.style.cssText='position:fixed;bottom:0;right:0;z-index:99999;background:#0b2a3a;color:#9fe8ff;font:12px monospace;padding:4px 8px';
              d.textContent=t;document.body.append(d)}""",f"FIXTURE · {w}×{h} · no live services")
            page.screenshot(path=str(OUT/f"morning-{w}-fixture.png"))
            if w==390:
                page.locator("#morningHelper").evaluate("(e)=>e.scrollIntoView({block:'start'})")
                page.screenshot(path=str(OUT/"morning-390-actions-fixture.png"))
            # Direct actions and poll-safe focus, without invoking protected execution.
            page.locator(".helper-main").first.focus()
            page.wait_for_timeout(1800)
            check(prefix+" focus survives poll",page.locator(".helper-main").first.evaluate("(e)=>e===document.activeElement"))
            page.locator("#helperSnooze").click()
            check(prefix+" snooze hides choices",not page.locator("#helperChips").is_visible())
            page.locator("#helperSnooze").click()
            check(prefix+" resume shows choices",page.locator(".helper-main").count()==3)
            page.locator(".helper-dismiss").first.click()
            check(prefix+" dismiss removes one",page.locator(".helper-main").count()==2)
            page.locator("#ccCmd").focus()
            page.keyboard.press("1")
            check(prefix+" typing does not navigate",page.locator("#home").is_visible())
            page.locator("#helperSnooze").focus()
            page.keyboard.press("1")
            check(prefix+" shortcut focuses choice without activating",page.locator(".helper-main").first.evaluate("(e)=>e===document.activeElement") and page.locator("#home").is_visible())
            page.keyboard.press("Enter")
            check(prefix+" Enter opens destination",page.locator("#tasks").is_visible() and page.locator("#sidebarHelper #helperCard").count()==1)
            page.locator("#nhome").click()
            page.locator(".status-pill").nth(1).click()
            check(prefix+" cloud key pill opens connections without execution",page.locator("#settings").is_visible() and not page.evaluate("window.__fixture.calls.some(c=>c.action==='vaultStatus')"))
            page.locator("#nhome").click()
            page.locator("#opsDrawer > summary").click()
            check(prefix+" ops drawer opens",page.locator("#opsDrawer").evaluate("(e)=>e.open"))
            page.locator("#opsDrawer > summary").click()
            page.locator("#ccVox").click()
            page.wait_for_function("document.querySelector('#ccVox').getAttribute('aria-pressed')==='true'")
            check(prefix+" mute disables briefing",page.locator("#readBriefing").is_disabled())
            page.wait_for_function("document.querySelector('#heroWaveLabel').textContent.includes('MUTED')")
            check(prefix+" voice muted label",page.locator("#railWaveLabel").inner_text()=="VOICE · MUTED")
            page.locator("#nvoice").click()
            check(prefix+" Voice panel reflects mute",page.locator("#muteVoice").get_attribute("aria-pressed")=="true")
            page.locator("#muteVoice").click()
            page.wait_for_function("document.querySelector('#muteVoice').getAttribute('aria-pressed')==='false'")
            page.locator("#nhome").click()
            check(prefix+" home reflects unmute",not page.locator("#readBriefing").is_disabled())
            page.wait_for_function("document.querySelector('#heroWaveLabel').textContent==='MYA-03 VOICE — IDLE · READY'")
            page.locator("#readBriefing").click()
            page.wait_for_function("document.querySelector('#voiceFeedback').textContent==='Briefing playback not completed.'")
            check(prefix+" exact system briefing requested",page.evaluate("""()=>{
              const calls=window.__fixture.calls;
              const b=calls.filter(c=>c.action==='briefing').at(-1);
              const c=calls.filter(c=>c.action==='voiceNext').at(-1);
              return c.kind==='system' && c.seq===b.seq;
            }"""))
            check(prefix+" no false playback claim",page.locator("#voiceFeedback").inner_text()=="Briefing playback not completed.")
            page.close()
        # Quiet fixture gives real proposal cards. Research is editable, not sent.
        quiet=fixture_state({"pending":0,"queued":0,"running":0,"next_schedule":None,
                             "links":{"whatsapp":"paired","drive":"not paired"}})
        page=browser.new_page(viewport={"width":1366,"height":768})
        page.add_init_script(init_js(quiet)+BRIDGE)
        page.goto(f"http://127.0.0.1:{port}/")
        page.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
        page.wait_for_selector(".helper-main")
        check("quiet proposal badge",page.locator(".helper-badge").first.inner_text()=="PROPOSE")
        page.locator("#nlab").click()
        page.wait_for_selector('[data-chip="research"]')
        check("research draft badge",page.locator('[data-chip="research"] .helper-badge').inner_text()=="DRAFT")
        page.locator('[data-chip="research"]').click()
        check("draft opens editable form",page.locator("#home").is_visible() and page.locator("#ccCreate").evaluate("(e)=>e.open") and page.locator("#createKind").input_value()=="research" and page.locator("#createText").input_value()=="")
        check("draft does not propose",not page.evaluate("window.__fixture.calls.some(c=>c.action==='quickCreate')"))
        check("no page errors",not failures)
        page.close()
        browser.close()
    srv.shutdown()
    print(f"{count} checks passed; no live audio, no Windows/GPU.")
    return 0


if __name__=="__main__":
    sys.exit(main())
