"""Windows 24/7 recovery helpers (0.11.20, Grok build 6).

Sleep/resume gap detection, NTFS sharing-violation handling
(retry once, then park in review — never silent loss or duplicate),
and a clean-profile report with plain recovery copy. Physical
Windows confirmation remains owed; these paths are fixture-tested.
"""
import errno
from pathlib import Path

# Windows ERROR_SHARING_VIOLATION / ERROR_LOCK_VIOLATION
SHARING_VIOLATION = 32
LOCK_VIOLATION = 33


def is_sharing_violation(exc):
    if not isinstance(exc, OSError):
        return False
    winerror = getattr(exc, "winerror", None)
    if winerror in (SHARING_VIOLATION, LOCK_VIOLATION):
        return True
    return exc.errno in (errno.EACCES, errno.EBUSY) and \
        "sharing" in str(exc).lower()


def write_with_retry(write_fn, *, sleep=lambda s: None):
    """Run write_fn; on sharing violation back off and retry once.
    Persistent failure parks: returns review state, never raises
    into a duplicate result and never silently skips."""
    try:
        return {"state": "written", "result": write_fn(),
                "attempts": 1}
    except OSError as exc:
        if not is_sharing_violation(exc):
            raise
        sleep(0.5)
        try:
            return {"state": "written", "result": write_fn(),
                    "attempts": 2}
        except OSError as exc2:
            if not is_sharing_violation(exc2):
                raise
            return {"state": "review", "attempts": 2,
                    "reason": f"NTFS sharing violation persisted: "
                              f"{exc2}; job parked, no duplicate"}


def gap_detected(last_beat, now, interval_s):
    """Sleep/resume: wall clock jumped >2x heartbeat interval."""
    try:
        gap = float(now) - float(last_beat)
        interval = float(interval_s)
    except (TypeError, ValueError):
        return {"gap": False, "reason": "unreadable clock"}
    if interval <= 0:
        return {"gap": False, "reason": "bad interval"}
    if gap > 2 * interval:
        return {"gap": True, "gap_s": gap,
                "action": "single catch-up tick; missed runs collapse"}
    return {"gap": False, "gap_s": max(0.0, gap)}


def clean_profile_report(root):
    """Plain first-run state for a disposable profile. Names the
    recovery path for each missing piece; invents nothing."""
    root = Path(root)
    issues = []
    if not (root / "identity.dat").exists() and \
            not (root / "node-state" / "identity.dat").exists():
        issues.append("identity will be created on first use; "
                      "back up identity.dat privately, never share it")
    voice = root / "runtime" / "voice"
    if not voice.exists():
        issues.append("voice model not installed — run "
                      "Install Voice.cmd")
    if not (root / "runtime" / "webview2.marker").exists():
        issues.append("WebView2 required for desktop window; "
                      "worker mode still runs without it")
    return {"clean": not issues, "issues": issues,
            "physical_windows": "not measured here"}
