"""node.b marketplace panel data — read-only, honest states.

Mya's main identity (identity.dat) tracks her Bitcoin wallet in
node.b. This module only *reads* a local node.b daemon
(default http://127.0.0.1:8741, override NODEB_URL; localhost
only) or a state file (NODEB_STATE_FILE, JSON shaped like the
daemon /wallet + /jobs payloads). It never posts, bids, or
spends: actions arrive with the plugin stage, parked for Jero
under the approval tiers. Unknown stays unknown — a panel with
no connection shows no balances, no jobs, no trust.
"""

import logging
import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

DEFAULT_URL = "http://127.0.0.1:8741"
_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


def _load_token(env):
    """Bearer token from env or local file. Never from the repo.
    Returns None if absent. Caller must not log or return the value."""
    tok = (env.get("NODEB_TOKEN") or "").strip()
    if tok:
        return tok
    path = env.get("NODEB_TOKEN_FILE")
    if path:
        try:
            raw = Path(path).read_text("utf-8").strip()
            if raw and len(raw) >= 32 and raw.isascii() and raw.isprintable():
                return raw
        except (OSError, ValueError):
            logging.getLogger(__name__).warning("Local board credential file unavailable")
    return None


def _fetch_json(url, timeout=0.6, token=None):
    req = urllib.request.Request(url)
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _summarise(wallet, jobs_payload, node_id, fingerprint):
    if wallet.get("rail") != "SIMULATED":
        return {"status": "not_connected", "node_id": node_id, "fingerprint": fingerprint,
                "detail": "Missing or unsupported rail. Connect a SIMULATED wallet."}
    jobs = (jobs_payload or {}).get("jobs") or []
    open_jobs = [j for j in jobs if isinstance(j, dict)
                 and j.get("state") in ("POSTED", "BIDDING",
                                        "NEGOTIATING", "OPEN")]
    bids = sum(len(j.get("bids") or []) for j in jobs
               if isinstance(j, dict))
    return {
        "status": "connected",
        "node_id": wallet.get("node_id") or node_id or "",
        "fingerprint": fingerprint or "",
        "rail": wallet.get("rail") or "SIMULATED",
        "label": wallet.get("label") or "SIMULATED sats — not Bitcoin",
        "sim_balance_sats": wallet.get("sim_balance_sats"),
        "escrow_held_sats": wallet.get("escrow_held_sats"),
        "earned_sats": wallet.get("earned_sats"),
        "spent_sats": wallet.get("spent_sats"),
        "settled_jobs": wallet.get("settled_jobs"),
        "bindings_active": wallet.get("bindings_active"),
        "active_bindings": wallet.get("active_bindings") or [],
        "open_jobs": len(open_jobs),
        "bids": bids,
        "jobs": [{"job_id": j.get("job_id"), "state": j.get("state"),
                  "buyer": j.get("buyer"), "worker": j.get("worker"),
                  "price_sats": j.get("price_sats"),
                  "post": j.get("post") or {},
                  "bids": j.get("bids") or []}
                 for j in jobs if isinstance(j, dict)][:20],
        "trust": wallet.get("trust"),
    }


def panel_state(identity_status="missing", node_id="", fingerprint="",
                environ=None, fetcher=None):
    """Structured honest state for the MARKETPLACE panel.

    status: no_identity | not_connected | token_wrong | connected. Numbers are
    present only when connected and reported by node.b itself.
    """
    env = os.environ if environ is None else environ
    if identity_status != "present" or not node_id:
        return {"status": "no_identity", "node_id": node_id or "",
                "fingerprint": fingerprint or ""}
    state_file = env.get("NODEB_STATE_FILE")
    if state_file:
        try:
            data = json.loads(Path(state_file).read_text("utf-8"))
            return _summarise(data.get("wallet") or {},
                              data.get("jobs") or {},
                              node_id, fingerprint)
        except (OSError, ValueError, AttributeError):
            return {"status": "not_connected", "node_id": node_id,
                    "fingerprint": fingerprint or ""}
    base = (env.get("NODEB_URL") or DEFAULT_URL).rstrip("/")
    if urlparse(base).hostname not in _LOCAL_HOSTS:
        # Read-only panel never phones out; a non-local endpoint is
        # refused, not fetched.
        return {"status": "not_connected", "node_id": node_id,
                "fingerprint": fingerprint or "",
                "detail": "NODEB_URL is not localhost — refused"}
    token = _load_token(env)
    fetch = fetcher or (lambda url: _fetch_json(url, token=token))
    try:
        wallet = fetch(base + "/wallet")
        jobs = fetch(base + "/jobs")
    except Exception as exc:
        cause = exc.reason if isinstance(exc, urllib.error.URLError) else exc
        code = exc.code if isinstance(exc, urllib.error.HTTPError) else None
        if code in (401, 403):
            return {"status": "token_wrong", "node_id": node_id,
                    "fingerprint": fingerprint or "", "error_category": "auth",
                    "detail": "daemon access rejected — check local authorization"}
        if isinstance(cause, ConnectionRefusedError):
            category = "refused"
        elif isinstance(cause, TimeoutError) or code in (408, 504):
            category = "timeout"
        else:
            category = "other"
        return {"status": "not_connected", "node_id": node_id,
                "fingerprint": fingerprint or "", "error_category": category,
                "detail": "daemon down or unavailable (" + category + ")"}
    if not isinstance(wallet, dict):
        return {"status": "not_connected", "node_id": node_id,
                "fingerprint": fingerprint or ""}
    return _summarise(wallet, jobs if isinstance(jobs, dict) else {},
                      node_id, fingerprint)
