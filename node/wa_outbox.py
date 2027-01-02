"""One signed SQLite checkpoint. The prior digest fences concurrent supervisors."""
from contextlib import closing
import json
import os
import sqlite3
from . import envelope, identity


class Outbox:
    def __init__(self, path, actor):
        self.path, self.actor = path, actor
        self.revision = None

    def load(self):
        if self.path.is_symlink():
            raise ValueError
        if not self.path.exists():
            return None
        with closing(sqlite3.connect(self.path.absolute().as_uri()+"?mode=ro", uri=True)) as db:
            if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise ValueError
            (raw, signature), = db.execute("SELECT body,signature FROM checkpoint").fetchall()
        if not self.actor or not identity.verify(self.actor.public_key.hex(), raw, signature):
            raise ValueError
        row = json.loads(raw)
        if (row["schema"] != "wa-outbox-1" or row["node"] != self.actor.node_id
                or not isinstance(row["queue"], list) or len(row["queue"]) > 100
                or (row["waiting"] and row["waiting"] != row["queue"][0]["cmd"]["ref"])):
            raise ValueError
        self.revision = envelope.sha256_hex(raw)
        return row

    def save(self, account, queue, waiting):
        if not self.actor or self.path.is_symlink():
            raise ValueError
        raw = envelope.canonical(dict(schema="wa-outbox-1", node=self.actor.node_id,
            previous=self.revision, account=account, waiting=waiting,
            queue=[dict(cmd=cmd, guarded=guard is not None) for cmd, guard in queue]))
        signature = self.actor.sign(raw)
        if self.revision is None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            os.close(os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        with closing(sqlite3.connect(self.path.absolute().as_uri()+"?mode=rw", uri=True)) as db, db:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("PRAGMA secure_delete=ON")
            db.execute("BEGIN IMMEDIATE")
            if self.revision is None:
                db.execute("CREATE TABLE checkpoint(body BLOB, signature TEXT)")
            else:
                (old, sig), = db.execute("SELECT body,signature FROM checkpoint").fetchall()
                if (envelope.sha256_hex(old) != self.revision or
                        not identity.verify(self.actor.public_key.hex(), old, sig)):
                    raise ValueError
                db.execute("DELETE FROM checkpoint")
            db.execute("INSERT INTO checkpoint VALUES (?,?)", (raw, signature))
        self.revision = envelope.sha256_hex(raw)
