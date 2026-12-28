"""Virtual terminal per machine, JT-98 console style.

Each registered machine gets terminal/<node_id>.html in the style of
Jero's SUN terminal (ceti.darknet.ca/terminals/sun): bezel, teal
screen, Mya alive inside with presence lines driven by that machine's
real job state, NODE> prompt with read-only commands, lights, keyboard
deck. Plus terminal/index.html (machine list) and
terminal/approvals.html (pending decisions across machines).

Pages execute nothing and approve nothing — approvals remain signed
decisions through the node CLI. Machine isolation is the point of the
per-machine page: only its proposals, decisions on them, and results
it executed appear there.
"""

import html
from pathlib import Path

from . import command_center
from . import console
from . import heartbeat as hb
from . import nodeb_panel


def _esc(value):
    return html.escape(str(value), quote=True)


def machine_jobs(machine, proposals, decisions, results):
    """Only this machine's work: proposals it made, decisions on those,
    results it executed."""
    node_id = machine["node_id"]
    mine = [p for p in proposals if p.get("proposer") == node_id]
    my_hashes = {p.get("envelope_hash") for p in mine}
    return {
        "proposals": mine,
        "decisions": [d for d in decisions if d.get("envelope_hash") in my_hashes],
        "results": [r for r in results if r.get("executor") == node_id],
    }


def _job_state(proposal, decided, done):
    h = proposal["envelope_hash"]
    if h in done:
        return "done"
    if h in decided:
        return decided[h]["verdict"] + "d"
    return "queued"


def _state(machine, jobs, ledger_ok, ledger_height):
    decided = {d["envelope_hash"]: d for d in jobs["decisions"]}
    done = {r.get("envelope_hash") for r in jobs["results"]}
    job_rows = [{
        "hash": p["envelope_hash"][:12] + "...",
        "type": p["job_type"],
        "tier": p.get("tier", ""),
        "state": _job_state(p, decided, done),
    } for p in jobs["proposals"]]
    pending = sum(1 for j in job_rows if j["state"] == "queued")
    last = jobs["decisions"][-1] if jobs["decisions"] else None
    return {
        "node_id": machine["node_id"],
        "display_name": machine["display_name"],
        "role": machine.get("role", ""),
        "fingerprint": machine.get("fingerprint", ""),
        "capabilities": machine.get("capabilities") or [],
        "queued": pending,
        "pending": pending,
        "ledger_height": ledger_height,
        "ledger_state": "OK" if ledger_ok else "CHECK FAILED",
        "last_decision": (
            f"{last['verdict']} by {last.get('role', '?')} — "
            f"{last.get('reason', '')}".strip(" —") if last else ""),
        "jobs": job_rows,
        "identity_status": machine.get("identity_status", "present"),
        "voice_on": machine.get("voice_on", True),
        "voice_muted": machine.get("voice_muted", False),
        "projects": machine.get("projects", []),
    }, decided, done


def render_machine_page(machine, proposals, decisions, results,
                        ledger_ok=True, ledger_height=0, schedules=(),
                        heartbeat_record=None, links=None, now=None):
    jobs = machine_jobs(machine, proposals, decisions, results)
    state, decided, done = _state(machine, jobs, ledger_ok, ledger_height)
    rows = "".join(
        f"<tr><td>{_esc(j['hash'])}</td><td>{_esc(j['type'])}</td>"
        f"<td>{_esc(j['state'])}</td></tr>" for j in state["jobs"])
    decision_rows = "".join(
        f"<tr><td>{_esc(d['envelope_hash'][:12])}...</td>"
        f"<td>{_esc(d['verdict'])}</td><td>{_esc(d.get('role', ''))}</td>"
        f"<td>{_esc(d.get('reason', ''))}</td></tr>"
        for d in jobs["decisions"][-10:])
    result_rows = "".join(
        f"<tr><td>{_esc(r['envelope_hash'][:12])}...</td>"
        f"<td>{_esc(r.get('status', ''))}</td>"
        f"<td>{_esc(r.get('summary', ''))}</td></tr>"
        for r in jobs["results"][-10:])
    caps = ", ".join(machine.get("capabilities") or []) or "none declared"
    sched_rows = "".join(
        f"<tr><td>{_esc(r['name'])}</td><td>{_esc(r['kind'])}</td>"
        f"<td>{_esc(r['next_run'])}</td></tr>" for r in schedules)
    hb_label = _esc(hb.age_label(heartbeat_record, now=now))
    links = links or {}
    wa = _esc(links.get("whatsapp", "not paired"))
    drive = _esc(links.get("drive", "not paired"))
    body = f"""
<div class="panel"><h2>{_esc(machine['display_name'].upper())} // MACHINE</h2>
<p>{_esc(machine['node_id'])} · {_esc(machine.get('fingerprint', ''))}
· role {_esc(machine.get('role', ''))}
· theme {_esc(machine.get('terminal_theme', 'sun'))}<br>
status: {_esc(machine.get('status', 'unknown'))}<br>
capabilities: {_esc(caps)}<br>
regula_core: {'OK' if ledger_ok else 'CHECK FAILED'}<br>
block ledger: {'OK' if ledger_ok else 'CHECK FAILED'}</p>
<h2>JOBS</h2>
<table><tr><th>envelope</th><th>type</th><th>state</th></tr>
{rows or '<tr><td colspan="3" class="dim">no jobs proposed by this machine</td></tr>'}
</table>
<h2>RECENT DECISIONS</h2>
<table><tr><th>envelope</th><th>verdict</th><th>role</th><th>reason</th></tr>
{decision_rows or '<tr><td colspan="4" class="dim">none</td></tr>'}
</table>
<h2>RESULTS EXECUTED HERE</h2>
<table><tr><th>envelope</th><th>status</th><th>summary</th></tr>
{result_rows or '<tr><td colspan="3" class="dim">none</td></tr>'}
</table>
<h2>SCHEDULER // NEXT RUNS</h2>
<table><tr><th>schedule</th><th>kind</th><th>next run (epoch)</th></tr>
{sched_rows or '<tr><td colspan="3" class="dim">no schedules</td></tr>'}
</table>
<p>heartbeat: {hb_label}<br>
WhatsApp: {wa}<br>
Drive sync: {drive}</p>
<p class="dim">Read-only view. Approvals are signed decisions through the
node CLI; this terminal executes nothing.</p></div>
"""
    return console.page(
        f"{machine['display_name']} — virtual terminal",
        f"{machine['display_name'].upper()} // TERMINAL READY",
        state, body_html=body)


