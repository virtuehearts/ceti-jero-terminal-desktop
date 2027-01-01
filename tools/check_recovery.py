"""Post-crash Chromium fixture. Feed a held task into the normal presence resolver."""
import tempfile
from pathlib import Path

from check_hud import OUT, app, fixture_state, init_js, measure, os, serve, sync_playwright, wait
from proof_soak import crashes


def main():
    OUT.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory() as temp:
        rows = crashes(Path(temp))
    server, port = serve(app.html())
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROME"))
            for name, row in rows.items():
                page = browser.new_page(viewport={"width":1366,"height":768})
                page.add_init_script(init_js(fixture_state(dict(pending=0, queued=0, running=0,
                    voice_speaking=False, mya_home=row["home"]))))
                page.goto(f"http://127.0.0.1:{port}/")
                page.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
                wait(page, "!!ccState && !!hudVideo && !!hudHeadVideo")
                page.evaluate("""()=>{
                  const tag=document.createElement('div');
                  tag.id='fixtureState';
                  tag.style.cssText='position:fixed;bottom:4px;right:8px;z-index:9999;background:black;color:white';
                  document.body.append(tag);
                }""")
                state = page.evaluate("derivePresenceState()")
                assert state in ("parked", "error"), state
                print(name, row["home"]["task_state"], flush=True)
                measure(page, "#ccPortraitStage", state, override=False)
                (OUT/(state+".png")).replace(OUT/(name+".png"))
                page.close()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
