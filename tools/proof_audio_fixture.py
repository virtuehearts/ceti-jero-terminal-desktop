"""Chromium fixture only. Exercise the same analyser page with tone and silence."""
import math
import os
from pathlib import Path
import struct
import tempfile
import wave

from playwright.sync_api import sync_playwright

from proof_tts_residency import analyser_page


def main():
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
        clip = Path(folder)/"fixture.wav"
        with wave.open(str(clip), "wb") as audio:
            audio.setparams((1, 2, 24000, 0, "NONE", "NONE"))
            tone = (struct.pack("<h", int(3200*math.sin(i*.25))) for i in range(24000))
            audio.writeframes(b"".join(tone)+bytes(48000))
        path = clip.with_suffix(".html")
        path.write_text(analyser_page(clip), encoding="utf8")
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROME"))
        try:
            page = browser.new_page()
            page.add_init_script("window.pywebview={api:{record:(...a)=>window.answer=a}}")
            page.goto(path.as_uri())
            page.click("button")
            page.wait_for_function("!!window.answer", timeout=15000)
            peak, aperture, flat, bad = page.evaluate("window.answer")
            print("Chromium tone fixture", peak, aperture, flat, bad)
            if not (.025 <= peak <= 1 and aperture > 0 and flat > 0 and bad == 0):
                raise RuntimeError("Bad analyser fixture")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