def render_index(machines, proposals=(), decisions=(), results=(),
                 ledger_ok=True, ledger_height=0):
    items = []
    total_pending = 0
    for m in machines:
        jobs = machine_jobs(m, list(proposals), list(decisions),
                            list(results))
        state, _, _ = _state(m, jobs, ledger_ok, ledger_height)
        total_pending += state["pending"]
        items.append(
            f'<tr><td><a href="{_esc(m["node_id"])}.html">'
            f'{_esc(m["display_name"])}</a></td>'
            f'<td>{_esc(m["node_id"])}</td>'
            f'<td>{_esc(m.get("role", ""))}</td>'
            f'<td>{_esc(m.get("status", "unknown"))}</td>'
            f'<td>{state["pending"]} pending</td></tr>')
    body = f"""
<div class="panel"><h2>MACHINES // VIRTUAL TERMINALS</h2>
<table><tr><th>machine</th><th>node</th><th>role</th><th>status</th><th>queue</th></tr>
{''.join(items) or '<tr><td colspan="5" class="dim">no machines registered</td></tr>'}
</table>
<p><a href="command-center.html">Mya // CETI command center</a> · <a href="approvals.html">Approvals / jobs view</a></p>
<p class="dim">One terminal per machine. Read-only; approvals are signed
decisions through the node CLI.</p></div>
"""
    state = {
        "node_id": "node-console", "display_name": "Jero node",
        "role": "console", "queued": total_pending,
        "pending": total_pending, "ledger_height": ledger_height,
        "ledger_state": "OK" if ledger_ok else "CHECK FAILED",
        "jobs": [],
    }
    return console.page("Node virtual terminals",
                        "JERO NODE // TERMINAL READY", state,
                        body_html=body)


