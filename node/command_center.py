"""CETI command center — Mya inside the app (0.5).

The front door of the desktop system: Mya at the center (portrait,
voice, briefing in her voice) with CETI systems panels around her.
Every number comes from real state passed in by the caller. Unknown
stays unknown: cloud/Kaggle quota is "unknown until checked", the
ledger lines read OK only when verification actually passed, links
read "not paired" until paired. Nothing is a game or simulated.

State schema (all keys optional; missing means unknown/none, never
invented):
  pending, queued, running        job counts (ints)
  heartbeat_label, heartbeat_stale
  next_schedule                   label or None
  ledger_height, ledger_ok        True/False/None (None = not verified)
  identity_status, node_id, fingerprint
  voice_on, voice_muted, voice_speaking, voice_queued
  machines                        [{display_name, node_id, status}]
  models_loaded                   {model_key: True/False/None}
  quota                           label or None (None = unknown)
  gallery_images, gallery_sidecars
  workers                         [{id, state, ...}]
  projects                        [{name, kind, status}]
  links                           {whatsapp, drive}
  last_decision
  nodeb                           node.b marketplace panel state
                                  (node.nodeb_panel.panel_state)
"""

import html
import time

from . import console
from . import hardware
from .models import MODELS
from .projects import list_projects

PANEL_TARGETS = {
    "machines": "settings",
    "jobs": "tasks",
    "models": "settings",
    "cloud": "lab",
    "renders": "canvas",
    "scheduler": "tasks",
    "workers": "sandbox",
    "projects": "world",
    "ledger": "tasks",
    "links": "settings",
    "hardware": "settings",
    "dev": "tasks",
    "skills": "reference",
    "edit": "canvas",
    "github": "settings",
    "music": "home",
    "marketplace": "reference",
    "mya-home": "home",
}



