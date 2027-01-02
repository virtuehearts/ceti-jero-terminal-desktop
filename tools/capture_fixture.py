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


_HOME_FIXTURE = None


def home_fixture_state():
    """Idle Mya's-home state from the real runtime, labelled fixture."""
    global _HOME_FIXTURE
    if _HOME_FIXTURE is None:
        import tempfile
        from node.identity import Identity
        from node.mya_home import MyaHome
        root = tempfile.mkdtemp(prefix="mya-home-fixture-")
        home = MyaHome(root, Identity.load_or_create(
            os.path.join(root, "fixture.dat")), fixture=True,
            fetch=lambda url: "fixture source text")
        home.enable()
        _HOME_FIXTURE = home.status()
    return _HOME_FIXTURE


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
        "mya_home": home_fixture_state(),
    }
    if overrides:
        state.update(overrides)
    state["sysop"] = {"name": "Jero", "asked": True,
                      "needs_name": False}
    state["sysop_name"] = "Jero"
    state["briefing"] = ccmod.briefing_lines(state)
    state["suggestions"] = ccmod.suggestions(state)
    state["helper"] = helpermod.all_screens(state)
    if not (overrides and "model_label" in overrides):
        state["model_label"] = ("Running locally (Qwen3.5-9B (heretic) "
                                "· RTX 3060 · 6 GB) [fixture]")
    state["vault_label"] = "Vault: active (keys hidden from model) [fixture]"
    from node import nodeb_auto as _na
    _cfg = _na.default_config()
    _cfg.update({"auto_scan": True, "auto_bid": True})
    state["nodeb"] = {
        "status": "connected", "node_id": "hubfixture0001",
        "fingerprint": "HUB-FIXT-URE0", "rail": "SIMULATED",
        "label": "SIMULATED sats — not Bitcoin [fixture]",
        "sim_balance_sats": 46500, "escrow_held_sats": 3500,
        "earned_sats": 3500, "spent_sats": 1000, "settled_jobs": 2,
        "bindings_active": 1, "open_jobs": 2, "bids": 1,
        "jobs": [
            {"job_id": "job-fixture-1", "state": "BIDDING",
             "post": {"title": "Pixel banner, CETI style [fixture]",
                      "spec": "Family palette, scanlines, PNG + source",
                      "job_type": "image", "budget_min_sats": 1000,
                      "budget_max_sats": 5000}, "bids": []},
            {"job_id": "job-fixture-2", "state": "POSTED",
             "post": {"title": "Research: LND hold invoices [fixture]",
                      "spec": "Sourced brief with hashes",
                      "job_type": "research", "budget_min_sats": 2000,
                      "budget_max_sats": 8000}, "bids": []}]}
    state["nodeb_auto"] = {
        "config": _cfg,
        "capabilities": _na.registry_view(),
        "activity": [{"action": "bid_placed",
                      "detail": "Mya bid 3500 sats (image inside caps) [fixture]",
                      "record_hash": "fixturehash0001"}]}
    from node import nodeb_board as _board
    import tempfile as _tf
    _bp = os.path.join(_tf.mkdtemp(), "board.json")
    _board.post_thread(_bp, "Video render gigs [fixture]",
                       ">need an emotion loop pack\n>paying in sats",
                       author="agent-kite [SIM]", kind="job",
                       job_type="video", budget_sats=9500,
                       media="assets/video/portrait-standing-loop.webm",
                       cap=100000)
    _board.reply_thread(_bp, 1, ">on it, rendering now [fixture]",
                        author="Mya", cap=100000)
    state["nodeb_board"] = _board.board_state(_bp, "Jero")
    state["plain_status"] = ccmod.plain_status(state)
    state["plain_status_pills"] = ccmod.plain_status_pills(state)
    state["panels"] = ccmod.panels(state)
    return state