def render_approvals(machines, proposals, decisions, results,
                     ledger_ok=True, ledger_height=0):
    """Pending decisions across machines, console style. Read-only:
    deciding still means a signed decision through the CLI."""
    decided = {d["envelope_hash"]: d for d in decisions}
    done = {r.get("envelope_hash") for r in results}
    names = {m["node_id"]: m["display_name"] for m in machines}
    rows = []
    job_rows = []
    pending = 0
    for p in proposals:
        state = _job_state(p, decided, done)
        if state == "queued":
            pending += 1
        job_rows.append({"hash": p["envelope_hash"][:12] + "...",
                         "type": p["job_type"], "tier": p.get("tier", ""),
                         "state": state})
        verdict = decided.get(p["envelope_hash"], {})
        rows.append(
            f"<tr><td>{_esc(p['envelope_hash'][:12])}...</td>"
            f"<td>{_esc(names.get(p.get('proposer'), p.get('proposer', '')))}</td>"
            f"<td>{_esc(p['job_type'])}</td><td>{_esc(state)}</td>"
            f"<td>{_esc(verdict.get('role', ''))} "
            f"{_esc(verdict.get('reason', ''))}</td></tr>")
    body = f"""
<div class="panel"><h2>APPROVALS // JOBS</h2>
<table><tr><th>envelope</th><th>machine</th><th>type</th><th>state</th><th>decision</th></tr>
{''.join(rows) or '<tr><td colspan="5" class="dim">no proposals yet</td></tr>'}
</table>
<p class="dim">Read-only. To decide, sign it:
<code>python -m node.cli approve &lt;envelope_hash&gt; --role mya --reason "..."</code>
Console commands never execute jobs.</p></div>
"""
    last = decisions[-1] if decisions else None
    first = machines[0] if machines else {}
    state = {
        "node_id": first.get("node_id", ""),
        "fingerprint": first.get("fingerprint", ""),
        "identity_status": first.get("identity_status",
                                     "present" if first else "missing"),
        "voice_on": first.get("voice_on", True),
        "display_name": "Approvals",
        "role": "decisions", "queued": pending, "pending": pending,
        "ledger_height": ledger_height,
        "ledger_state": "OK" if ledger_ok else "CHECK FAILED",
        "last_decision": (
            f"{last['verdict']} by {last.get('role', '?')} — "
            f"{last.get('reason', '')}".strip(" —") if last else ""),
        "jobs": job_rows,
    }
    return console.page("Approvals — node console",
                        "APPROVALS // DECISION QUEUE", state,
                        body_html=body)


def generate(root, registry, transport, ledger_ok=True, ledger_height=0,
             schedules=(), heartbeat_record=None, links=None, now=None):
    """Write terminal/index.html, approvals.html, one page per machine."""
    out_dir = Path(root) / "terminal"
    out_dir.mkdir(parents=True, exist_ok=True)
    machines = registry.verified_entries()
    proposals = transport.proposals()
    decisions = transport.decisions()
    results = transport.results()
    written = []
    for machine in machines:
        page = render_machine_page(machine, proposals, decisions, results,
                                   ledger_ok=ledger_ok,
                                   ledger_height=ledger_height,
                                   schedules=schedules,
                                   heartbeat_record=heartbeat_record,
                                   links=links, now=now)
        path = out_dir / f"{machine['node_id']}.html"
        path.write_text(page, "utf-8")
        written.append(path)
    index = out_dir / "index.html"
    index.write_text(render_index(machines, proposals, decisions, results,
                                  ledger_ok=ledger_ok,
                                  ledger_height=ledger_height), "utf-8")
    written.append(index)
    first = machines[0] if machines else {}
    decided_hashes = {d["envelope_hash"] for d in decisions}
    done_hashes = {r.get("envelope_hash") for r in results}
    cc_state = {
        "pending": sum(1 for p in proposals
                       if p["envelope_hash"] not in decided_hashes
                       and p["envelope_hash"] not in done_hashes),
        "queued": sum(1 for p in proposals
                      if p["envelope_hash"] not in done_hashes),
        "running": 0,
        "heartbeat_label": hb.age_label(heartbeat_record, now=now),
        "heartbeat_stale": hb.is_stale(heartbeat_record, now=now),
        "next_schedule": (f"{schedules[0]['name']} at "
                          f"{schedules[0]['next_run']}" if schedules
                          else None),
        "ledger_height": ledger_height,
        "ledger_ok": ledger_ok,
        "identity_status": first.get(
            "identity_status", "present" if first else "missing"),
        "node_id": first.get("node_id", ""),
        "fingerprint": first.get("fingerprint", ""),
        "display_name": first.get("display_name", "Jero node"),
        "capabilities": first.get("capabilities") or [],
        "voice_on": first.get("voice_on", True),
        "voice_muted": first.get("voice_muted", False),
        "machines": machines,
        "links": links or {},
        "last_decision": (
            f"{decisions[-1]['verdict']} by "
            f"{decisions[-1].get('role', '?')} — "
            f"{decisions[-1].get('reason', '')}".strip(" —")
            if decisions else ""),
    }
    cc_state["nodeb"] = nodeb_panel.panel_state(
        identity_status=cc_state["identity_status"],
        node_id=cc_state["node_id"], fingerprint=cc_state["fingerprint"])
    cc_state["briefing"] = command_center.briefing_lines(cc_state, now=now)
    center = out_dir / "command-center.html"
    center.write_text(command_center.render_page(
        cc_state, now=now,
        panel_hrefs={"machines": "index.html", "jobs": "approvals.html",
                     "ledger": "approvals.html"}), "utf-8")
    written.append(center)
    approvals = out_dir / "approvals.html"
    approvals.write_text(render_approvals(machines, proposals, decisions,
                                          results, ledger_ok=ledger_ok,
                                          ledger_height=ledger_height),
                         "utf-8")
    written.append(approvals)
    return written