def _plural(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def greeting(hour=None, now=None, name=None):
    name = (name or "SYSOP").strip() or "SYSOP"
    if hour is None:
        hour = time.localtime(now).tm_hour if now else time.localtime().tm_hour
    if hour < 5:
        return f"Still up, SysOp {name}. I'm here."
    if hour < 12:
        return f"Morning, SysOp {name}."
    if hour < 18:
        return f"Afternoon, SysOp {name}."
    if hour < 23:
        return f"Evening, SysOp {name}."
    return f"Late one, SysOp {name}. I'm here."


def _count(state, key):
    value = state.get(key)
    return value if isinstance(value, int) else None


def briefing_lines(state, now=None):
    """Mya's briefing, from real state only."""
    lines = [f"Mya: {greeting(now=now, name=state.get('sysop_name'))}"]
    pending = _count(state, "pending")
    queued = _count(state, "queued")
    running = _count(state, "running")
    def jobs(n):
        return f"{n} job" + ("" if n == 1 else "s")
    if pending:
        lines.append(
            f"{jobs(pending)} waiting on a decision — approvals first.")
    if running:
        lines.append(f"{jobs(running)} running now.")
    if queued:
        lines.append(f"{jobs(queued)} queued behind them.")
    if not pending and not queued and not running:
        if pending is None and queued is None and running is None:
            lines.append("Job state not loaded yet — give me a second.")
        else:
            lines.append("Queue is clear. Nothing needs a decision.")
    if state.get("heartbeat_label"):
        stale = " — stale, check the worker." if state.get(
            "heartbeat_stale") else ""
        lines.append(f"Heartbeat {state['heartbeat_label']}{stale}.")
    if _count(state, "promotions_pending"):
        lines.append(
            f"{_plural(_count(state, 'promotions_pending'), 'memory suggestion')} "
            "waiting for your review — nothing promotes itself.")
    for event in (state.get("material_events") or [])[:3]:
        if "waiting for you" not in event:
            lines.append(f"Material: {event}.")
    if state.get("next_schedule"):
        lines.append(f"Next scheduled: {state['next_schedule']}.")
    if state.get("loop_label"):
        lines.append(state["loop_label"])
    ident = state.get("identity_status")
    if ident == "present" and state.get("node_id"):
        lines.append(
            f"Node {state['node_id']} · "
            f"{state.get('fingerprint', '')} · identity present.")
    elif ident == "missing":
        lines.append("No node identity yet — first run creates "
                     "identity.dat. Nothing is signed until then.")
    elif ident == "invalid":
        lines.append("Node identity file is invalid — restore your "
                     "saved identity.dat.")
    if state.get("ledger_ok") is True:
        lines.append(
            f"Ledger height {state.get('ledger_height', 0)}, verified. "
            "regula_core: OK · block ledger: OK")
    elif state.get("ledger_ok") is False:
        lines.append("Ledger verification FAILED — look before trusting "
                     "anything downstream.")
    else:
        lines.append("Ledger not verified this session yet.")
    if state.get("last_decision"):
        lines.append(f"Last decision: {state['last_decision']}")
    if not state.get("voice_on", True):
        voice = "Voice is not installed yet — run Install Voice.cmd, or stay silent for now."
    elif state.get("voice_muted"):
        voice = "Voice output muted. Unmute anytime in Voice."
    else:
        voice = "Voice output enabled. Mute anytime in Voice."
    lines.append(voice + " Talk to me below, or pick a panel.")
    return lines


def plain_status(state):
    """Four plain answers above the fold (Gemini #10), real state
    only: where the model runs, vault, WhatsApp, approvals."""
    pending = _count(state, "pending")
    links = state.get("links") or {}
    wa = links.get("whatsapp") or "not paired"
    return [
        state.get("model_label")
        or "Model: not loaded yet (local RTX 3060 · 6 GB when loaded)",
        state.get("vault_label") or "Vault: unknown",
        f"WhatsApp: {wa} · cannot approve protected actions",
        ("Approvals waiting for you: unknown" if pending is None
         else "No approvals waiting for you" if pending == 0
         else f"{pending} approval{'' if pending == 1 else 's'} "
              "waiting for you"),
    ]


def plain_status_pills(state):
    """Clickable global status pills (Neon UI): label/level/target."""
    pending = _count(state, "pending")
    links = state.get("links") or {}
    wa = links.get("whatsapp") or "not paired"
    model = state.get("model_label") or "Model: This laptop · not loaded yet"
    # Bind the pill to the route dropdown wording (Neon hold):
    # internal key heretic-9b reads as Qwen3.5-9B (heretic) everywhere.
    model = model.replace("heretic-9b", "Qwen3.5-9B (heretic)")
    if model.startswith("Running locally"):
        model = "Model: This laptop · " + model[len("Running locally"):].strip(" ()")
        # stray unmatched ")" (e.g. before a [fixture] suffix)
        if model.count(")") > model.count("("):
            i = model.rfind(")")
            model = (model[:i] + model[i + 1:]).replace("  ", " ")
    vault = state.get("vault_label") or "Cloud keys: unknown"
    vault = vault.replace("Vault: active (keys hidden from model)",
                          "Cloud keys: laptop only")
    vault = vault.replace("Vault: no keys set yet",
                          "Cloud keys: none set (local only)")
    vault = vault.replace("Vault:", "Cloud keys:")
    # Neon P1: a [fixture]-tagged pill is not live-verified, so it
    # never earns the green "ok" level; green stays live-only.
    def _level(label, level):
        return "muted" if "[fixture]" in label and level == "ok" else level
    return [
        {"label": model,
         "level": _level(model, "warn" if "Cloud" in model else
                   "muted" if ("not loaded" in model or "unknown" in model)
                   else "ok"),
         "target": "settings"},
        {"label": vault,
         "level": _level(vault, "muted" if ("none" in vault or "unknown" in vault) else "ok"),
         "target": "settings"},
        {"label": ("WhatsApp: Not paired" if wa == "not paired" else
                   f"WhatsApp: {wa} · cannot approve protected actions"),
         "level": "muted" if wa == "not paired" else "ok",
         "target": "settings"},
        {"label": ("Waiting on you: Nothing pending" if pending == 0 else
                   f"Waiting on you: {pending} approval" + ("s" if pending != 1 else "") if pending
                   else "Waiting on you: unknown"),
         "level": ("warn" if pending else
                   "ok" if pending == 0 else "muted"),
         "target": "tasks"},
    ]


def suggestions(state):
    """Next actions derived from state — never invented work.

    Mya's home leads with 2-3 real-state actions (taps propose or
    navigate only; protected approval stays a desktop confirm)."""
    out = []
    home = state.get("mya_home") or {}
    for item in (home.get("suggestions") or [])[:3]:
        if isinstance(item, dict) and item.get("label"):
            out.append({"label": item["label"],
                        "target": item.get("target", "home"),
                        "command": item.get("command", "home"),
                        "why": item.get("why", "")})
    if _count(state, "pending"):
        out.append({"label": "Review pending approvals",
                    "target": "tasks", "command": "approvals"})
    if state.get("heartbeat_stale"):
        out.append({"label": "Check the worker — heartbeat is stale",
                    "target": "tasks", "command": "status"})
    if state.get("identity_status") in ("missing", "invalid"):
        out.append({"label": "Fix node identity before signing jobs",
                    "target": "settings", "command": "whoami"})
    if state.get("ledger_ok") is False:
        out.append({"label": "Verify the ledger — chain check failed",
                    "target": "tasks", "command": "ledger"})
    if not _count(state, "queued") and not _count(state, "running"):
        out.append({"label": "Plan a render batch for a project",
                    "target": "canvas", "command": "gallery"})
        out.append({"label": "Plan the next Jero Terminal chapter",
                    "target": "world", "command": "projects"})
    links = state.get("links") or {}
    if links.get("whatsapp", "not paired") == "not paired":
        out.append({"label": "Pair WhatsApp so you can message me",
                    "target": "settings", "command": "status"})
    return out[:4]


def _home_lines(state):
    home = state.get("mya_home") or {}
    if not home:
        return ["general autonomy not started yet"]
    lines = []
    presence = home.get("presence") or {}
    lines.append(presence.get("label") or home.get("plain_reason", ""))
    if home.get("goal"):
        lines.append(f"goal: {home['goal'][:90]}")
        lines.append(f"task {home.get('task_state')} · step "
                     f"{home.get('step')} of {len(home.get('steps') or [])}")
    waiting = [e for e in home.get("queue") or []
               if e.get("state") == "waiting"]
    lines.append(f"queue: {len(waiting)} waiting · "
                 f"{len(home.get('queue') or [])} total")
    if home.get("parked_approval"):
        lines.append("parked approval: "
                     + home["parked_approval"].get("plain", ""))
    lines.append(home.get("rails", "SIMULATED board only · mainnet locked"))
    return [line for line in lines if line]


def _model_lines(state):
    loaded = state.get("models_loaded") or {}
    lines = []
    for key, model in MODELS.items():
        mark = loaded.get(key)
        status = ("loaded" if mark is True else
                  "not loaded" if mark is False else "state unknown")
        lines.append(f"{model['label']} — {status}")
    return lines



def _board_line(state):
    board = state.get("nodeb_board") or {}
    threads = board.get("threads") or []
    return (f"board: {len(threads)} threads · posting is priced · "
            f"Treasury {board.get('treasury') or 'router.darknet.ca'}")

def _marketplace_lines(state):
    """node.b marketplace // jobs — read-only, honest states.

    Main identity tracks Mya's Bitcoin wallet; numbers appear only
    when a local node.b actually reported them.
    """
    nb = state.get("nodeb") or {}
    status = nb.get("status")
    ident = state.get("node_id") or nb.get("node_id") or ""
    fp = state.get("fingerprint") or nb.get("fingerprint") or ""
    who = f"{ident} · {fp}" if ident and fp else ident
    if status == "no_identity" or state.get("identity_status") != "present":
        return ["no node identity yet — create or import identity.dat",
                "main identity tracks Mya's Bitcoin wallet",
                "marketplace: compute + knowledge gigs in sats"]
    if status == "token_wrong":
        lines = [who] if who else []
        return lines + [
            "daemon token wrong — check NODEB_TOKEN or local daemon.token",
            "panel shows no balances until the token matches",
            "auto-mode off by default · above cap parks for the SysOp",
            _board_line(state)]
    if status != "connected":
        lines = [who] if who else []
        detail = nb.get("detail") or "node.b not connected — start node.b locally"
        return lines + [
            detail,
            "wallet + jobs appear here once node.b answers",
            "auto-mode off by default · above cap parks for the SysOp",
            _board_line(state)]
    def sats(label, value):
        return (f"{label}: {value:,} sats (SIM)" if isinstance(value, int)
                else f"{label}: unknown")
    bound = nb.get("bindings_active")
    board_line = _board_line(state)
    lines = [who] if who else []
    lines += [
        ("wallet bound to main identity" if bound
         else "wallet not bound yet — bind in node.b"),
        sats("balance", nb.get("sim_balance_sats"))
        + f" · {nb.get('label') or nb.get('rail') or 'SIMULATED'}",
        sats("escrow held", nb.get("escrow_held_sats")),
        sats("earned", nb.get("earned_sats"))
        + " · " + sats("spent", nb.get("spent_sats")),
        f"settled jobs: {nb.get('settled_jobs') if isinstance(nb.get('settled_jobs'), int) else 'unknown'}"
        f" · open jobs: {nb.get('open_jobs', 0)}"
        f" · bids: {nb.get('bids', 0)}",
        ("Mya auto-mode ON inside caps · kill switch in deck"
         if (state.get("nodeb_auto") or {}).get("config", {}).get("auto_scan")
         else "auto-mode off · enable in marketplace deck"),
    ]
    if isinstance(nb.get("trust"), (int, float)):
        lines.insert(-1, f"trust: {nb['trust']}")
    lines.append(board_line)
    return lines


def panels(state):
    """CETI systems panels. Each drills into an existing app screen."""
    machines = state.get("machines") or []
    workers = state.get("workers") or []
    projects = state.get("projects")
    if projects is None:
        projects = list_projects()
    links = state.get("links") or {}
    quota = state.get("quota")
    ledger_ok = state.get("ledger_ok")
    pending = _count(state, "pending")
    queued = _count(state, "queued")
    running = _count(state, "running")

    def job_line(label, value):
        return f"{label}: {value if value is not None else 'unknown'}"

    result = [
        {"id": "mya-home", "title": "MYA'S HOME // GENERAL AUTONOMY",
         "target": "home",
         "lines": _home_lines(state)},
        {"id": "machines", "title": "MACHINES // NODES",
         "target": PANEL_TARGETS["machines"],
         "lines": [f"{m.get('display_name', '?')} · {m.get('node_id', '?')}"
                   f" · {m.get('status', 'unknown')}" for m in machines]
                  or ["no machines registered yet"]},
        {"id": "jobs", "title": "JOBS // APPROVALS",
         "target": PANEL_TARGETS["jobs"],
         "lines": [job_line("pending decisions", pending),
                   job_line("queued", queued),
                   job_line("running", running)]},
        {"id": "marketplace", "title": "MARKETPLACE // NODE.B JOBS",
         "target": PANEL_TARGETS["marketplace"],
         "lines": _marketplace_lines(state)},
        {"id": "models", "title": "MODELS // ON THIS IRON",
         "target": PANEL_TARGETS["models"],
         "lines": _model_lines(state) + [
             state.get("lora_label")
             or "JT pixel style LoRA: status unknown"]},
        {"id": "cloud", "title": "CLOUD // KAGGLE",
         "target": PANEL_TARGETS["cloud"],
         "lines": ["AMD · OpenRouter free · NVIDIA free · Kaggle",
                   f"quota: {quota if quota else 'unknown until checked'}",
                   "provider explicit in every signed job"]},
        {"id": "renders", "title": "RENDERS // GALLERY",
         "target": PANEL_TARGETS["renders"],
         "lines": [f"{_plural(state.get('gallery_images', 0), 'image')}, "
                   f"{state.get('gallery_sidecars', 0)} with JSON prompts",
                   "MOSS renders queue from the Images screen"]},
        {"id": "scheduler", "title": "SCHEDULER // HEARTBEAT",
         "target": PANEL_TARGETS["scheduler"],
         "lines": [f"heartbeat: {state.get('heartbeat_label') or 'no heartbeat yet'}",
                   f"next: {state.get('next_schedule') or 'nothing scheduled'}"]},
        {"id": "workers", "title": "QEMU WORKERS",
         "target": PANEL_TARGETS["workers"],
         "lines": [f"{w.get('id', '?')} · {w.get('state', '?')} · "
                   f"{w.get('vcpus', '?')} vCPU/{w.get('ram_mb', '?')}MB"
                   for w in workers] or ["no worker guests running"]},
        {"id": "projects", "title": "PROJECTS // WORK",
         "target": PANEL_TARGETS["projects"],
         "lines": [f"{p.get('name', '?')} — {p.get('kind', '')} · "
                   f"{p.get('status', '')}" for p in projects]},
        {"id": "ledger", "title": "LEDGER // REGULA_CORE",
         "target": PANEL_TARGETS["ledger"],
         "lines": [f"height {state.get('ledger_height', 0)}",
                   "regula_core: OK" if ledger_ok is True else
                   "regula_core: not verified" if ledger_ok is None else
                   "regula_core: CHECK FAILED",
                   "block ledger: OK" if ledger_ok is True else
                   "block ledger: not verified" if ledger_ok is None else
                   "block ledger: CHECK FAILED"]},
        {"id": "hardware", "title": "HARDWARE // RTX 6GB · 16GB",
         "target": PANEL_TARGETS["hardware"],
         "lines": hardware.utilisation_lines(
             state, preset=state.get("hardware_preset", "balanced"))},
        {"id": "dev", "title": "DEV // GAME TAKEOVER",
         "target": PANEL_TARGETS["dev"],
         "lines": [state.get("dev_label") or "Jero Terminal repo: not pointed yet",
                   "read/plan/edit/test/screenshot/commit mya/* branch",
                   "merge + push: Jero tap"]},
        {"id": "skills", "title": "SKILLS // MY PLAYBOOKS",
         "target": PANEL_TARGETS["skills"],
         "lines": [f"{_plural(state.get('skills_count', 0), 'skill')} loaded",
                   "new skill: Jero first approval · signed + versioned"]},
        {"id": "edit", "title": "EDIT // IMAGE WORKSHOP",
         "target": PANEL_TARGETS["edit"],
         "lines": ["MOSS img2img · inpaint · upscale · bg-swap",
                   "jtpixel + uncensored LoRA stack · sidecar provenance"]},
        {"id": "github", "title": "GITHUB // PAIRING · UPLOAD",
         "target": PANEL_TARGETS["github"],
         "lines": [state.get("github_label") or "GitHub: not paired",
                   "deploy key per repo · browser route · uploads Jero-tier"]},
        {"id": "music", "title": "MUSIC // CETI SOUND ENGINE",
         "target": PANEL_TARGETS["music"],
         "lines": [state.get("music_label")
                   or "16 deep-space ambient tracks · ambience on",
                   "PlantLab detuned synth · EMU8000 character",
                   "ducks under Mya's voice · NODE> music next"]},
        {"id": "links", "title": "LINKS // WHATSAPP · DRIVE",
         "target": PANEL_TARGETS["links"],
         "lines": [f"WhatsApp: {links.get('whatsapp', 'not paired')}",
                   f"Drive sync: {links.get('drive', 'not paired')}"]},
    ]
    # Main screen order (Jero): command center leads with the jobs
    # queue, Mya's local LLM + MOSS models, renders, marketplace.
    _lead = ["mya-home", "jobs", "models", "renders", "marketplace"]
    result.sort(key=lambda panel: _lead.index(panel["id"])
                if panel["id"] in _lead else len(_lead))
    for panel in result:
        panel["art"] = PANEL_ART.get(panel["id"], "")
    return result


# Jero Terminal world artwork is the visual soul (v0.3 build assets).
# Panels carry scene art headers; function stays a real system.
PANEL_ART = {
    "mya-home": "World/assets/memorytree.webp",
    "machines": "World/assets/city.webp",
    "jobs": "World/assets/relay.webp",
    "models": "World/assets/memorytree.webp",
    "cloud": "World/assets/signal.webp",
    "renders": "World/assets/new4.webp",
    "scheduler": "World/assets/archive.webp",
    "workers": "World/assets/alphaworld.webp",
    "projects": "World/assets/title.webp",
    "ledger": "World/assets/logo-emblem.webp",
    "links": "World/assets/confrontation.webp",
    "hardware": "World/assets/new8.webp",
    "dev": "World/assets/title.webp",
    "skills": "World/assets/archive.webp",
    "edit": "World/assets/new4.webp",
    "github": "World/assets/signal.webp",
    "music": "World/assets/new9.webp",
    "marketplace": "World/assets/signal.webp",
}
SCENE_ART = "World/assets/new0.webp"


def _esc(value):
    return html.escape(str(value), quote=True)


_CC_CSS = """
.cc-hero{display:grid;grid-template-columns:220px 1fr;gap:18px;align-items:start}
.cc-hero img{width:220px;height:280px;object-fit:cover;object-position:center 25%;
border:3px inset #8fa8ae;display:block}
.cc-brief{background:#22343d;color:#b7f2f1;border:3px inset #8fa8ae;padding:16px 18px}
.cc-brief .who{letter-spacing:3px;font-size:14px;color:#9fc3c9}
.cc-brief p{margin:8px 0;line-height:1.55;font-size:16px}
.cc-vox{display:inline-block;margin-top:6px;letter-spacing:2px;font-size:13px;
border:2px solid #6f929b;padding:5px 10px}
.cc-vox.on{color:#57e389;border-color:#57e389}
.cc-suggest{display:flex;flex-wrap:wrap;gap:10px;margin-top:14px}
.cc-suggest button{background:#33505c;color:#e6fffc;border:0;border-bottom:4px solid #22343d;
font:inherit;font-size:15px;padding:11px 16px;cursor:pointer;text-align:left}
.cc-suggest button:active{transform:translateY(2px);border-bottom-width:2px}
.cc-scene{width:100%;height:150px;object-fit:cover;object-position:center 30%;border:3px inset #8fa8ae;display:block;margin-bottom:14px}
.cc-panel img{width:100%;height:74px;object-fit:cover;object-position:center 35%;display:block;margin:-14px -16px 10px;width:calc(100% + 32px)}
.cc-panels{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:14px;margin-top:14px}
.cc-panel{background:#bcc9cc;border:2px inset #e8f0f0;padding:14px 16px;cursor:pointer;text-align:left;
font:inherit;color:#22343d;width:100%}
.cc-panel:hover{outline:2px solid #33505c}
.cc-panel h2{margin:0 0 8px;font-size:16px;letter-spacing:2px;color:#33505c}
.cc-panel p{margin:4px 0;font-size:14px;line-height:1.5}
@media(max-width:640px){.cc-hero{grid-template-columns:1fr}.cc-hero img{width:100%;height:240px}}
"""


def render_page(state, portrait_src="../mya-mirror.webp", now=None,
                panel_hrefs=None):
    """Standalone command-center page (terminal/command-center.html).

    In the desktop app the same composition is the home screen; here
    panels link to the generated terminal pages when hrefs are given.
    """
    panel_hrefs = panel_hrefs or {}
    brief = "".join(f"<p>{_esc(line)}</p>"
                    for line in briefing_lines(state, now=now))
    vox_on = state.get("voice_on", True) and not state.get("voice_muted")
    vox = ("VOX ● SPEAKING" if state.get("voice_speaking") else
           "VOX ● ALWAYS ON" if vox_on else "VOX ○ MUTED/OFF")
    suggest = "".join(
        f'<button data-target="{_esc(s["target"])}" '
        f'data-command="{_esc(s["command"])}">{_esc(s["label"])}</button>'
        for s in suggestions(state))
    cards = []
    for panel in panels(state):
        href = panel_hrefs.get(panel["id"], "#")
        lines = "".join(f"<p>{_esc(line)}</p>" for line in panel["lines"])
        art = panel.get("art") or PANEL_ART.get(panel["id"], "")
        art_html = (f'<img src="../{_esc(art)}" alt="">' if art else "")
        cards.append(
            f'<a class="cc-panel" href="{_esc(href)}" '
            f'data-target="{_esc(panel["target"])}" '
            f'style="text-decoration:none;display:block">'
            f"{art_html}<h2>{_esc(panel['title'])}</h2>{lines}</a>")
    body = f"""
<style>{_CC_CSS}</style>
<div class="panel"><img class="cc-scene" src="../{SCENE_ART}" alt="Jero Terminal world">
<div class="cc-hero">
<img src="{_esc(portrait_src)}" alt="Mya">
<div class="cc-brief"><div class="who">MYA // COMMAND CENTER · SYSOP {_esc((state.get("sysop_name") or "SYSOP").upper())}</div>
{brief}
<span class="cc-vox{' on' if vox_on else ''}">{_esc(vox)}</span>
<div class="cc-suggest">{suggest}</div>
</div></div>
<div class="cc-panels">{''.join(cards)}</div>
<p class="dim">Panels drill into their screens. Approvals remain signed
decisions; the console executes nothing.</p></div>
"""
    console_state = {
        "node_id": state.get("node_id") or "unregistered",
        "display_name": state.get("display_name", "Jero node"),
        "role": "command center",
        "fingerprint": state.get("fingerprint", ""),
        "capabilities": state.get("capabilities", []),
        "queued": _count(state, "queued") or 0,
        "pending": _count(state, "pending") or 0,
        "ledger_height": state.get("ledger_height", 0),
        "ledger_state": ("OK" if state.get("ledger_ok") is True else
                         "CHECK FAILED" if state.get("ledger_ok") is False
                         else "NOT VERIFIED"),
        "last_decision": state.get("last_decision", ""),
        "jobs": state.get("jobs", []),
        "gallery_images": state.get("gallery_images", 0),
        "gallery_sidecars": state.get("gallery_sidecars", 0),
        "workers": state.get("workers", []),
        "identity_status": state.get("identity_status", "missing"),
        "voice_on": state.get("voice_on", True),
        "voice_muted": state.get("voice_muted", False),
        "voice_speaking": state.get("voice_speaking", False),
        "voice_queued": state.get("voice_queued", 0),
        "projects": state.get("projects") or list_projects(),
        "briefing": state.get("briefing")
        or briefing_lines(state, now=now),
    }
    return console.page(
        "Mya — CETI Jero Terminal release",
        "MYA // COMMAND CENTER",
        console_state, body_html=body,
        boot_lines=["CETI Jero Terminal release · command center",
                    "Mya lives in this system. Voice always on."])