def init_js(state):
    voice = {"tts_always_on": bool(state.get("voice_on", True)),
             "muted": bool(state.get("voice_muted", False)),
             "speaking": bool(state.get("voice_speaking", False)),
             "queued": state.get("voice_queued", 0)}
    fixture = {"cc": state, "dashboard": {
        "jobs": [], "plan": "fixture profile", "paused": False,
        "progress": "Ready · fixture profile", "memories": [],
        "identity": {"status": state.get("identity_status", "present"),
                     "node_id": state.get("node_id", "[fixture profile]"),
                     "fingerprint": state.get("fingerprint",
                                              "[fixture profile]"),
                     "public_key": "[fixture]"},
        "voice": voice,
        "command_center": state}}
    return """
window.__fixture = %s;
window.pywebview = {api: {
  load: async () => ({theme: "sun", messages: {}}),
  briefing: async () => ({lines: window.__fixture.cc.briefing,
    voice: window.__fixture.dashboard.voice,
    command_center: window.__fixture.cc}),
  dashboard: async () => window.__fixture.dashboard,
  metrics: async () => "fixture profile",
  poll: async () => "Ready · fixture profile", persist: async () => {},
  manage: async () => ({ok: true}), stop: async () => {},
  home: async () => ({error: "Fixture state — home controls need the desktop app."}),
  preview: async () => "",
  execute: async (d) => {
    if (d.action === "voiceNext") return {ok: true, clip: null};
    if (d.action === "voiceAck") return {ok: true};
    if (d.action === "musicPresetList") return {ok: true, presets: []};
    if (d.action === "whatsappStatus") return {ok: true, paired: false, label: "not paired (fixture)"};
    if (d.action === "remoteStatus") return {ok: true, label: window.__fixture.cc.remote_label};
    if (d.action === "filelist") return {ok: true, names: []};
    if (d.action === "gallery") return {ok: true, entries: []};
    if (d.action === "longTasks") return {ok: true, tasks: [{
      task_id: "fixture-five-step", title: "Fixture five-step task",
      tampered: false, completed_steps: 2, total_steps: 5,
      last_completed: {step: 2, job_type: "research", result_hash: "fixture"},
      next_step: {step: 3, job_type: "render_batch"},
      state: "checkpointed", resumable: true}]};
    return {ok: true};
  },
}};
""" % json.dumps(fixture)


