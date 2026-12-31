"""Local-time quiet hours and cross-process notification reservations."""
from contextlib import closing
from datetime import datetime
from hashlib import sha256
from pathlib import Path
import sqlite3


def quiet_hours(value):
    if not value:
        return None
    parts = value.split("-")
    if len(parts) != 2 or any(not p.isascii() or not p.isdecimal() or len(p) > 2
                              or int(p) > 23 for p in parts):
        raise ValueError("Use local start-end hours, e.g. 22-7")
    return tuple(map(int, parts))


def quiet(now, hours):
    if hours is None:
        return False
    start, end = hours
    return (datetime.fromtimestamp(now).hour - start) % 24 < (end - start) % 24


def reserve(path, key, now, gap, hourly):
    """Reserve before delivery, at most once per day. Never persist bodies."""
    path = Path(path)
    digest = sha256(key.encode()).hexdigest()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path, timeout=1)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS notices (digest TEXT PRIMARY KEY, at REAL)")
            db.execute("DELETE FROM notices WHERE at <= ?", (now-86400,))
            if db.execute("SELECT 1 FROM notices WHERE digest=?", (digest,)).fetchone():
                return "duplicate"
            last, = db.execute("SELECT max(at) FROM notices").fetchone()
            if last is not None and now-last < gap:
                return "rate limited (gap)"
            count, = db.execute("SELECT count(*) FROM notices WHERE at>?", (now-3600,)).fetchone()
            if count >= hourly:
                return "rate limited (hourly)"
            db.execute("INSERT INTO notices VALUES (?,?)", (digest, now))
    except (sqlite3.Error, OSError):
        return "notice history unavailable"
    return None


def release(path, key, now):
    """Undo this attempt only. Do not remove a newer reservation."""
    try:
        with closing(sqlite3.connect(path, timeout=1)) as db, db:
            db.execute("DELETE FROM notices WHERE digest=? AND at=?",
                       (sha256(key.encode()).hexdigest(), now))
        return True
    except (sqlite3.Error, OSError):
        return False
