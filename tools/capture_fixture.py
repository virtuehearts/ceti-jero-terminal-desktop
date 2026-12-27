"""Fixture screenshot capture (labelled, no desktop bridge).

Usage: python tools/capture_fixture.py OUTDIR [LABEL] [state_json_overrides]

Renders exactly what the desktop window renders: app.html() with every
asset inlined as a data URI. The pre-0.11.14 harness lived outside the
repo, did its own *_URI token replacement (dead since 0.11.8 moved
index.html to real relative paths) and served from /tmp, so every
relative asset 404'd and screenshots shipped with a blank portrait.
This harness fails loud instead: any HTTP >=400, any visible broken
image, or a blank hero portrait exits nonzero and names the culprit.
"""
import http.server
import json
import os
import sys
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def fixture_state(overrides=None):
    from node import command_center as ccmod, helper as helpermod

    skills = []
    skills_dir = os.path.join(ROOT, "skills")
    for d in sorted(os.listdir(skills_dir)):
        p = os.path.join(skills_dir, d, "SKILL.md")
        if os.path.exists(p):
            meta = {}
            for line in open(p).read().split("---")[1].strip().splitlines():
                k, _, v = line.partition(":")
                meta[k.strip()] = v.strip()
            skills.append({"name": meta.get("name", d),
                           "version": meta.get("version", "1"),
                           "description": meta.get("description", ""),
                           "triggers": [], "permissions": [],
                           "enabled": True, "source": "bundled",
                           "signed": True})
    state = {
        "pending": 1, "queued": 2, "running": 0,
        "heartbeat_label": "2m ago", "heartbeat_stale": False,
        "next_schedule": "morning-research (daily)",
        "loop_label": "Persistent loop wired · heartbeat 2m ago · 42 ticks this session.",
        "loop": {"loop": "wired", "ticks": 42},
        "ledger_height": 128, "ledger_ok": True,
        "identity_status": "present", "node_id": "[fixture profile]",
        "fingerprint": "[fixture profile]",
        "voice_on": True, "voice_muted": False, "voice_speaking": False,
        "voice_queued": 0,
        "machines": [], "swap_label": "swap: idle (fixture)",
        "models_loaded": {"heretic-9b": False, "heretic": False,
                          "gemma-vision": None, "moss": False,
                          "embeddinggemma": None},
        "quota": None, "lora_label": "jtpixel LoRA: training (fixture)",
        "hardware_preset": "balanced", "hardware_probe": {},
        "gallery_images": 0, "gallery_sidecars": 0, "workers": [],
        "projects": [{"id": "jero-terminal",
                      "name": "Jero Terminal — The Source",
                      "kind": "renpy", "status": "active",
                      "workspace": "[fixture workspace]",
                      "work": ["chapter edits", "art renders"]}],
        "skills": skills, "skills_count": len(skills),
        "github_label": "GitHub: not paired",
        "dev_label": "Jero Terminal repo: point me at it in Missions",
        "links": {"whatsapp": "not paired", "drive": "not paired"},
        "last_decision": "",
        "remote_label": "Remote: node-to-node ready · tunnel off (fixture)",
        "branch_label": "Desktop full branch · Android lite branch",
    }
    if overrides:
        state.update(overrides)
    state["briefing"] = ccmod.briefing_lines(state)
    state["suggestions"] = ccmod.suggestions(state)
    state["helper"] = helpermod.all_screens(state)
    state["model_label"] = "Running locally (heretic-9b · RTX 3060 · 6 GB) [fixture]"
    state["vault_label"] = "Vault: active (keys hidden from model) [fixture]"
    state["plain_status"] = ccmod.plain_status(state)
    state["plain_status_pills"] = ccmod.plain_status_pills(state)
    state["panels"] = ccmod.panels(state)
    return state


def init_js(state):
    fixture = {"cc": state, "dashboard": {
        "jobs": [], "plan": "fixture profile", "paused": False,
        "progress": "Ready · fixture profile", "memories": [],
        "identity": {"status": "present", "node_id": "[fixture profile]",
                     "fingerprint": "[fixture profile]",
                     "public_key": "[fixture]"},
        "voice": {"tts_always_on": True, "muted": False,
                  "speaking": False, "queued": 0},
        "command_center": state}}
    return """
window.__fixture = %s;
window.pywebview = {api: {
  load: async () => ({theme: "sun", messages: {}}),
  briefing: async () => ({lines: window.__fixture.cc.briefing,
    voice: {tts_always_on: true, muted: false, speaking: false, queued: 0},
    command_center: window.__fixture.cc}),
  dashboard: async () => window.__fixture.dashboard,
  metrics: async () => "fixture profile",
  poll: async () => "Ready", persist: async () => {},
  manage: async () => ({ok: true}), stop: async () => {},
  preview: async () => "",
  execute: async (d) => {
    if (d.action === "voiceNext") return {ok: true, clip: null};
    if (d.action === "voiceAck") return {ok: true};
    if (d.action === "musicPresetList") return {ok: true, presets: []};
    if (d.action === "whatsappStatus") return {ok: true, paired: false, label: "not paired (fixture)"};
    if (d.action === "remoteStatus") return {ok: true, label: window.__fixture.cc.remote_label};
    return {ok: true};
  },
}};
""" % json.dumps(fixture)


def serve(html):
    """Serve the rendered page from memory; nothing resolves via /tmp."""
    body = html.encode("utf8")

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/favicon.ico":
                self.send_response(204)
                self.end_headers()
            elif self.path in ("/", "/index.html"):
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_response(404)
                self.end_headers()

        def log_message(self, *args):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


BROKEN_JS = """() => [...document.images]
  .filter(i => i.offsetParent && i.complete && i.naturalWidth === 0)
  .map(i => i.id || i.src.slice(-60))"""

