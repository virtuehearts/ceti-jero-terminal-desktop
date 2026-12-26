"""GitHub pairing + uploading (0.6), the way Mya-here does it.

Per-repo deploy key: keypair generated on the laptop, private key in
runtime/github/ (gitignored, never leaves the laptop, never in an
envelope), public key shown for Jero to add. Device-flow OAuth is the
API option (token local only). Bundled-Chromium browser route covers
what the API cannot (create repo, add deploy key) with Jero present
for 2FA. Pushes, uploads and releases are Jero-tier jobs.
"""
import json, subprocess
from pathlib import Path

STATES = ("unpaired", "key_generated", "awaiting_jero_add", "paired",
          "oauth_pending", "paired_oauth", "browser_pending")
BROWSER_TASKS = ("create_repository", "add_deploy_key", "repo_settings")

class GitHubPairing:
    def __init__(self, root, repo):
        self.root = Path(root); self.repo = repo
        self.state = "unpaired"
        self.key_path = self.root / "runtime" / "github" / (
            repo.replace("/", "_") + "_ed25519")

    def _set(self, state):
        assert state in STATES; self.state = state; return state

    def generate_deploy_key(self, runner=subprocess.run):
        self.key_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.key_path.exists():
            proc = runner(["ssh-keygen", "-t", "ed25519", "-N", "",
                           "-C", f"mya-laptop {self.repo}",
                           "-f", str(self.key_path)],
                          capture_output=True, text=True)
            if proc.returncode: raise RuntimeError(proc.stderr.strip())
        self._set("awaiting_jero_add")
        return self.public_key()

    def public_key(self):
        pub = Path(str(self.key_path) + ".pub")
        return pub.read_text("utf-8").strip() if pub.exists() else ""

    def confirm_added(self):
        if self.state != "awaiting_jero_add":
            raise ValueError(f"cannot confirm from {self.state}")
        return self._set("paired")

    def start_device_oauth(self):
        return {"state": self._set("oauth_pending"),
                "url": "https://github.com/login/device",
                "note": "Jero enters the code; token stored local only"}

    def confirm_oauth(self):
        if self.state != "oauth_pending":
            raise ValueError(f"cannot confirm oauth from {self.state}")
        return self._set("paired_oauth")

    def browser_task(self, task):
        if task not in BROWSER_TASKS:
            raise ValueError(f"unknown browser task {task}")
        self._set("browser_pending")
        return {"task": task, "repo": self.repo,
                "route": "bundled Chromium, Jero present for 2FA",
                "url": f"https://github.com/{self.repo}"}

    def push_command(self, branch):
        if self.state not in ("paired", "paired_oauth"):
            raise ValueError("not paired — no push route")
        if branch in ("main", "master"):
            raise ValueError("pushing main is Jero-tier, never automatic")
        return {"argv": ["git", "push", "origin", branch],
                "env": {"GIT_SSH_COMMAND":
                        f"ssh -i {self.key_path} -o IdentitiesOnly=yes"},
                "tier": "jero", "branch": branch}

    def pr_payload(self, branch, title, body=""):
        return {"title": title, "head": branch, "base": "main",
                "body": body, "tier": "jero",
                "note": "API call uses local token; token never in envelope"}

    def label(self):
        return {"unpaired": "GitHub: not paired",
                "awaiting_jero_add": "GitHub: add my deploy key",
                "paired": f"GitHub: paired ({self.repo})",
                "paired_oauth": f"GitHub: paired OAuth ({self.repo})",
                "oauth_pending": "GitHub: awaiting device code",
                "browser_pending": "GitHub: browser task open",
                "key_generated": "GitHub: key generated"}[self.state]
