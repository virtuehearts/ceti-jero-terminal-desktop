"""JT-98 console shell — Mya's desktop system, Jero Terminal world
branding (ceti.darknet.ca/terminals/sun): JT-98 NODE CONSOLE header,
light grey workstation bezel, teal screen, pixel/monospace type,
boxed banner, NODE> prompt with pale ENTER, PWR/CPU/RX/VOX/ERR
lights, POWER button, KEYBOARD // INPUT DECK chunky key grid.

Mya lives inside this system. Presence lines are driven by real
state passed in (node identity, queued jobs, pending approvals,
ledger height, voice state). Nothing is a game or simulated:
unwired capabilities are stated plainly as not paired / not
connected. Console commands are read-only views — approvals remain
signed decisions through the node CLI; the console executes no jobs.
"""

import html
import json

CSS = """
*{box-sizing:border-box}
body{margin:0;background:#2b3a42;font-family:ui-monospace,"Cascadia Mono",Menlo,Consolas,monospace;
color:#22343d;padding:18px}
.bezel{max-width:980px;margin:0 auto;background:linear-gradient(180deg,#c7d2d4,#aebec2);
border:2px solid #e8f0f0;outline:2px solid #5d737c;padding:16px;
box-shadow:0 18px 50px rgba(0,0,0,.55)}
.head{display:flex;align-items:center;gap:14px;border-bottom:3px solid #6f929b;padding-bottom:12px}
.badge{background:#33505c;color:#d9f4f2;padding:8px 14px;font-size:22px;letter-spacing:2px}
.head .title{font-size:24px;letter-spacing:4px;color:#33505c}
.head .ident{margin-left:auto;border:2px solid #7d939b;color:#33505c;padding:7px 12px;
font-size:13px;letter-spacing:2px;background:#bcc9cc}
.screen{margin-top:14px;background:#22343d;color:#b7f2f1;border:3px inset #8fa8ae;
padding:18px 20px;min-height:340px;box-shadow:inset 0 0 60px rgba(0,0,0,.45)}
.screen.off{background:#101a1f;color:#101a1f}
.screen.off *{visibility:hidden}
.screen .row{display:flex;justify-content:space-between;letter-spacing:2px;font-size:15px;
border-bottom:1px solid #6f929b;padding-bottom:10px}
.banner{display:inline-block;border:2px solid #b7f2f1;padding:10px 18px;margin:18px 0 6px;
font-size:21px;letter-spacing:3px}
.log{white-space:pre-wrap;line-height:1.55;font-size:16px;margin:10px 0;min-height:150px}
.log .mya{color:#e6fffc}.log .dim{color:#9fc3c9}
.prompt{display:flex;gap:12px;align-items:center;border-top:1px solid #6f929b;padding-top:14px}
.prompt label{font-size:19px;letter-spacing:2px}
.prompt input{flex:1;background:#2b414c;border:2px solid #6f929b;color:#e6fffc;
font:inherit;font-size:17px;padding:11px 12px;outline:none}
.prompt input:focus{border-color:#b7f2f1}
.enter{background:#c8f6f2;color:#22343d;border:0;font:inherit;font-size:18px;
letter-spacing:2px;padding:12px 22px;cursor:pointer}
.enter:active{transform:translateY(1px)}
.panel{margin-top:14px;background:#bcc9cc;border:2px inset #e8f0f0;padding:14px 16px}
.lights{display:flex;gap:26px;align-items:center}
.light{text-align:center;font-size:13px;letter-spacing:2px;color:#33505c}
.light i{display:block;width:24px;height:24px;margin:0 auto 5px;background:#33505c;
border:2px solid #22343d;border-radius:4px}
.light.on i{background:#57e389;box-shadow:0 0 12px #57e389}
.light.amber i{background:#ffb000;box-shadow:0 0 12px #ffb000}
.power{margin-left:auto;background:#33505c;color:#f2e6c8;border:0;font:inherit;
font-size:17px;letter-spacing:2px;padding:13px 26px;cursor:pointer;
box-shadow:3px 3px 0 #22343d}
.power:active{transform:translate(2px,2px);box-shadow:1px 1px 0 #22343d}
.deck h2{margin:0 0 4px;font-size:17px;letter-spacing:3px;color:#33505c}
.deck p{margin:0 0 12px;color:#4a626c}
.keys{display:flex;flex-direction:column;gap:7px}
.krow{display:grid;gap:7px}
.keys button{background:#4a626c;color:#e6fffc;border:0;border-bottom:4px solid #22343d;
font:inherit;font-size:17px;padding:13px 0;cursor:pointer}
.keys button:active{transform:translateY(2px);border-bottom-width:2px}
.keys .wide{flex:1}
table{border-collapse:collapse;width:100%;font-size:14px}
td,th{padding:5px 12px 5px 0;text-align:left;vertical-align:top}
th{color:#33505c;letter-spacing:1px}
a{color:#175263}
.dim{color:#4a626c}.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:14px}
.card{background:#22343d;color:#b7f2f1;margin:0;padding:10px;border:2px inset #8fa8ae}
.card img{width:100%;height:auto;display:block}
.card figcaption{font-size:14px;line-height:1.5;margin-top:8px}
.card .dim{color:#9fc3c9}
.card pre{white-space:pre-wrap;word-break:break-word;font-size:12px;background:#16242c;padding:8px}
.filter{background:#2b414c;border:2px solid #6f929b;color:#e6fffc;font:inherit;
padding:10px 12px;width:min(420px,100%)}
@media(max-width:640px){.head .title{font-size:17px}.badge{font-size:16px}
.keys{grid-template-columns:repeat(10,1fr)}.banner{font-size:16px}}
"""

