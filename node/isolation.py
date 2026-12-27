"""Dev-task isolation (0.11): container/QEMU first, honest fallback.

NanoClaw's lesson, our substrate: dev code runs where it cannot see
host credentials. Default is isolated (podman/docker container or
QEMU guest) when a runtime exists; host execution is a labelled
fallback that needs explicit owner approval, never a silent downgrade.
Egress is denied by default; mounts are an allowlist; credential
paths are refused as mounts in every mode.
"""
import os, shutil, subprocess, sys
from pathlib import Path
from . import devmode

DENY_PARTS = {".ssh", ".aws", ".gnupg", "whatsapp-session"}
DENY_NAMES = {"identity.dat", ".env", "vault.json"}

def _check_mount(path, approved_roots):
    target = Path(path).resolve()
    if any(part in DENY_PARTS for part in target.parts) or \
            target.name in DENY_NAMES:
        raise ValueError(f"credential path refused as mount: {path}")
    roots = [Path(r).resolve() for r in approved_roots]
    if not any(target == r or r in target.parents for r in roots):
        raise ValueError(f"mount outside approved roots: {path}")
    return target

def detect(Which=shutil.which):
    for name in ("podman", "docker"):
        if Which(name): return name
    for name in ("qemu-system-x86_64", "qemu-system-aarch64"):
        if Which(name): return "qemu"
    return None

def plan(repo, approved_roots, *, runtime="auto", egress=False,
         image="python:3.12-slim", Which=shutil.which):
    repo = _check_mount(repo, approved_roots)
    if runtime not in ("auto", "podman", "docker", "qemu"):
        raise ValueError("Unsupported isolation runtime")
    if type(egress) is not bool:
        raise ValueError("Expected explicit network setting")
    chosen = detect(Which) if runtime == "auto" else runtime
    if chosen in ("podman", "docker"):
        argv = [chosen, "run", "--rm", "--read-only",
                "--cap-drop", "ALL", "--security-opt",
                "no-new-privileges", "--pids-limit", "256",
                "--memory", "2g", "--cpus", "2",
                "--network", "bridge" if egress else "none",
                "-v", f"{repo}:/workspace:rw", "-w", "/workspace",
                "-e", "HOME=/tmp", image]
        return {"mode": chosen, "isolated": True, "egress": egress,
                "mounts": [str(repo)], "argv_prefix": argv,
                "label": f"{chosen} container, egress "
                         f"{'on (approved)' if egress else 'denied'}"}
    if chosen == "qemu":
        argv = [Which("qemu-system-x86_64") or "qemu-system-x86_64",
                "-m", "2048", "-smp", "2", "-display", "none",
                "-nic", "user,model=virtio" if egress else "none"]
        return {"mode": "qemu", "isolated": True, "egress": egress,
                "mounts": [], "argv_prefix": argv,
                "label": "QEMU guest, disposable disk, no host shares, "
                         f"egress {'on (approved)' if egress else 'denied'}",
                "note": "repo enters guest as a signed patch bundle, "
                        "never a host folder share"}
    return {"mode": "host-fallback", "isolated": False,
            "egress": egress, "mounts": [str(repo)], "argv_prefix": [],
            "label": "HOST FALLBACK — not isolated; explicit owner "
                     "approval required before dev code runs",
            "requires_owner_approval": True}

def run_check(repo, approved_roots, check="compile", *,
              runtime="auto", egress=False, owner_approved=False,
              audit=None,
              Which=shutil.which, runner=subprocess.run, timeout=600):
    if type(egress) is not bool or (egress and owner_approved is not True):
        raise ValueError("Network access requires explicit owner approval")
    if check not in devmode.ALLOWED_CHECKS:
        raise ValueError(f"check not allowlisted: {check}")
    chosen = plan(repo, approved_roots, runtime=runtime,
                  egress=egress, Which=Which)
    if not chosen["isolated"] and owner_approved is not True:
        if audit is not None:
            audit("isolation_host_fallback_refused",
                  {"check": check, "repo": str(repo)})
        raise ValueError(chosen["label"])
    if not chosen["isolated"] and not egress:
        raise ValueError("Host fallback cannot enforce offline checks")
    if not chosen["isolated"] and audit is not None:
        audit("isolation_host_fallback_owner_approved",
              {"check": check, "repo": str(repo)})
    if chosen["mode"] in ("podman", "docker"):
        inner = devmode.ALLOWED_CHECKS[check]
        inner = ["python3" if inner[0] == sys.executable else inner[0],
                 *inner[1:]]
        argv = chosen["argv_prefix"] + inner
        env = {"PATH": os.environ.get("PATH", "")}
        proc = runner(argv, capture_output=True, text=True,
                      timeout=timeout, env=env)
        return {"mode": chosen["mode"], "isolated": True,
                "check": check, "exit": proc.returncode,
                "tail": (proc.stdout + proc.stderr)[-2000:]}
    if chosen["mode"] == "qemu":
        return {"mode": "qemu", "isolated": False, "check": check,
                "exit": None,
                "note": "guest image proof owed on laptop; plan only, "
                        "nothing executed here"}
    results = devmode.run_checks(repo, (check,), timeout=timeout)
    return {"mode": "host-fallback", "isolated": False,
            "owner_approved": True, **results[0]}