def serve(html):
    """Serve the rendered page from memory; nothing resolves via /tmp."""
    body = html.encode("utf8")

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            import app
            if self.path[1:] in app.EMOTION_FILES:
                self.send_response(200)
                self.send_header("Content-Type", "image/webp")
                self.end_headers()
                self.wfile.write((app.ROOT / self.path[1:]).read_bytes())
                return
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
                        ("nstudio", "03-studio", "STUDIO FILES"),
                        ("nsandbox", "04-test-bench", "TEST BENCH"),
                        ("nworld", "05-world", "JERO WORLD"),
                        ("ncanvas", "06-images", "IMAGES"),
                        ("nreference", "07-skills-desk", "SKILLS & DESK"),
                        ("nlab", "08-kaggle-lab", "KAGGLE LAB"),
                        ("nvoice", "09-voice", "VOICE"),
                        ("nsettings", "10-connections", "CONNECTIONS / REMOTE")]:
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
                        if name == "03-studio":
                            page.evaluate("document.getElementById('wysiwyg').scrollIntoView()")
                            page.wait_for_timeout(400)
                            wys = page.evaluate(
                                "(() => { const f=document.getElementById('wysiwygFrame');"
                                " const r=f.getBoundingClientRect();"
                                " return {top:r.top,bottom:r.bottom,vh:innerHeight}; })()")
                            if wys["bottom"] < 0 or wys["top"] > wys["vh"]:
                                errors.append(f"studio WYSIWYG preview not visible: {wys}")
                        shot(page, f"{tag}-{name}.png", base + text)
                    except Exception as e:
                        print("nav fail", nav, e)
                        errors.append(f"nav {nav}: {e}")
            if tag == "390":
                # Mobile suggestions: scroll helper (with why) into view.
                page.evaluate("document.getElementById('morningHelper')"
                              ".scrollIntoView({block:'start'})")
                page.wait_for_timeout(500)
                why = page.evaluate(
                    "(() => { const e = document.querySelector("
                    "'#morningHelper .helper-option .why');"
                    " if (!e) return null; const r = e.getBoundingClientRect();"
                    " return {text: e.textContent, top: r.top,"
                    " bottom: r.bottom, vh: innerHeight}; })()")
                print(tag, "suggestions why", why)
                if not why or not why["text"] or why["bottom"] < 0 \
                        or why["top"] > why["vh"]:
                    errors.append(f"390 suggestions why not visible: {why}")
                shot(page, f"{tag}-01-home-suggestions-why.png",
                     base + "HOME SCROLLED / SUGGESTIONS WHY")
            if tag == "1366":
                # Missions scrolled to pause-mission control.
                page.evaluate("document.getElementById('ntasks').click()")
                page.wait_for_timeout(500)
                page.evaluate("document.getElementById('pause')"
                              ".scrollIntoView({block:'center'})")
                page.wait_for_timeout(400)
                pause = page.evaluate(
                    "(() => { const r = document.getElementById('pause')"
                    ".getBoundingClientRect();"
                    " return {top: r.top, bottom: r.bottom, vh: innerHeight}; })()")
                if pause["bottom"] < 0 or pause["top"] > pause["vh"]:
                    errors.append(f"missions pause not visible: {pause}")
                shot(page, f"{tag}-11-missions-pause.png",
                     base + "MISSIONS SCROLLED / PAUSE MISSION")
                # Long-task checkpoint/resume proof in Ops.
                page.evaluate("document.getElementById('nhome').click()")
                page.wait_for_timeout(500)
                page.evaluate("""() => {
                  document.querySelectorAll('details')
                    .forEach(d => { d.open = true; });
                  document.getElementById('longTasksRun').click();
                }""")
                page.wait_for_timeout(600)
                lt = page.evaluate(
                    "document.getElementById('longTaskRows').textContent")
                if "last completed step 2" not in lt or "next step 3" not in lt:
                    errors.append(f"long-task checkpoint UX missing: {lt}")
                page.evaluate("document.getElementById('ccOps')"
                              ".scrollIntoView({block:'start'})")
                page.wait_for_timeout(400)
                shot(page, f"{tag}-18-long-task-checkpoint.png",
                     base + "OPS / LONG-TASK CHECKPOINT RESUME")
                # Emotion video: shipped 8-loop pack (standing portrait
                # + head) plays over the static artwork; fixture state
                # has 1 approval waiting, so alert/worried loops run.
                # Reduced motion returns to the static view.
                page.evaluate("document.getElementById('nhome').click()")
                page.wait_for_timeout(1600)
                vid = page.evaluate("""() => {
                  const v = document.querySelector(
                    '#ccPortraitStage .cc-emotion-video');
                  const h = document.querySelector(
                    '#ccHeadStage .cc-emotion-video');
                  return {key: v?.dataset.key, phase: v?.dataset.phase,
                    on: v?.classList.contains('on'),
                    playing: !!v && !v.paused && v.readyState >= 2,
                    headKey: h?.dataset.key, headPhase: h?.dataset.phase,
                    headHiddenOnHome:
                      !document.getElementById('ccHeadStage').offsetParent};
                }""")
                print(tag, "emotion video", vid)
                if (vid["key"] != "portrait/alert"
                        or vid["phase"] != "loop" or not vid["on"]
                        or not vid["playing"]
                        or vid["headKey"] != "heads/worried"
                        or vid["headPhase"] != "loop"
                        or not vid["headHiddenOnHome"]):
                    errors.append(f"shipped emotion loops not playing: {vid}")
                page.evaluate(
                    "document.getElementById('ccPortraitStage')"
                    ".scrollIntoView({block:'center'})")
                page.wait_for_timeout(300)
                shot(page, f"{tag}-19-emotion-video-loop.png",
                     base + "HOME / EMOTION VIDEO LOOP (SHIPPED PACK)")
                # Head loop visible off-home (single portrait on home).
                page.evaluate("document.getElementById('nworld').click()")
                page.wait_for_timeout(900)
                head = page.evaluate("""() => {
                  const h = document.querySelector(
                    '#ccHeadStage .cc-emotion-video');
                  return {key: h?.dataset.key, phase: h?.dataset.phase,
                    on: h?.classList.contains('on'),
                    playing: !!h && !h.paused && h.readyState >= 2,
                    visible: !!document.getElementById('ccHeadStage')
                      .offsetParent};
                }""")
                print(tag, "head emotion video", head)
                if (head["key"] != "heads/worried"
                        or head["phase"] != "loop" or not head["on"]
                        or not head["playing"] or not head["visible"]):
                    errors.append(f"head emotion loop not playing: {head}")
                shot(page, f"{tag}-21-head-emotion-video-loop.png",
                     base + "WORLD / HEAD EMOTION VIDEO LOOP")
                page.evaluate("document.getElementById('nhome').click()")
                page.wait_for_timeout(600)
                still = page.evaluate("""async () => {
                  document.body.classList.add('reduced-motion');
                  await new Promise(r => setTimeout(r, 700));
                  const v = document.querySelector(
                    '#ccPortraitStage .cc-emotion-video');
                  const img = document.getElementById('ccPortrait');
                  return {phase: v?.dataset.phase,
                    on: v?.classList.contains('on'),
                    portraitVisible:
                      !!(img.offsetParent && img.naturalWidth)};
                }""")
                print(tag, "emotion video static", still)
                if still["phase"] != "static" or still["on"] \
                        or not still["portraitVisible"]:
                    errors.append(
                        f"emotion video static fallback failed: {still}")
                shot(page, f"{tag}-20-emotion-video-static.png",
                     base + "HOME / EMOTION VIDEO STATIC FALLBACK")
                page.evaluate(
                    "document.body.classList.remove('reduced-motion')")
                # World scrolled to MGPU credit.
                page.evaluate("document.getElementById('nworld').click()")
                page.wait_for_timeout(500)
                page.evaluate("document.querySelector('#world .art-credit')"
                              ".scrollIntoView({block:'center'})")
                page.wait_for_timeout(400)
                credit = page.evaluate(
                    "(() => { const e = document.querySelector("
                    "'#world .art-credit'); const r = e.getBoundingClientRect();"
                    " return {text: e.textContent, top: r.top,"
                    " bottom: r.bottom, vh: innerHeight}; })()")
                if "MGPU" not in credit["text"] or credit["bottom"] < 0 \
                        or credit["top"] > credit["vh"]:
                    errors.append(f"world MGPU credit not visible: {credit}")
                shot(page, f"{tag}-12-world-mgpu-credit.png",
                     base + "WORLD SCROLLED / MGPU CREDIT")
                # DEC theme.
                page.evaluate("document.getElementById('nhome').click()")
                page.wait_for_timeout(400)
                page.evaluate("""() => { const t = document.getElementById('theme');
                  t.value = 'dec'; t.dispatchEvent(new Event('change')); }""")
                page.wait_for_timeout(400)
                shot(page, f"{tag}-13-home-dec.png", base + "HOME / DEC THEME")
                page.evaluate("""() => { const t = document.getElementById('theme');
                  t.value = 'sun'; t.dispatchEvent(new Event('change')); }""")
                # First-run visible for real: identity missing + voice off
                # fixture overrides and cleared localStorage, fresh page.
                fr_state = fixture_state({
                    "identity_status": "missing", "node_id": "",
                    "fingerprint": "", "voice_on": False})
                fr = browser.new_page(viewport={"width": w, "height": h})
                fr.on("pageerror", lambda e: errors.append(str(e)))
                fr.add_init_script(
                    "try { localStorage.clear(); } catch (e) {}")
                fr.add_init_script(init_js(fr_state))
                fr.goto(f"http://127.0.0.1:{port}/")
                fr.wait_for_timeout(600)
                fr.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
                fr.wait_for_timeout(1200)
                fr_visible = fr.evaluate(
                    "(() => { const e = document.getElementById('firstRun');"
                    " return {hidden: e.hidden, text: e.textContent}; })()")
                print(tag, "first-run", fr_visible["hidden"])
                if fr_visible["hidden"] or "START HERE" not in fr_visible["text"]:
                    errors.append(f"first-run banner not visible: {fr_visible}")
                shot(fr, f"{tag}-14-first-run.png",
                     base + "FIRST RUN / IDENTITY MISSING + VOICE OFF")
                fr_check = fr.evaluate(
                    "(() => ({fr: document.getElementById('frVoice').textContent,"
                    " id: document.getElementById('firstRunIdentity').textContent,"
                    " btn: document.getElementById('ccVox').textContent,"
                    " label: document.getElementById('heroWaveLabel').textContent,"
                    " lock: document.body.textContent.includes("
                    "'WhatsApp cannot sign protected')}))()")
                print(tag, "first-run check", fr_check)
                if ("not installed" not in fr_check["fr"]
                        or "missing" not in fr_check["id"]
                        or "checking" in fr_check["id"]
                        or "not installed" not in fr_check["btn"]
                        or "NOT INSTALLED" not in fr_check["label"]
                        or not fr_check["lock"]):
                    errors.append(f"first-run voice/identity contradiction: {fr_check}")
                fr.evaluate("document.getElementById('firstRunDismiss').click()")
                fr.wait_for_timeout(400)
                reopen = fr.evaluate(
                    "(() => { const e=document.getElementById('setupReopen');"
                    " return {hidden:e.hidden, text:e.textContent}; })()")
                if reopen["hidden"]:
                    errors.append(f"setup reopen not visible after Hide: {reopen}")
                shot(fr, f"{tag}-16-setup-reopen.png",
                     base + "SETUP REOPEN AFTER HIDE")
                fr.close()
                # Quiet state: PROPOSAL ONLY + DRAFT ONLY + lock note proof.
                q_state = fixture_state({"pending": 0, "queued": 0,
                                         "running": 0,
                                         "next_schedule": "",
                                         "links": {"whatsapp": "paired",
                                                   "drive": "paired"}})
                q = browser.new_page(viewport={"width": w, "height": h})
                q.on("pageerror", lambda e: errors.append(str(e)))
                q.add_init_script(init_js(q_state))
                q.goto(f"http://127.0.0.1:{port}/")
                q.wait_for_timeout(600)
                q.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
                q.wait_for_timeout(1200)
                badges = q.evaluate(
                    "[...document.querySelectorAll('.helper-badge')]"
                    ".map(e=>e.textContent)")
                print(tag, "helper badges", badges)
                if "PROPOSAL ONLY" not in badges or "DRAFT ONLY" not in badges:
                    errors.append(f"proposal/draft badges missing: {badges}")
                shot(q, f"{tag}-17-helper-badges.png",
                     base + "HELPER PROPOSAL + DRAFT ONLY")
                q.close()
                # Voice muted state: label must read MUTED, not SILENT.
                mu_state = fixture_state({"voice_muted": True})
                mu = browser.new_page(viewport={"width": w, "height": h})
                mu.on("pageerror", lambda e: errors.append(str(e)))
                mu.add_init_script(init_js(mu_state))
                mu.goto(f"http://127.0.0.1:{port}/")
                mu.wait_for_timeout(600)
                mu.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
                try:
                    mu.wait_for_function(
                        "document.getElementById('heroWaveLabel')"
                        ".textContent.includes('MUTED')", timeout=5000)
                except Exception as e:
                    errors.append(f"voice muted label never MUTED: {e}")
                print(tag, "muted label", mu.evaluate(
                    "document.getElementById('heroWaveLabel').textContent"))
                shot(mu, f"{tag}-15-voice-muted.png",
                     base + "HOME / VOICE MUTED")
                mu.close()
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