_JS = """
const STATE = __STATE__;
const log = document.getElementById('log');
const input = document.getElementById('cmd');
const hist = []; let hi = 0;
function say(text, cls) {
  const d = document.createElement('div');
  if (cls) d.className = cls;
  d.textContent = text;
  log.appendChild(d);
  log.scrollTop = log.scrollHeight;
}
function lines(arr) { arr.forEach(function (l) { say(l); }); }
const COMMANDS = {
  help: function () { lines([
    'commands (read-only — approvals are signed decisions via the node CLI):',
    '  status    node, queue, approvals, ledger',
    '  briefing  command-center briefing',
    '  jobs      proposals and their state',
    '  approvals pending decisions',
    '  ledger    ledger height and chain state',
    '  gallery   image count and sidecars',
    '  projects  work Mya does from this system',
    '  voice     TTS state (always on by default)',
    '  workers   QEMU worker guests',
    '  kill <id> how to kill a worker (signed decision)',
    '  whoami    this machine',
    '  clear     clear the screen']); },
  status: function () { lines([
    'node      ' + STATE.node_id + '  (' + STATE.display_name + ')',
    'queued    ' + STATE.queued + ' job(s)',
    'pending   ' + STATE.pending + ' approval(s)',
    'ledger    height ' + STATE.ledger_height + ' · ' + STATE.ledger_state,
    'regula_core: ' + STATE.ledger_state,
    'block ledger: ' + STATE.ledger_state]); },
  briefing: function () {
    if (!STATE.briefing || !STATE.briefing.length) {
      say('Mya: No briefing loaded.', 'mya'); return; }
    STATE.briefing.forEach(function (l) { say(l, 'mya'); }); },
  jobs: function () {
    if (!STATE.jobs.length) { say('Mya: No jobs on this console yet.', 'mya'); return; }
    STATE.jobs.forEach(function (j) {
      say('  ' + j.hash + '  ' + j.type + '  ' + j.state); }); },
  approvals: function () {
    if (!STATE.pending) { say('Mya: Nothing waiting on a decision.', 'mya'); return; }
    STATE.jobs.filter(function (j) { return j.state === 'queued'; })
      .forEach(function (j) {
        say('  pending ' + j.hash + '  ' + j.type + '  tier ' + j.tier); }); },
  ledger: function () { lines([
    'ledger height ' + STATE.ledger_height,
    'chain ' + STATE.ledger_state,
    'last decision: ' + (STATE.last_decision || 'none yet')]); },
  gallery: function () { say('gallery: ' + STATE.gallery_images +
    ' image(s), ' + STATE.gallery_sidecars + ' with JSON sidecars'); },
  workers: function () {
    if (!STATE.workers || !STATE.workers.length) {
      say('Mya: No worker guests running.', 'mya'); return; }
    STATE.workers.forEach(function (w) {
      say('  ' + w.id + '  ' + w.state + '  ' + w.vcpus + ' vCPU/' +
          w.ram_mb + 'MB  ' + w.elapsed + '/' + w.budget + '  ' + w.model); }); },
  projects: function () {
    if (!STATE.projects || !STATE.projects.length) {
      say('Mya: No projects registered yet.', 'mya'); return; }
    STATE.projects.forEach(function (p) {
      say('  ' + p.name + ' — ' + p.kind + ' · ' + p.status); }); },
  voice: function () { lines([
    'voice     ' + (STATE.voice_on ? 'always on' : 'off') +
      (STATE.voice_muted ? ' (muted)' : ''),
    'engine    PocketTTS · Mya-03',
    'speaking  ' + (STATE.voice_speaking ? 'yes' : 'no') +
      ' · queued ' + (STATE.voice_queued || 0)]); },
  whoami: function () { lines([
    STATE.display_name + ' · ' + STATE.role,
    STATE.node_id + ' · ' + STATE.fingerprint,
    'capabilities: ' + (STATE.capabilities.join(', ') || 'none declared')]); },
  clear: function () { log.innerHTML = ''; }
};
function run(raw) {
  const cmd = raw.trim().toLowerCase();
  say('NODE> ' + raw, 'dim');
  if (!cmd) return;
  hist.push(raw); hi = hist.length;
  if (cmd.indexOf('kill ') === 0) {
    say('Mya: Kill is a signed decision, not a console command. Sign it:', 'mya');
    say('  python -m node.cli reject <envelope_hash> --role mya --reason kill');
  }
  else if (COMMANDS[cmd]) COMMANDS[cmd]();
  else say('Mya: Unknown command "' + cmd + '". Type help.', 'mya');
}
document.getElementById('enter').addEventListener('click', function () {
  run(input.value); input.value = ''; input.focus(); });
input.addEventListener('keydown', function (e) {
  if (e.key === 'Enter') { run(input.value); input.value = ''; }
  if (e.key === 'ArrowUp' && hi > 0) { hi--; input.value = hist[hi] || ''; }
  if (e.key === 'ArrowDown' && hi < hist.length) {
    hi++; input.value = hist[hi] || ''; }
});
document.querySelectorAll('.keys button').forEach(function (k) {
  k.addEventListener('click', function () {
    const v = k.dataset.k;
    if (v === 'enter') { run(input.value); input.value = ''; }
    else if (v === 'back') input.value = input.value.slice(0, -1);
    else if (v === 'space') input.value += ' ';
    else input.value += v;
    input.focus();
  });
});
document.getElementById('power').addEventListener('click', function () {
  const s = document.getElementById('screen');
  s.classList.toggle('off');
  document.getElementById('pwr').classList.toggle('on');
  if (!s.classList.contains('off')) input.focus();
});
"""

