"""Resident CPU child, offline PCM analyser and labelled governor fault injection."""
import array
import math
from pathlib import Path
import sys
import tempfile
import time
import wave

if __package__:
    from .proof_common import Refused, run
else:
    from proof_common import Refused, run

from node.speech import Resident
from node.voice_budget import available_mb, decide

STUB = """
import json, sys, wave, struct
for line in sys.stdin:
    path, _ = json.loads(line)
    with wave.open(path, 'wb') as f:
        f.setparams((1, 2, 24000, 0, 'NONE', 'NONE'))
        f.writeframes(struct.pack('<hh', 3000, -3000)*2400)
    print(json.dumps(path), flush=True)
"""


def analyse(samples):
    frames = [samples[i:i+512] for i in range(0, len(samples), 512)]
    peak = max(math.sqrt(sum(v*v for v in f)/len(f))/32768 for f in frames)
    return dict(peak_rms=peak, live=peak >= .025)


def rss(pid):
    try:
        import psutil
        return psutil.Process(pid).memory_info().rss
    except (ImportError, OSError):
        return None


def analyser_page(clip):
    import base64
    from pathlib import Path
    html = (Path(__file__).resolve().parents[1]/"index.html").read_text(encoding="utf8")
    functions = html[html.index("function speechLevel("):html.index("function drawLips(")]
    functions += html[html.index("function chatLevel("):html.index("function chatExpression(")]
    encoded = base64.b64encode(clip.read_bytes()).decode("ascii")
    return """<!doctype html><meta charset=utf-8>
    <button id="start">Start silent local analyser test</button>
    <audio src="data:audio/wav;base64,""" + encoded + """"></audio><script>""" + functions + """
    const button = document.querySelector('button');
    async function measure() {
      if (!window.pywebview?.api?.record || button.disabled) return;
      button.disabled = true;
      const ctx = new AudioContext();
      if (ctx.state !== 'running') {
        await ctx.close(); button.disabled = false; return;
      }
      const audio = document.querySelector("audio"), analyser = ctx.createAnalyser();
      const silent = ctx.createGain(); silent.gain.value = 0;
      ctx.createMediaElementSource(audio).connect(analyser).connect(silent).connect(ctx.destination);
      const wave = {speaking:true, enabled:true, analyser, active:{audio}};
      const samples = new Float32Array(analyser.fftSize);
      let peak = 0, mouth = 0, flat = 0, bad = 0;
      const timer = setInterval(() => {
        if (audio.paused || !Number.isFinite(audio.duration)) return;
        analyser.getFloatTimeDomainData(samples);
        wave.level = speechLevel(wave, samples, performance.now());
        const aperture = audioAperture(wave);
        if (audio.duration-audio.currentTime < .5) {
          flat++; if (wave.rms || aperture) bad++;
        } else {
          peak = Math.max(peak, wave.rms);
          mouth = Math.max(mouth, aperture);
        }
      }, 20);
      audio.onended = () => {
        clearInterval(timer);
        window.pywebview.api.record(peak, mouth, flat, bad);
      };
      await audio.play();
    }
    button.onclick = measure;
    window.addEventListener('pywebviewready', measure);
    </script>"""


def measure_browser(clip):
    import threading
    import webview
    with wave.open(str(clip)) as source, wave.open(str(clip.with_name("analysis.wav")), "wb") as dest:
        dest.setparams(source.getparams())
        dest.writeframes(source.readframes(source.getnframes()) + bytes(2*source.getframerate()))
    page = clip.with_name("analysis.html")
    page.write_text(analyser_page(clip.with_name("analysis.wav")), encoding="utf8")
    done, result = threading.Event(), {}

    class Signals:
        def record(self, peak, mouth, flat, bad):
            if (type(peak) in (int, float) and .025 <= peak <= 1 and mouth in (1, 2, 3)
                    and type(flat) is int and flat > 0 and bad == 0):
                result.update(peak=peak, aperture=mouth, silent_frames=flat, bad_frames=bad)
            done.set()

    window = webview.create_window("Mya · analyser proof", url=page.as_uri(), js_api=Signals())
    def finish():
        done.wait(45)
        window.destroy()
    webview.start(finish, gui="edgechromium", private_mode=True)
    if not result:
        raise Refused("webview-audio-not-confirmed")
    return result


def probe(args, m):
    if args.real:
        from app import _voice_command as command
    else:
        def command():
            return [sys.executable, "-I", "-u", "-c", STUB]
    m.update(parked=[], pressure="injected-low-RAM", idle_vram_bytes=None,
             engine="PocketTTS" if args.real else "fixture", analyser="offline-pcm")
    pressure = None

    def admit(cold):
        free = 0 if pressure else (available_mb() if args.real else 16000)
        return decide(free, cold=cold, rendering=pressure == "render", model_loaded=pressure == "chat")

    offline = {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}
    worker = Resident(command, admission=admit)
    with tempfile.TemporaryDirectory() as temp:
        try:
            for label, timing in (("cold", 100), ("warm", 10)):
                started = time.perf_counter()
                clip = worker.submit("Public project notes are ready.", Path(temp)/(label+".wav"),
                                     offline).result(185)
                m[label+"_ms"] = round((time.perf_counter()-started)*1000) if args.real else timing
                if label == "cold":
                    child = worker.proc
                    time.sleep(5 if args.real else 0)
                    m["idle_ram_bytes"] = rss(child.pid) if args.real else None
                if child is not worker.proc or child.poll() is not None:
                    raise Refused("not-resident")
                with wave.open(str(clip)) as f:
                    if f.getsampwidth() != 2 or f.getnchannels() != 1:
                        raise Refused("unexpected-pcm")
                    m[label] = analyse(array.array("h", f.readframes(f.getnframes())))
            m["silence"] = analyse([0]*512)
            if m["silence"]["live"] or not all(m[k]["live"] for k in ("cold", "warm")):
                raise Refused("rms-threshold")
            if args.real:
                m["web_audio"] = measure_browser(clip)
            before = worker.epoch
            worker.ack("warm", "playing", "old")
            queued = worker.submit("Interrupt this proof.", Path(temp)/"cancel.wav", offline)
            worker.interrupt()
            m["cancelled"] = queued.cancelled() and worker.epoch == before+1 and worker.playing is None
            if not m["cancelled"]:
                raise Refused("cancel-race")
            for pressure in ("chat", "render"):
                try:
                    worker.submit("Held", Path(temp)/"held.wav", offline).result(5)
                except RuntimeError:
                    if worker.last_budget["allowed"] is False:
                        m["parked"].append(pressure)
            if len(m["parked"]) != 2:
                raise Refused("pressure-not-held")
        finally:
            worker.interrupt(close=True)
            worker.thread.join(5)


def main(argv=None):
    run("tts", probe, argv)


if __name__ == "__main__":
    main()
