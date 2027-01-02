"""Measure rendered HUD pixels in a labelled Chromium fixture, never live telemetry."""
import io
import json
import os
from pathlib import Path
import sys

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app
from capture_fixture import fixture_state, init_js, serve

OUT = Path(os.getenv("CETI_CAPTURE_DIR", "proof/hud"))
STATES = ("idle", "thinking", "checking", "speaking", "listening",
          "parked", "error", "alert", "empty_queue", "offline", "unknown")


def wait(page, condition):
    for _ in range(120):
        if page.evaluate(condition):
            return
        page.wait_for_timeout(50)
    raise AssertionError((condition, page.evaluate("[hudVideo?.state(),hudHeadVideo?.state()]")))


def measure(page, target, state, override=True):
    stage = page.locator(target)
    still = state == "unknown"
    if override:
        page.evaluate("s=>window.__setPresenceState(s)", state)
    wait(page, "[hudVideo,hudHeadVideo].every(h=>h.state().phase==='static')" if still else
         "[hudVideo,hudHeadVideo].every(h=>h.state().phase==='loop' && h.state().on && "
         "h.video.readyState>=2 && !h.video.paused && h.video.currentTime>0.32)")
    stage.scroll_into_view_if_needed()
    page.wait_for_timeout(310)
    page.evaluate("""s=>document.getElementById('fixtureState').textContent=
        'Fixture · '+s+(s==='unknown'?' · idle static fallback':' · loop')+' · no audio'""", state)
    info = stage.evaluate("""e=>{
      const v=e.querySelector('video'), i=e.querySelector('img');
      return [getComputedStyle(v).opacity,getComputedStyle(i).opacity,
        i.naturalWidth,v.dataset.key,v.getVideoPlaybackQuality().totalVideoFrames];
    }""")
    assert info[2] and info[:2] == (["0","1"] if still else ["1","0"]), (state, info)
    if not still:
        assert info[3] == page.evaluate("([s,i])=> (i?'heads/':'portrait/')+HUD_POSES[s][i]",
                                        [state, 0 if target == '#ccPortraitStage' else 2])
    r = stage.bounding_box()
    assert r and r["width"] > 40 and r["height"] > 40 and r["y"] >= 0 and r["y"]+r["height"] <= 769, r
    bbox = tuple(round(v) for v in (r["x"],r["y"],r["x"]+r["width"],r["y"]+r["height"]))

    def crop(raw):
        return Image.open(io.BytesIO(raw)).convert("RGB").crop(bbox)

    first = crop(page.screenshot())
    for _ in range(1 if still else 4):
        page.wait_for_timeout(710)
        raw = page.screenshot()
        diff = ImageChops.difference(first, crop(raw))
        red, green, blue = diff.split()
        changed = sum(ImageChops.lighter(red, ImageChops.lighter(green, blue)).histogram()[11:])
        if changed > 10:
            break
    assert changed <= 2 if still else changed > 10, (state, target, changed)
    if not still:
        assert stage.locator('video').evaluate('v=>v.getVideoPlaybackQuality().totalVideoFrames') > info[4]
    if target == "#ccPortraitStage":
        (OUT / f"{state}.png").write_bytes(raw)
    print(state, target, changed, flush=True)
    return changed


def check(browser, port):
    page = browser.new_page(viewport={"width":1366, "height":768}, reduced_motion="no-preference")
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script(init_js(fixture_state({"pending":0})))
    page.goto(f"http://127.0.0.1:{port}/")
    page.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
    wait(page, "!!ccState && !!hudVideo && !!hudHeadVideo")
    page.evaluate("""()=>{
      const tag=document.createElement('div');
      tag.id='fixtureState';
      tag.style.cssText='position:fixed;bottom:2px;right:8px;z-index:9999;background:#08202c;color:#9fe8ff;padding:5px;font:14px monospace';
      document.body.append(tag);
    }""")
    moving = "[hudVideo,hudHeadVideo].every(h=>h.state().on && !h.video.paused)"
    paused = """[hudVideo,hudHeadVideo].every(h=>h.state().phase==='static') &&
        Array.from(document.querySelectorAll('video')).every(v=>v.paused) &&
        ['ccPortrait','ccMyaHead'].every(id=>getComputedStyle(document.getElementById(id)).opacity==='1')"""
    wait(page, moving)
    page.emulate_media(reduced_motion="reduce")
    wait(page, paused)
    page.emulate_media(reduced_motion="no-preference")
    wait(page, moving)
    page.evaluate("go('settings')")
    assert page.locator("#reduceHud").count() == 1
    page.click("#reduceHud")
    wait(page, paused)
    page.emulate_media(reduced_motion="reduce")
    page.click("#reduceHud")
    wait(page, paused)
    page.emulate_media(reduced_motion="no-preference")
    wait(page, moving)
    page.evaluate("go('home')")
    print("Both motion controls passed", flush=True)
    results = {}
    for tab, target in (("home","#ccPortraitStage"),("world","#ccHeadStage")):
        page.evaluate("tab=>go(tab)", tab)
        results[tab] = {state:measure(page,target,state) for state in STATES}
    # Damage one real video source, then refuse the codec on a different pose.
    warnings = []
    page.on("console", lambda m: warnings.append(m.text)
            if m.type == "warning" and m.text.startswith("HUD clip unavailable") else None)
    page.evaluate("go('home')")
    page.evaluate("window.__setPresenceState('idle')")
    wait(page, moving)
    page.evaluate("hudVideo.video.src='data:video/webm;base64,AAAA'")
    for key in ("standing", "parked"):
        if key == "parked":
            page.evaluate("()=>{hudVideo.video.canPlayType=()=>'';window.__setPresenceState('parked')}")
        wait(page, """hudVideo.state().phase==='static' && hudVideo.video.paused &&
            !hudVideo.video.hasAttribute('src') && hudHeadVideo.state().on &&
            getComputedStyle(document.getElementById('ccPortrait')).opacity==='1'""")
        page.evaluate("()=>{for(let i=0;i<10;i++)window.__syncMya()}")
        page.wait_for_timeout(550)
        assert page.evaluate("!hudVideo.video.hasAttribute('src') && !hudVideo.state().on")
        assert sum('portrait/' + key in m for m in warnings) == 1, warnings
    print("Decoder and unsupported codec fell back once each", flush=True)
    assert not errors, errors
    (OUT/"frames.json").write_text(json.dumps(results, indent=2))
    page.close()


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    server, port = serve(app.html())
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROME"))
            check(browser, port)
            from check_emotions import check as check_emotions
            check_emotions(browser, OUT / "emotions")
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
