"""Chromium fixture. Real desktop document and chat bridge, disposable model endpoint."""
import json
import os
from pathlib import Path
import tempfile
from capture_fixture import serve
from unittest.mock import patch

from playwright.sync_api import sync_playwright
from capture_local_chat import LocalChat, app, fixture_state, init_js, wait_for

CASES = {
    "neutral": ["idle"], "joy": ["idle", "", 0, "done"],
    "sadness": ["error"], "anger": ["idle", "policy_refused"],
    "surprise": ["alert"], "fear": ["parked"], "disgust": ["idle", "withheld"],
    "smug": ["idle", "", 0, "verified"], "confused": ["idle", "conflict"],
    "excited": ["thinking", "", 0, "started"], "worried": ["alert", "", 1],
    "shy": ["idle", "", 0, "greeting"], "tired": ["idle", "", 0, "", True],
    "determined": ["thinking"], "mischievous": ["idle", "", 0, "suggestion"],
    "love": ["idle", "", 0, "thanks"],
}


def check(browser, out):
    out.mkdir(exist_ok=True, parents=True)
    fixture = LocalChat()
    fixture.setUp()
    page = browser.new_page(viewport={"width": 1366, "height": 768})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(9000)
    try:
        bridge = fixture.configure(timeout=30)
        fixture.resume.clear()
        page.expose_function("desktopChat", bridge.conversation)
        page.add_init_script(init_js(fixture_state({"pending": 0, "running": 0})) + """
        window.pywebview.api.conversation=(op,args)=>window.desktopChat(op,args);
        """)
        with tempfile.TemporaryDirectory() as folder:
            page.goto(app.desktop_url(folder))
            page.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
            wait_for(page, '()=>document.querySelector("#route").value==="Genesis"')
            page.evaluate("""()=>{
              const tag=document.createElement('div');
              tag.style.cssText='position:fixed;right:5px;bottom:4px;z-index:99999;background:#ffd176;color:#10212a;font:bold 12px monospace;padding:4px';
              tag.textContent='FIXTURE / NO MODEL OR AUDIO';
              document.body.append(tag);
            }""")
            page.locator("#vnBox canvas.vn-head").wait_for()
            page.screenshot(path=out/"fixture-home.png")
            server, port = serve(app.html())
            frames = browser.new_page()
            frames.goto(f"http://127.0.0.1:{port}/")
            result = frames.evaluate("""async cases=>{
              const ctx=document.createElement('canvas').getContext('2d');
              ctx.canvas.width=ctx.canvas.height=224;
              const results={};
              for(const [name,args] of Object.entries(cases)){
                const img=new Image();
                img.src='assets/emotions/'+name+'.webp';
                await img.decode();
                function frame(t){
                  paintEmotion(ctx,img,name,t,0);
                  return new Uint32Array(ctx.getImageData(0,0,224,224).data.buffer);
                }
                const zero=frame(0);
                const delta=t=>frame(t).reduce((n,p,i)=>n+(p!==zero[i]),0);
                results[name]=[emotionFor(...args),delta(3000),delta(6000),delta(5999)];
              }
              return results;
            }""", CASES)
            frames.close()
            server.shutdown()
            server.server_close()
            print("Fixture [selected, diff 3s, diff 6s, diff 5999ms]", result, flush=True)
            for name, (selected, moving, seam, near) in result.items():
                assert selected == name and moving > 500 and seam == 0 and near < moving, name
            (out/"fixture-frames.json").write_text(json.dumps(result, indent=2))
            page.click("#nchat")
            page.fill("#prompt", "When did I start darknet.ca?")
            page.click("#send")

            def capture(name, tag):
                face = page.locator(f'#emotionFace[data-emotion="{name}"]')
                face.wait_for()
                face.scroll_into_view_if_needed()
                box = face.bounding_box()
                assert box["width"] > 40 and box["height"] > 40 and box["y"] >= 0, box
                page.screenshot(path=out/f"fixture-{tag}.png")

            capture("excited", "send")
            capture("determined", "working")
            page.set_viewport_size({"width": 390, "height": 844})
            capture("determined", "narrow")
            page.set_viewport_size({"width": 1366, "height": 768})
            fixture.resume.set()
            capture("joy", "done")
            page.emulate_media(reduced_motion="reduce")
            wait_for(page, '()=>document.querySelector("#railMood").textContent.includes("still")')
            pixels = page.locator("#emotionFace").screenshot()
            page.wait_for_timeout(250)
            assert pixels == page.locator("#emotionFace").screenshot()
            assert not errors, errors
    finally:
        print("Fixture page errors", errors)
        fixture.doCleanups()
        page.close()


if __name__ == "__main__":
    with sync_playwright() as pw, patch.object(app.VOICE, "enqueue", return_value=None):
        browser = pw.chromium.launch(executable_path=os.getenv("CHROME"))
        check(browser, Path(os.getenv("CETI_CAPTURE_DIR", "proof/hud/emotions")))
        browser.close()