_KEYS = ["1234567890-=", "qwertyuiop[]", "asdfghjkl;'", "zxcvbnm,./"]


def _esc(value):
    return html.escape(str(value), quote=True)


def _keyboard():
    rows = []
    for row in _KEYS:
        keys = "".join(
            f'<button data-k="{_esc(ch)}">{_esc(ch)}</button>' for ch in row)
        rows.append(
            f'<div class="krow" style="grid-template-columns:'
            f'repeat({len(row)},1fr)">{keys}</div>')
    rows.append(
        '<div class="krow" style="grid-template-columns:1fr 4fr 1fr">'
        '<button data-k="back" title="backspace">&#9003;</button>'
        '<button class="wide" data-k="space">space</button>'
        '<button data-k="enter">enter</button></div>')
    return "".join(rows)


def mya_presence(state):
    """Alive-feeling lines from real state only."""
    lines = []
    if state.get("pending"):
        lines.append(
            f"Mya: {state['pending']} job(s) waiting on a decision. "
            "Type approvals.")
    elif state.get("queued"):
        lines.append(
            f"Mya: {state['queued']} job(s) in the queue. Type jobs.")
    else:
        lines.append("Mya: Queue is clear. Type help to begin.")
    if state.get("last_decision"):
        lines.append(f"Last decision: {state['last_decision']}")
    ident = state.get("identity_status", "present")
    if ident == "present" and state.get("node_id"):
        lines.append(
            f"Node {state['node_id']} · "
            f"{state.get('fingerprint', '')} · identity present.")
    elif ident == "missing":
        lines.append(
            "Mya: No node identity yet — first run creates "
            "identity.dat. Nothing is signed until then.")
    else:
        lines.append(
            "Mya: Node identity file is invalid — restore your "
            "saved identity.dat.")
    lines.append(
        f"Ledger height {state.get('ledger_height', 0)} · "
        f"voice {'always on' if state.get('voice_on', True) else 'off'}"
        f"{' (muted)' if state.get('voice_muted') else ''}.")
    return lines


