"""Optional Chromium check. Set CAPTURE_DIR to save labelled fixture screenshots."""
import base64
import os
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import app
from tools.capture_fixture import fixture_state, init_js, serve


def wait(page, expression):
    for _ in range(100):
        if page.evaluate(expression):
            return
        page.wait_for_timeout(50)
    raise AssertionError(expression)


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
            page.locator('#marketplaceDeck').evaluate('e=>e.scrollIntoView()')
        if part == 'board':
            page.locator('#marketplaceDeck h3').filter(has_text='BOARD //').first.evaluate('e=>e.scrollIntoView()')
        if part == 'chat':
            page.evaluate('go("chat")')
        page.wait_for_timeout(500)
        assert page.evaluate("""()=>[document.documentElement, ...document.querySelectorAll(
             '#main,#home,#marketplaceDeck,#chat')].every(e=>e.scrollWidth<=e.clientWidth)"""), part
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
