"""Optional Chromium check. Set CAPTURE_DIR to save labelled fixture screenshots."""
import base64
import os
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import app
from node import hud_video
from tools.capture_fixture import fixture_state, init_js, serve


def wait(page, expression):
    for _ in range(100):
        if page.evaluate(expression):
            return
        page.wait_for_timeout(50)
    raise AssertionError(expression)


def frame_diff(page):
    """Decode existing WebMs in Chromium. No extra movie or binary fixture."""
    pack = hud_video.load(ROOT)
    assert len(pack) == 16
    for name, item in pack.items():
        count = page.evaluate("""async src => {
          const v = document.createElement('video');
          const wait = event => new Promise((resolve, reject) => {
            const timer=setTimeout(()=>reject(Error(event)),5000);
            v.addEventListener(event,()=>{clearTimeout(timer);resolve()},{once:true});
          });
          const ready = wait('loadeddata');
          v.muted=true; v.src=src; await ready;
          const c=document.createElement('canvas');
          c.width=96;c.height=96;
          const ctx=c.getContext('2d',{willReadFrequently:true});
          const data=()=>{ctx.drawImage(v,0,0,96,96);return ctx.getImageData(0,0,96,96).data};
          const first=data();
          let max=0;
          for(const f of [.13,.38,.61,.83]){
            const sought=wait('seeked');
            v.currentTime=v.duration*f; await sought;
            const frame=data();
            let n=0;
            for(let i=0;i<first.length;i+=4)
              if(Math.abs(first[i+1]-frame[i+1])>10)n++;
            max=Math.max(max,n);
          }
          return max;
        }""", item["clips"]["loop"])
        assert count > 10, (name, count)
        print("Frame difference", name, count, "of 9216 pixels")


def check(browser, port, width, height):
    page = browser.new_page(viewport=dict(width=width, height=height))
    errors = []
    page.on('pageerror', lambda error: errors.append(error))
    page.add_init_script(init_js(fixture_state({'pending': 0})))
    page.goto(f'http://127.0.0.1:{port}/')
    page.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
    wait(page, "hudVideo?.video.currentTime > 0.5 && hudHeadVideo?.video.currentTime > 0.5")
    for part in ('home', 'market', 'board', 'chat'):
        if part == 'market':
            page.evaluate("market.showModal()")
            page.locator("#nbControls").click()
            assert page.locator(".nb-kill").evaluate("e=>document.activeElement===e")
        if part == 'board':
            page.locator('#marketplaceDeck h3').filter(has_text='BOARD //').first.evaluate('e=>e.scrollIntoView()')
        if part == 'chat':
            page.evaluate('go("chat")')
        page.wait_for_timeout(500)
        assert page.evaluate("""()=>[document.documentElement, ...document.querySelectorAll(
             '#main,#home,#marketplaceDeck,#chat')].every(e=>e.scrollWidth<=e.clientWidth)"""), part
        if part == "market":
            assert page.locator("#theme").count() == 0
            for sel in (".nb-kill", ".nb-limits input"):
                for bounds in page.locator(sel).evaluate_all(
                        "nodes=>nodes.map(n=>n.getBoundingClientRect().toJSON())"):
                    assert 0 <= bounds["left"] and bounds["right"] <= width, bounds
                    if width == 1366:
                        assert 0 < bounds["top"] and bounds["bottom"] < height-80, bounds
        if os.getenv('CAPTURE_DIR'):
            page.screenshot(path=Path(os.environ['CAPTURE_DIR']) / f'motion-{part}-{width}.png')
    wav = base64.b64encode((ROOT / 'mya-03.wav').read_bytes()).decode()
    page.evaluate("""async src=>{
        const box=document.createElement('div');
        box.className='message';
        const audio=new Audio(src);
        box.append(audio);
        document.querySelector('#thread').append(box);
        VoiceWave.hook(audio);
        await audio.play();
    }""", 'data:audio/wav;base64,' + wav)
    wait(page, "!!document.querySelector('.voice-face') && hudHeadVideo.lips?.hidden===false")
    page.evaluate('VoiceWave.active.audio.pause()')
    wait(page, "!document.querySelector('.voice-face') && hudHeadVideo.lips.hidden")
    page.emulate_media(reduced_motion='reduce')
    wait(page, "hudVideo.state().phase==='static' && hudHeadVideo.state().phase==='static'")
    if width == 1366:
        frame_diff(page)
        await_result = page.evaluate("""async () => {
          const original=api.execute;
          let calls=0;
          api.execute=async()=>{calls++;throw Error('fixture rejection')};
          const run=()=>{document.querySelector('#ccCmd').value='approve';ccRun()};
          ccState.nodeb_board={pending:[]};
          run();
          const empty=document.querySelector('#ccOut').textContent;
          ccState.nodeb_board.pending=[{record_hash:'fixture'}];
          run();run();
          await new Promise(r=>setTimeout(r,0));
          api.execute=original;
          return [empty,calls,document.querySelector('#ccOut').textContent,boardBusy];
        }""")
        assert await_result[0].startswith("No pending") and await_result[1] == 1, await_result
        assert "unavailable" in await_result[2] and not await_result[3], await_result
    assert not errors, errors
    page.close()
    print(width, 'PASS fixture layout, loop playback, WAV response, pause, reduced motion')


if __name__ == '__main__':
    server, port = serve(app.html())
    try:
        with sync_playwright() as pl:
            browser = pl.chromium.launch(executable_path=os.getenv('CHROME'),
                args=['--autoplay-policy=no-user-gesture-required'])
            for size in [(1366, 768), (390, 844)]:
                check(browser, port, *size)
            browser.close()
    finally:
        server.shutdown()