def page(title, banner, state, body_html="", model_status="PROGRESS READY",
         boot_lines=None):
    """Full JT-98 console page. `state` drives Mya + NODE> commands."""
    state = dict(state)
    state.setdefault("node_id", "unregistered")
    state.setdefault("display_name", "Jero node")
    state.setdefault("role", "")
    state.setdefault("fingerprint", "")
    state.setdefault("capabilities", [])
    state.setdefault("queued", 0)
    state.setdefault("pending", 0)
    state.setdefault("ledger_height", 0)
    state.setdefault("ledger_state", "OK")
    state.setdefault("last_decision", "")
    state.setdefault("jobs", [])
    state.setdefault("gallery_images", 0)
    state.setdefault("gallery_sidecars", 0)
    state.setdefault("workers", [])
    state.setdefault("identity_status", "present")
    state.setdefault("voice_on", True)
    state.setdefault("voice_muted", False)
    state.setdefault("voice_speaking", False)
    state.setdefault("voice_queued", 0)
    state.setdefault("projects", [])
    state.setdefault("briefing", [])
    boot = boot_lines if boot_lines is not None else [
        "CETI node console · darknet.ca Labs",
        "regula_core: " + state["ledger_state"],
        "block ledger: " + state["ledger_state"],
    ]
    log_html = "".join(
        f'<div class="dim">{_esc(line)}</div>' for line in boot)
    log_html += "".join(
        f'<div class="mya">{_esc(line)}</div>'
        for line in mya_presence(state))
    cpu_on = " on" if state["queued"] else ""
    rx_on = " on" if state["pending"] else ""
    js = _JS.replace("__STATE__", json.dumps(state))
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(title)}</title><style>{CSS}</style></head>
<body><div class="bezel">
<div class="head"><span class="badge">JT-98</span>
<span class="title">NODE CONSOLE</span>
<span class="ident">MYA // DESKTOP SYSTEM</span></div>
<div class="screen" id="screen">
<div class="row"><span>JERO TERMINAL // DESKTOP SYSTEM</span>
<span>MODEL: {_esc(model_status)}</span></div>
<div class="banner">{_esc(banner)}</div>
<div class="log" id="log">{log_html}</div>
<div class="prompt"><label for="cmd">NODE&gt;</label>
<input id="cmd" placeholder="Type help or chat" autocomplete="off">
<button class="enter" id="enter">ENTER &#8629;</button></div>
</div>
<div class="panel"><div class="lights">
<span class="light on" id="pwr"><i></i>PWR</span>
<span class="light{cpu_on}"><i></i>CPU</span>
<span class="light{rx_on}"><i></i>RX</span>
<span class="light{' on' if state['voice_on'] and not state['voice_muted'] else ''}"><i></i>VOX</span>
<span class="light"><i></i>ERR</span>
<button class="power" id="power">&#9632; POWER</button>
</div></div>
{body_html}
<div class="panel deck"><h2>KEYBOARD // INPUT DECK</h2>
<p>Click keys or type with your keyboard</p>
<div class="keys">{_keyboard()}</div></div>
</div>
<script>{js}</script>
</body></html>
"""
