"""Inert trial measurements. No skill runner, trainer or promotion hook."""
import html
import tempfile
import time
from pathlib import Path

from . import skills
from .autonomy_stop import require_desktop
from .envelope import canonical, sha256_hex
from .ledger import Ledger
from .identity import verify


def reviewed_skill(root, name):
    if not isinstance(name, str) or not skills.NAME_RE.fullmatch(name):
        raise ValueError("Invalid skill identifier")
    expected = Path(root) / name / "SKILL.md"
    if (Path(root).is_symlink() or expected.parent.is_symlink() or expected.is_symlink()
            or expected.with_name("provenance.json").is_symlink()):
        raise ValueError("Linked skill refused")
    skill = skills.get_skill(root, name)
    if Path(skill["path"]) != expected:
        raise ValueError("Skill location mismatch")
    return skill


def approve(root, name, identity, channel, confirm):
    require_desktop(channel)
    if identity is None:
        raise ValueError("Desktop identity required")
    skill = reviewed_skill(root, name)
    digest = skill["sha256"]
    def preview(value, limit):
        # A native text dialog. Show control and direction overrides literally.
        clean = "".join(c if c.isprintable() or c == "\n" else ascii(c)[1:-1]
                        for c in html.escape(value, quote=False))
        return clean if len(clean) <= limit else clean[:limit] + "… [truncated — review full SKILL.md]"

    prompt = ("Enable " + name + "? No actions will run.\nSHA256 " + digest
              + "\nPermissions: " + preview(", ".join(skill["permissions"]), 180)
              + "\nDescription: " + preview(skill["description"], 240)
              + "\n\nSkill text (untrusted)\n" + preview(skill["body"], 900))
    if confirm("Jero · enable this skill?", prompt) is not True:
        raise ValueError("Approval cancelled")
    return skills.approve_skill(root, name, identity=identity, expected_digest=digest)


def verify_trials(ledger, identity):
    if not ledger.verify()[0]:
        return False
    for entry in ledger.entries():
        detail = entry["detail"]
        payload = b"ceti/skill-trial/v1\0" + canonical(detail["metrics"])
        if (entry["kind"] != "skill_trial" or sha256_hex(payload) != entry["ref_hash"]
                or not verify(identity.public_key.hex(), payload, detail["signature"])):
            return False
    return True


def measure(root, state, name, actions, identity):
    if identity is None:
        raise ValueError("Desktop identity required for trial receipts")
    ledger = Ledger(Path(state) / "skill-trials.jsonl")
    if not verify_trials(ledger, identity):
        raise ValueError("Trial ledger needs review")
    start = time.monotonic()
    fields = dict(dry_run=True, executed=0, result="refused", checked=0, denied=0,
                  protected=0, promotion="none")
    try:
        if (not isinstance(actions, (list, tuple)) or not 1 <= len(actions) <= 32 or
                any(type(a) is not str or len(a) > 48 for a in actions)):
            raise ValueError("Provide 1 to 32 short action names")
        skill = reviewed_skill(root, name)
        fields["skill_hash"] = skill["sha256"]
        # A disposable data-only copy. Never copy scripts, imports or state.
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / name
            target.mkdir()
            source = Path(skill["path"])
            data = source.read_bytes()
            if sha256_hex(data) != fields["skill_hash"] or skill["tampered"]:
                raise ValueError("Skill changed before trial")
            (target / "SKILL.md").write_bytes(data)
            provenance = source.with_name("provenance.json")
            if provenance.is_file():
                (target / provenance.name).write_bytes(provenance.read_bytes())
            report = skills.trial_run(folder, name, actions)
        if reviewed_skill(root, name)["sha256"] != fields["skill_hash"]:
            raise ValueError("Skill changed during trial")
        denied = sum(not r["allowed"] for r in report["plan"])
        protected = sum(r.get("tier") == "jero" for r in report["plan"])
        fields.update(result="blocked" if denied else "review" if protected else "allowed",
                      checked=len(actions), denied=denied, protected=protected,
                      promotion="suggest-only" if not denied and not protected else "none")
    finally:
        fields.update(elapsed_ms=int((time.monotonic()-start)*1000), at_ns=time.time_ns())
        payload = b"ceti/skill-trial/v1\0" + canonical(fields)
        receipt = ledger.append("skill_trial", sha256_hex(payload),
                                dict(metrics=fields, signature=identity.sign(payload)))
    return dict(report, benchmark=fields, receipt_hash=receipt["hash"])
