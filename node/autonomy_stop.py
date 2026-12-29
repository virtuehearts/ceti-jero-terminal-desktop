"""Persistent stop shared by writing, general autonomy and scheduled work."""
import functools
import json
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from .identity import verify


def _message(state):
    return b"ceti/autonomy-stop/v1\0" + json.dumps(state, sort_keys=True).encode()


@functools.lru_cache(maxsize=128)
def _cached_verify(public_key, message, signature):
    return verify(public_key, message, signature)


def cached_verify(public_key, message, signature):
    """Cache verification of identical signed bytes read during monitoring."""
    if not isinstance(signature, str):
        return False
    return _cached_verify(public_key, message, signature)


class DesktopChannel:
    """Local desktop composition root only. Never expose this to remote,
    WhatsApp, tool or model callers. Free-text labels are not channels."""
    __slots__ = ()
    origin = "desktop"


def require_desktop(channel):
    if type(channel) is not DesktopChannel:
        raise ValueError("Trusted desktop channel required; WhatsApp and unknown "
                         "origins cannot approve or recover protected work")


class SharedStop:
    def __init__(self, root, identity):
        self.directory = Path(root) / "node-state"
        self.path = self.directory / "autonomy-stop.sqlite3"
        self.identity = identity

    def _load(self, db):
        row = db.execute("SELECT body,sig FROM current WHERE id=1").fetchone()
        if not row:
            raise ValueError("Invalid shared autonomy stop")
        state = json.loads(row[0])
        if not cached_verify(self.identity.public_key.hex(), _message(state), row[1]):
            raise ValueError("Invalid shared autonomy stop or different identity")
        return state

    def read(self):
        if not self.path.exists():
            return dict(stopped=False, stops=0, epoch=0)
        # A concurrent _change() may have created the file before its
        # table; retry briefly instead of reporting a corrupt stop.
        for attempt in range(50):
            try:
                with closing(sqlite3.connect(self.path, timeout=15)) as db:
                    return self._load(db)
            except sqlite3.OperationalError as exc:
                if "no such table" not in str(exc) or attempt == 49:
                    raise ValueError("Invalid shared autonomy stop") from exc
                time.sleep(0.01)
            except sqlite3.DatabaseError as exc:
                raise ValueError("Invalid shared autonomy stop") from exc

    def _change(self, stop):
        if not stop and not self.path.exists():
            return dict(stopped=False, stops=0, epoch=0)
        self.directory.mkdir(parents=True, exist_ok=True)
        existed = self.path.exists()
        db = sqlite3.connect(self.path, timeout=15)
        changed = False
        try:
            db.execute("BEGIN IMMEDIATE")
            exists = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='current'"
            ).fetchone()
            if exists:
                state = self._load(db)
            elif not existed:
                db.execute("CREATE TABLE current "
                           "(id INTEGER PRIMARY KEY, body TEXT, sig TEXT)")
                state = dict(stopped=False, stops=0, epoch=0)
            else:
                raise ValueError("Invalid shared autonomy stop")
            if stop:
                state["stopped"] = True
                state["stops"] += 1
                state["epoch"] += 1
                changed = True
            elif state["stopped"]:
                state["stopped"] = False
                state["epoch"] += 1
                changed = True
            if changed:
                db.execute("REPLACE INTO current VALUES(1,?,?)",
                           (json.dumps(state), self.identity.sign(_message(state))))
                db.commit()
            else:
                db.rollback()
        finally:
            db.close()
        if changed:
            try:
                with (self.directory / "sysop-audit.log").open("a", encoding="utf8") as f:
                    f.write(json.dumps(dict(
                        ts=int(time.time()),
                        event="autonomy.shared_stop" if stop else "autonomy.shared_release",
                        stops=state["stops"], epoch=state["epoch"])) + "\n")
                    f.flush()
                    os.fsync(f.fileno())
            except OSError:
                # The signed stop is already durable; an audit failure must
                # not prevent the caller from applying its local stop too.
                if not stop:
                    raise
        return state

    def stop(self):
        return self._change(True)

    def release(self, channel):
        require_desktop(channel)
        return self._change(False)

    def enable_loop(self, local, channel):
        """Explicit enable of one loop. Other loops remain blocked until
        each is explicitly enabled; the existing scheduler resumes.
        Desktop-only (Neon P0): releasing a shared stop is a SysOp act,
        same boundary as release()."""
        require_desktop(channel)
        shared = self._change(False)
        local["shared_stops"] = shared["stops"]
        return shared

    def blocked(self, local, shared=None):
        shared = self.read() if shared is None else shared
        return local.get("shared_stops", 0) != shared["stops"]