# Single-portrait rule (Neon morning spec): desktop home shows the
# hero portrait, mobile shows only the presence-rail head. Either
# visible loaded portrait passes; none visible fails loud.
PORTRAIT_JS = """() => { for (const id of ['ccPortrait','ccMyaHead','railAvatar']) {
    const p = document.getElementById(id);
    if (p && p.offsetParent && p.naturalWidth)
      return {visible: true, naturalWidth: p.naturalWidth,
              complete: p.complete, id}; }
  const p = document.getElementById('ccPortrait');
  return p ? {visible: false, naturalWidth: p.naturalWidth,
              complete: p.complete} : null; }"""


def main(argv):
    out = argv[1]
    label = argv[2] if len(argv) > 2 else "FIXTURE"
    overrides = json.loads(argv[3]) if len(argv) > 3 else None
    os.makedirs(out, exist_ok=True)

    import app  # the real desktop render, assets inlined

    state = fixture_state(overrides)
    srv, port = serve(app.html())

    from playwright.sync_api import sync_playwright

    errors, failed, shots = [], [], []

    def shot(page, name, text):
        page.evaluate("""(t) => { let d = document.getElementById('fixtureLabel');
          if (!d) { d = document.createElement('div'); d.id='fixtureLabel';
            d.style.cssText='position:fixed;top:0;left:0;right:0;z-index:99999;background:#0b2a3a;color:#9fe8ff;font:12px monospace;padding:4px 10px';
            document.body.append(d); } d.textContent=t; }""", text)
        page.wait_for_timeout(350)
        path = os.path.join(out, name)
        page.screenshot(path=path)
        shots.append(path)
        print("shot", name, os.path.getsize(path))

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.path.expanduser(
                "~/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome"),
            args=["--no-sandbox"])
        for tag, w, h in [("1366", 1366, 768), ("390", 390, 844)]:
            page = browser.new_page(viewport={"width": w, "height": h})
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console",
                    lambda m: errors.append(m.text) if m.type == "error" else None)
            page.on("response",
                    lambda r: failed.append(f"{r.status} {r.url}")
                    if r.status >= 400 else None)
            page.on("requestfailed",
                    lambda r: failed.append(f"failed {r.url}"))
            page.add_init_script(init_js(state))
            page.goto(f"http://127.0.0.1:{port}/")
            page.wait_for_timeout(600)
            page.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
            page.wait_for_timeout(1200)
            portrait = page.evaluate(PORTRAIT_JS)
            print(tag, "portrait", portrait)
            if not portrait or not portrait["visible"] \
                    or portrait["naturalWidth"] == 0:
                errors.append(f"{tag} hero portrait blank: {portrait}")
            broken = page.evaluate(BROKEN_JS)
            if broken:
                errors.append(f"{tag} broken visible images: {broken}")
            base = f"FIXTURE PROFILE · {label} · {w}x{h} · "
            shot(page, f"{tag}-00-home.png", base + "WORKBENCH / COMMAND CENTER")
            if tag == "1366":
                for nav, name, text in [
                        ("nchat", "01-chat", "CHAT"),
                        ("ntasks", "02-missions", "MISSIONS / QUEUE"),
                        ("nvoice", "03-voice", "VOICE"),
                        ("nsettings", "04-connections", "CONNECTIONS / REMOTE"),
                        ("nreference", "05-skills-desk", "SKILLS & DESK"),
                        ("nworld", "06-world", "JERO WORLD"),
                        ("ncanvas", "07-images", "IMAGES"),
                        ("nstudio", "08-studio-editor", "STUDIO / WYSIWYG EDITOR")]:
                    try:
                        page.evaluate(f"document.getElementById('{nav}').click()")
                        page.wait_for_timeout(700)
                        notice = page.evaluate(
                            "({hidden: document.getElementById('notice').hidden,"
                            " text: document.getElementById('notice').textContent})")
                        if not notice["hidden"] and notice["text"]:
                            errors.append(f"{name} error banner: {notice['text']}")
                        broken = page.evaluate(BROKEN_JS)
                        if broken:
                            errors.append(f"{name} broken visible images: {broken}")
                        if name == "08-studio-editor":
                            page.evaluate("document.getElementById('wysiwyg').scrollIntoView()")
                            page.wait_for_timeout(400)
                        shot(page, f"{tag}-{name}.png", base + text)
                    except Exception as e:
                        print("nav fail", nav, e)
                        errors.append(f"nav {nav}: {e}")
            if tag == "1366":
                # DEC theme + first-run states (Neon verification)
                page.evaluate("document.getElementById('nhome').click()")
                page.wait_for_timeout(400)
                page.evaluate("""() => { const t = document.getElementById('theme');
                  t.value = 'dec'; t.dispatchEvent(new Event('change')); }""")
                page.wait_for_timeout(400)
                shot(page, f"{tag}-08-home-dec.png", base + "HOME / DEC THEME")
                page.evaluate("""() => { const t = document.getElementById('theme');
                  t.value = 'sun'; t.dispatchEvent(new Event('change'));
                  try { localStorage.removeItem('firstRunDismissed'); } catch(e) {}
                  document.getElementById('firstRun').hidden = false; }""")
                page.wait_for_timeout(400)
                shot(page, f"{tag}-09-first-run.png", base + "FIRST RUN")
            overflow = page.evaluate(
                "Math.max(0, document.documentElement.scrollWidth - innerWidth)")
            print(tag, "h-overflow", overflow)
            page.close()
        browser.close()
    srv.shutdown()
    print("FAILED RESPONSES", failed)
    print("ERRORS", errors)
    print("SHOTS", len(shots))
    if failed or errors:
        print("CAPTURE FAILED — do not ship these screenshots")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
