"""Mya's-home fixture screenshot sequence (labelled fixture).

States are driven through the real MyaHome runtime (signed steps,
queue, park, desktop approve, resume, receipt) with fixture
fetch/render, then rendered through the real index.html home panel
via capture_fixture's harness. Usage:
  python tools/capture_home_sequence.py OUTDIR
"""
import copy
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))


def home_states():
    from node import policy
    from node.dispatch import SignedDispatch
    from node.identity import Identity
    from node.ledger import Ledger
    from node.mya_home import MyaHome
    from node.transport import RepoTransport

    root = tempfile.mkdtemp(prefix="mya-home-sequence-")
    from pathlib import Path
    root = Path(root)
    identity = Identity.load_or_create(root / "fixture.dat")
    pol = policy.load_policy()
    pol["trusted_approvers"]["jero"] = [identity.node_id]
    pol["trusted_approvers"]["mya"] = [identity.node_id]
    captured = {}

    def fetch(url):
        captured["running"] = copy.deepcopy(home.status())
        return "fixture source: endurance notes [fixture]"

    def render_queue(payload):
        captured["resumed"] = copy.deepcopy(home.status())
        return {"queued_images": payload["images"],
                "queue": "fixture RTX/MOSS queue"}

    dispatch = SignedDispatch(
        identity, RepoTransport(root), policy=pol,
        ledger=Ledger(root / "node-state" / "ledger.jsonl"))
    home = MyaHome(root, identity, dispatch=dispatch, policy=pol,
                   fetch=fetch, render_queue=render_queue, fixture=True)
    states = []
    home.enable()
    states.append(("01-idle-home", "IDLE HOME", home.status()))
    steps = [
        {"kind": "research",
         "payload": {"goal": "research endurance, schedule a daily "
                             "check, render a banner [fixture]",
                     "urls": ["https://example.com/endurance"]},
         "cost": {"minutes": 5, "tool_calls": 1, "tokens": 100}},
        {"kind": "schedule",
         "payload": {"goal": "daily endurance check [fixture]",
                     "action": "create", "name": "daily-endurance",
                     "schedule_kind": "daily", "time": "09:00"},
         "cost": {"minutes": 5, "tool_calls": 1, "tokens": 100}},
        {"kind": "render",
         "payload": {"goal": "render a banner [fixture]",
                     "prompt": "CETI banner [fixture]", "images": 2},
         "cost": {"minutes": 10, "tool_calls": 1, "tokens": 100,
                  "images": 2, "gpu_hours": 0.5}},
    ]
    home.enqueue_goal(
        "research endurance, schedule a daily check, render a banner "
        "[fixture]", steps=steps)
    states.append(("02-goal-queued", "GOAL QUEUED", home.status()))
    parked = home.tick()["status"]
    states.append(("03-step-running", "STEP RUNNING",
                   captured["running"]))
    states.append(("04-parked-approval", "PARKED APPROVAL", parked))
    done = home.approve_current()["status"]
    states.append(("05-resumed", "RESUMED AFTER DESKTOP APPROVAL",
                   captured["resumed"]))
    states.append(("06-completed-receipt", "COMPLETED WITH RECEIPT",
                   done))
    return states


def main(argv):
    out = argv[1]
    os.makedirs(out, exist_ok=True)
    import app
    from capture_fixture import (BROKEN_JS, PORTRAIT_JS, fixture_state,
                                 init_js, serve)
    from playwright.sync_api import sync_playwright

    states = home_states()
    srv, port = serve(app.html())
    errors, shots = [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.path.expanduser(
                "~/.cache/ms-playwright/chromium-1248/"
                "chrome-linux64/chrome"),
            args=["--no-sandbox"])
        for name, label, home_status in states:
            state = fixture_state({"mya_home": home_status})
            page = browser.new_page(viewport={"width": 1366,
                                              "height": 1700})
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.add_init_script(init_js(state))
            page.goto(f"http://127.0.0.1:{port}/")
            page.wait_for_timeout(600)
            page.evaluate(
                "window.dispatchEvent(new Event('pywebviewready'))")
            page.wait_for_timeout(1200)
            portrait = page.evaluate(PORTRAIT_JS)
            if not portrait or not portrait["visible"]:
                errors.append(f"{name} portrait blank: {portrait}")
            broken = page.evaluate(BROKEN_JS)
            if broken:
                errors.append(f"{name} broken images: {broken}")
            overflow = page.evaluate(
                "Math.max(0, document.documentElement.scrollWidth"
                " - innerWidth)")
            if overflow:
                errors.append(f"{name} h-overflow {overflow}")
            panel = page.evaluate(
                "document.getElementById('myaHome').textContent")
            if "MYA'S HOME" not in panel:
                errors.append(f"{name} home panel missing")
            # Keep Mya's portrait and the home panel in one frame.
            page.evaluate("window.scrollTo(0, 0)")
            page.wait_for_timeout(400)
            page.evaluate("""(t) => { let d =
              document.getElementById('fixtureLabel');
              if (!d) { d = document.createElement('div');
                d.id = 'fixtureLabel';
                d.style.cssText = 'position:fixed;top:0;left:0;right:0;'
                  + 'z-index:99999;background:#0b2a3a;color:#9fe8ff;'
                  + 'font:12px monospace;padding:4px 10px';
                document.body.append(d); }
              d.textContent = t; }""",
                f"FIXTURE · MYA'S HOME · {label} · 1366x1700")
            page.wait_for_timeout(300)
            path = os.path.join(out, name + ".png")
            page.screenshot(path=path)
            shots.append(path)
            print("shot", path, os.path.getsize(path),
                  "task", home_status.get("task_state"),
                  "presence", (home_status.get("presence") or {})
                  .get("state"))
            page.close()
        browser.close()
    srv.shutdown()
    print("ERRORS", errors)
    print("SHOTS", len(shots))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
