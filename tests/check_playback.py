"""Run with Python and Playwright Chromium. Only the WAV source is a fixture."""
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app

def wait(page, expression, arg=None):
    # Direct evaluation works under the desktop content security policy.
    for _ in range(160):
        if page.evaluate(expression, arg):
            return
        page.wait_for_timeout(50)
    raise AssertionError(expression)


with TemporaryDirectory() as folder, sync_playwright() as pl:
    app.WORK = Path(folder)
    bridge = app.Bridge()
    names = ['voice-local-170000000000%d.wav' % i for i in range(3)]
    for name in names:
        (app.WORK / name).write_bytes((app.ROOT / 'mya-03.wav').read_bytes())
    events = []

    def execute(d):
        if d['action'] == 'voiceNext':
            return dict(clip=app.voice_clip(app.WORK / names[0]), line=dict(volume=1))
        assert d['action'] in ('voiceAck', 'voiceControl')
        if d['action'] == 'voiceAck':
            events.append((d['filename'], d['event'], d['clipId']))
        return bridge.execute(d)

    b = pl.chromium.launch(executable_path=os.getenv('CHROME'),
        args=['--autoplay-policy=no-user-gesture-required'])
    p = b.new_page(viewport=dict(width=1366, height=768))
    p.set_default_timeout(8000)
    p.expose_function('executeFixture', execute)
    p.set_content(app.html())
    p.evaluate("""names=>{
        api={execute:window.executeFixture};
        renderHome({pending:1, briefing:['Fixture profile · original WAV']});
        window.clips=names.map(filename=>{
            const audio=new Audio();
            watchPlayback(audio,filename);
            return audio;
        });
        autoVoice();
    }""", names[1:])
    wait(p, "VoiceWave.level>0 && presenceRail.dataset.state==='alert'")
    assert p.evaluate("railState.textContent.includes('1 approval')")
    if os.getenv('CAPTURE'):
        p.screenshot(path=os.environ['CAPTURE'])
    p.click('#cutVoice', timeout=1000) if p.is_visible('#cutVoice') else p.evaluate('document.querySelector("#cutVoice").click()')
    wait(p, '!VoiceWave.speaking && !VoiceWave.active')
    p.evaluate("VoiceWave.acknowledgements")
    assert events[-1][1] == 'interrupt'
    assert not app.SPEECH.playing
    p.evaluate("src=>clips.forEach(a=>a.src=src)", bridge.preview())
    for i in (0, 1, 0):
        p.evaluate("i=>clips[i].play()", i)
        wait(p, 'i=>VoiceWave.active.audio===clips[i] && VoiceWave.level>0', arg=i)
        assert p.evaluate("""i=>{
          const a=clips[i];
          a.firstAnalyser ||= VoiceWave.analyser;
          return VoiceWave.analyser===a.firstAnalyser &&
              VoiceWave.analyser!==clips[1-i].firstAnalyser && VoiceWave.speaking;
        }""", i)
        p.evaluate("VoiceWave.acknowledgements")
        assert app.SPEECH.playing == names[i+1]
    p.evaluate("clips[0].currentTime=clips[0].duration-0.15")
    wait(p, '!VoiceWave.speaking')
    p.evaluate("VoiceWave.acknowledgements")
    assert events[-1][1]=='ended' and not app.SPEECH.playing
    assert len({e[2] for e in events if e[1]=='playing'})==4
    b.close()
    print("PASS briefing interrupt, approval visibility, A/B/A analyser and natural end")
