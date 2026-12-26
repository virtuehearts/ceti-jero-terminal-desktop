"""Google Drive sync — plan logic + interface, no live credentials.

What syncs: Studio results (renders + JSON sidecars, reports) up to a
Drive folder; job proposals/decisions/results optionally mirrored so
Mya and the laptop can see each other even if git is down. OAuth is
done on the laptop by Jero; tokens live in local untracked config,
never in this repo or in envelopes.

Conflict rules:
  - Studio files: local wins (the laptop is the source of truth);
    a differing remote copy is overwritten, and the plan says so.
  - Ledger: append-only — a remote ledger is never overwritten or
    merged silently; divergence is a conflict for a human.
  - Envelopes/decisions/results: immutable by hash; missing copies
    copy across, differing content under one hash is a conflict.
"""

IMMUTABLE_DIRS = ("jobs/proposals", "jobs/decisions", "jobs/results")


def plan(local, remote):
    """local/remote: {relative_path: sha256}. Return the sync plan."""
    uploads, downloads, conflicts = [], [], []
    for path, digest in sorted(local.items()):
        if path not in remote:
            uploads.append(path)
        elif remote[path] != digest:
            if path.endswith("ledger.jsonl") or any(
                    path.startswith(d + "/") for d in IMMUTABLE_DIRS):
                conflicts.append(path)
            else:
                uploads.append(path)  # Studio: local wins, stated openly
    for path in sorted(remote):
        if path not in local and not path.endswith("ledger.jsonl"):
            downloads.append(path)
    return {"uploads": uploads, "downloads": downloads,
            "conflicts": conflicts}


class DriveSync:
    """Interface stub. A real client is wired on the laptop after Jero
    completes OAuth there; until then every call refuses plainly."""

    def __init__(self, folder_id=None, token_path=None):
        self.folder_id = folder_id
        self.token_path = token_path

    @property
    def paired(self):
        return bool(self.folder_id and self.token_path)

    def sync(self, local, remote):
        if not self.paired:
            raise PermissionError(
                "Drive not paired: complete OAuth on the laptop first")
        return plan(local, remote)
