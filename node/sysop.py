"""SysOp identity — the human who commands this terminal.

First start asks the user's name: "ENTER SYSOP NAME". The name is
stored locally in node-state/sysop.json (never in the repo), used
for greetings, the command deck header, and approval cards. Public
builds ask; no name is hardcoded. Skipping keeps the default
"SYSOP" and the name can be changed later.
"""

import json
import re
from pathlib import Path

DEFAULT_NAME = "SYSOP"
_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ]{1,11}$")


def validate_name(raw):
    """Return the cleaned SysOp name or raise ValueError plainly."""
    name = " ".join(str(raw or "").split())
    if not (2 <= len(name) <= 12) or not _NAME_RE.match(name):
        raise ValueError(
            "SysOp name must be 2-12 characters: letters, numbers, "
            "and spaces.")
    return name


def profile_path(node_root):
    return Path(node_root) / "node-state" / "sysop.json"


def load_sysop(node_root):
    """{'name': str, 'asked': bool, 'needs_name': bool}.

    needs_name is True until the user answers (or skips) once.
    """
    path = profile_path(node_root)
    try:
        data = json.loads(path.read_text("utf8"))
        name = validate_name(data.get("name"))
        return {"name": name, "asked": True, "needs_name": False}
    except (OSError, ValueError, AttributeError):
        return {"name": DEFAULT_NAME, "asked": False,
                "needs_name": True}


def save_sysop(node_root, raw_name=None, skip=False):
    """Store the SysOp name (or the SYSOP default when skipped)."""
    name = DEFAULT_NAME if skip else validate_name(raw_name)
    path = profile_path(node_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"name": name, "role": "SysOp"},
                              indent=2) + "\n", "utf8")
    tmp.replace(path)
    return {"name": name, "asked": True, "needs_name": False}
