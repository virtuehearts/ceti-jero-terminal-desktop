"""Dev mode (0.6): Mya takes over Jero Terminal game development.

Loop: read -> plan -> edit -> test/lint -> screenshot -> commit on a
branch -> receipt. Merge and push are Jero-tier, enforced here in code
outside the model: commit_branch refuses main/master and never pushes.
Model routing is explicit: local Heretic first, cloud free only for hard
planning, provider/model named in the job, never a silent switch.
"""
import json, subprocess, sys, time
from pathlib import Path

ALLOWED_CHECKS = {
    "unittest": [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
    "pytest": [sys.executable, "-m", "pytest", "-q"],
    "compile": [sys.executable, "-m", "compileall", "-q", "."],
}
PROTECTED_BRANCHES = {"main", "master"}

def route_model(complexity="normal", cloud=None):
    """Explicit routing. Hard planning may name a free cloud route;
    everything else is local Heretic. No silent fallback either way."""
    if complexity == "hard":
        if not cloud or not cloud.get("provider") or not cloud.get("model"):
            raise ValueError("hard planning needs explicit cloud provider+model")
        return {"route": "cloud", "provider": cloud["provider"],
                "model": cloud["model"], "reason": "hard planning, explicit"}
    return {"route": "local", "provider": "local", "model": "heretic",
            "reason": "local first"}

def plan(repo, goal, complexity="normal", cloud=None):
    repo = Path(repo)
    files = [str(p.relative_to(repo)) for p in sorted(repo.rglob("*"))
             if p.is_file() and ".git" not in p.parts][:200]
    return {"goal": goal, "repo": str(repo), "files_seen": files,
            "routing": route_model(complexity, cloud),
            "steps": ["read", "plan", "edit", "test", "screenshot",
                      "commit-branch", "receipt"],
            "merge_push_tier": "jero"}

def _safe(repo, rel):
    repo = Path(repo).resolve(); target = (repo / rel).resolve()
    if repo not in target.parents and target != repo:
        raise ValueError(f"path escapes repo: {rel}")
    if ".git" in target.parts:
        raise ValueError("refusing to edit .git")
    return target

def apply_edits(repo, edits):
    """edits: [{path, content}] full-file writes inside the repo only."""
    written = []
    for edit in edits:
        target = _safe(repo, edit["path"])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(edit["content"], "utf-8")
        written.append(edit["path"])
    return written

def run_checks(repo, checks=("compile",), timeout=600):
    results = []
    for name in checks:
        if name not in ALLOWED_CHECKS:
            raise ValueError(f"check not allowlisted: {name}")
        proc = subprocess.run(ALLOWED_CHECKS[name], cwd=repo,
                              capture_output=True, text=True, timeout=timeout)
        results.append({"check": name, "exit": proc.returncode,
                        "tail": (proc.stdout + proc.stderr)[-2000:]})
    return results

def diff(repo):
    proc = subprocess.run(["git", "-C", str(repo), "diff", "--stat"],
                          capture_output=True, text=True)
    patch = subprocess.run(["git", "-C", str(repo), "diff"],
                           capture_output=True, text=True)
    return {"stat": proc.stdout, "patch": patch.stdout[:20000]}

def commit_branch(repo, branch, message):
    if branch in PROTECTED_BRANCHES or not branch.startswith("mya/"):
        raise ValueError("dev commits go on mya/* branches; merge/push is Jero-tier")
    def git(*args):
        proc = subprocess.run(["git", "-C", str(repo), *args],
                              capture_output=True, text=True)
        if proc.returncode:
            raise RuntimeError(proc.stderr.strip())
        return proc.stdout.strip()
    git("checkout", "-B", branch); git("add", "-A")
    git("commit", "-m", message)
    return {"branch": branch, "commit": git("rev-parse", "HEAD"),
            "pushed": False, "merged": False,
            "next": "Jero reviews diff, then merge/push (Jero tier)"}

def receipt(repo, goal, edits, checks, commit=None, now=None):
    return {"schema": "ceti-dev-receipt/1", "goal": goal, "repo": str(repo),
            "edits": edits, "checks": checks, "commit": commit,
            "created_at": int(time.time() if now is None else now)}
