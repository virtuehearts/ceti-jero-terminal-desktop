"""Local identity, CPU embeddings and persistent execution queue."""

import math, hashlib, json, os, secrets, socket, sqlite3, struct, subprocess, threading, time
from pathlib import Path
from urllib import request
from contextlib import contextmanager
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat


def identity(root):
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    p = root / "identity.dat"
    if not p.exists():
        key = ec.generate_private_key(ec.SECP256K1())
        with open(p, "xb", opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
            f.write(key.private_numbers().private_value.to_bytes(32, "big"))
    raw = p.read_bytes()
    if len(raw) != 32:
        raise ValueError("Invalid identity.dat. Restore your saved identity.")
    key = ec.derive_private_key(int.from_bytes(raw, "big"), ec.SECP256K1())
    pub = key.public_key().public_bytes(Encoding.X962, PublicFormat.CompressedPoint)
    h = hashlib.sha256(pub).hexdigest()
    return dict(
        node_id="hub" + h[:12],
        fingerprint="HUB-" + "-".join(h[i : i + 4].upper() for i in range(0, 16, 4)),
        public_key=pub.hex(),
        hash=h,
    )


class Vectors:
    def __init__(self, app):
        self.app = app
        self.proc = None

    def running(self):
        """Public liveness hook (Neon: no reaching into .proc)."""
        return bool(self.proc and self.proc.poll() is None)

    def close(self):
        p = self.proc
        if p and p.poll() is None:
            p.terminate()
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        self.proc = None

    def start(self):
        if self.proc and self.proc.poll() is None:
            return
        a = self.app
        exe = a.binary("chat")
        model = a.fetch("embeddinggemma-300M-Q8_0.gguf")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        self.url = "http://127.0.0.1:" + str(port)
        self.key = secrets.token_hex(24)
        a.progress("Loading EmbeddingGemma on CPU")
        with (a.RUN / "memory.log").open("w") as log:
            self.proc = subprocess.Popen(
                [
                    exe,
                    "-m",
                    model,
                    "--port",
                    str(port),
                    "--host",
                    "127.0.0.1",
                    "--api-key",
                    self.key,
                    "--embedding",
                    "--pooling",
                    "mean",
                    "-ngl",
                    "0",
                    "--device",
                    "none",
                    "-np",
                    "1",
                    "-c",
                    "2048",
                    "-b",
                    "2048",
                    "-ub",
                    "2048",
                    "-t",
                    "3",
                ],
                stdout=log,
                stderr=log,
                creationflags=a.HIDE,
            )
        for _ in range(300):
            a.check()
            if self.proc.poll() != None:
                break
            try:
                with request.urlopen(self.url + "/health", timeout=1):
                    return
            except OSError:
                time.sleep(0.2)
        self.close()
        raise ValueError("Cannot load EmbeddingGemma. See runtime/memory.log.")

    def embed(self, text, query=False):
        self.start()
        prefix = "task: search result | query: " if query else "title: none | text: "
        req = request.Request(
            self.url + "/v1/embeddings",
            json.dumps({"input": prefix + text[:1100]}).encode(),
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer " + self.key,
            },
        )
        with request.build_opener(self.app.NoRedirect()).open(req, timeout=70) as r:
            v = json.load(r)["data"][0]["embedding"]
        norm = math.hypot(*v)
        if len(v) != 768 or not math.isfinite(norm) or not norm:
            raise ValueError("Invalid embedding")
        return [x / norm for x in v]


class Station:
    def __init__(self, a, home):
        self.a = a
        self.home = home
        self.identity = identity(home)
        self.path = a.RUN / (self.identity["node_id"] + ".sqlite")
        self.vectors = Vectors(a)
        self.quit = threading.Event()
        self.lock = threading.Lock()
        self.current = None
        with self.db() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS memories(id INTEGER PRIMARY KEY,body TEXT UNIQUE,embedding BLOB);
            CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT,body TEXT,options TEXT,due REAL,repeat INTEGER,state TEXT,note TEXT DEFAULT '');
            CREATE TABLE IF NOT EXISTS prefs(id INTEGER PRIMARY KEY,paused INTEGER);
            INSERT OR IGNORE INTO prefs VALUES(1,0);
            """)
            db.execute("BEGIN IMMEDIATE")
            if "attempt" not in {r["name"] for r in db.execute("PRAGMA table_info(jobs)")}:
                db.execute("ALTER TABLE jobs ADD COLUMN attempt TEXT")
                db.execute("UPDATE jobs SET state='review',note='Check legacy job output' "
                           "WHERE state='running'")
            db.execute("UPDATE jobs SET state='queued',note='Checking interrupted job' "
                       "WHERE state='running'")
        self.thread = threading.Thread(target=self.loop, daemon=True)

    @contextmanager
    def db(self):
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=10000")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def remember(self, body):
        body = body.strip()
        if not 0 < len(body) <= 1100:
            raise ValueError("Use 1–1100 characters.")
        vec = self.vectors.embed(body)
        with self.db() as db:
            db.execute(
                "insert or ignore into memories(body,embedding) values (?,?)",
                (body, struct.pack("<768f", *vec)),
            )

    def recall(self, text):
        with self.db() as db:
            rows = db.execute("select * from memories").fetchall()
        if not rows:
            return []
        q = self.vectors.embed(text, True)
        scored = [
            (
                sum(x * y for x, y in zip(q, struct.unpack("<768f", r["embedding"]))),
                r["body"],
            )
            for r in rows
        ]
        return [
            {"score": round(s, 3), "text": t}
            for s, t in sorted(scored, reverse=True)[:3]
        ]

    @staticmethod
    def _queued(db):
        return db.execute("SELECT COUNT(*) FROM jobs WHERE state='queued'").fetchone()[0]

    def queue_counts(self):
        with self.db() as db:
            return {"queued": self._queued(db)}

    def listing(self):
        with self.db() as db:
            db.execute("BEGIN")
            return dict(
                identity=self.identity,
                station_queued=self._queued(db),
                paused=bool(db.execute("select paused from prefs").fetchone()[0]),
                jobs=[
                    dict(x)
                    for x in db.execute(
                        "select id,kind,substr(body,1,125) as body,due,repeat,state,note from jobs order by case state when 'running' then 0 when 'queued' then 1 else 2 end,case when state='queued' then due else -id end,id limit 120"
                    )
                ],
                memories=[
                    dict(x)
                    for x in db.execute("select id,body from memories order by id desc")
                ],
                progress=self.a.status,
            )

    def _approve_vm(self, db, job_id):
        from node import recovery
        row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row["kind"] == "vm":
            pair = recovery.prepare(self.a.signed_dispatch(), row, local_action=True)
            db.execute("UPDATE jobs SET attempt=? WHERE id=?", (json.dumps(pair), job_id))

    def control(self, d):
        cmd = d["cmd"]
        with self.lock, self.db() as db:
            if cmd == "add":
                kind = d["kind"]
                if kind not in ("image", "research", "vm"):
                    raise ValueError("Invalid job")
                seconds = int(d.get("repeat", 0))
                if seconds not in (0, 3600, 86400, 604800):
                    raise ValueError("Invalid interval")
                due = float(d.get("due") or time.time())
                if not math.isfinite(due):
                    raise ValueError("Invalid schedule")
                texts = d["items"]
                if not 1 <= len(texts) <= 32 or any(
                    not 0 < len(t.strip()) <= (64000 if kind == "vm" else 3000)
                    for t in texts
                ):
                    raise ValueError(
                        "Use 1–32 nonempty entries, up to 3000 characters each."
                    )
                if kind == "vm" and (
                    seconds
                    or not d.get("whpx")
                    or d.get("lang") not in ("python", "shell")
                ):
                    raise ValueError("Queued VM runs require WHPX and cannot repeat.")
                options = json.dumps(
                    dict(
                        lang=d.get("lang"),
                        seconds=int(d.get("seconds", 300)),
                        whpx=True,
                        cpu=bool(d.get("cpu")),
                        gpu=str(d.get("gpu", "auto")),
                        eco=bool(d.get("eco")),
                    )
                )
                for text in texts:
                    job_id = db.execute(
                        "insert into jobs(kind,body,options,due,repeat,state) "
                        "values(?,?,?,?,?,'queued')",
                        (kind, text.strip(), options, due, seconds)).lastrowid
                    if kind == "vm":
                        self._approve_vm(db, job_id)
            elif cmd == "forget":
                db.execute("delete from memories where id=?", (int(d["id"]),))
            elif cmd == "pause":
                db.execute("update prefs set paused=?", (int(bool(d["value"])),))
            elif cmd == "cancel":
                i = int(d["id"])
                db.execute(
                    "update jobs set state='cancelled' where id=? and state in ('queued','running')",
                    (i,),
                )
                if self.current == i:
                    self.a.cancel.set()
            elif cmd == "retry":
                db.execute(
                    "update jobs set repeat=0 where id=? and state='failed'",
                    (int(d["id"]),),
                )
                changed = db.execute(
                    "update jobs set state='queued',due=?,note='',attempt=NULL where id=? and state in ('failed','cancelled')",
                    (time.time(), int(d["id"])),
                )
                if changed.rowcount:
                    self._approve_vm(db, int(d["id"]))
            elif cmd == "review_resolve":
                # Local-owner only: Station.control is the desktop UI
                # path; remote/WhatsApp never reach here.
                from node import review as review_mod
                ledger = None
                try:
                    ledger = self.a.signed_dispatch().ledger
                except Exception:
                    ledger = None
                result = review_mod.resolve(
                    db, int(d["id"]), d["action"], owner_local=True,
                    ledger=ledger, note=str(d.get("note", "")))
                if result["new_job"]:
                    row = db.execute("SELECT * FROM jobs WHERE id=?",
                                     (result["new_job"],)).fetchone()
                    if row["kind"] == "vm":
                        self._approve_vm(db, result["new_job"])
            elif cmd == "approve_pending":
                # Owner approves a stricter-policy recovered job:
                # signed jero decision saved with the attempt.
                from node import envelope as signed_env
                row = db.execute("SELECT * FROM jobs WHERE id=?",
                                 (int(d["id"]),)).fetchone()
                if row is None or row["state"] != "pending":
                    raise ValueError("Job is not pending approval.")
                job, _ = json.loads(row["attempt"])
                dispatch = self.a.signed_dispatch()
                decision = signed_env.make_decision(
                    dispatch.identity, job, "approve", "jero",
                    reason="local owner pending review")
                db.execute(
                    "UPDATE jobs SET state='queued',due=?,attempt=?,"
                    "note='owner approved pending job' WHERE id=?",
                    (time.time(), json.dumps([job, decision]),
                     int(d["id"])))
            elif cmd == "clear":
                db.execute("delete from jobs where state in ('done','cancelled')")
            else:
                raise ValueError("Invalid action")

    def _execute(self, row, env):
        a = self.a
        options = json.loads(row["options"])
        if row["kind"] == "image":
            with self.db() as db:
                more = db.execute(
                    "select count(*) from jobs where state='queued' "
                    "and kind='image' and due<=?", (time.time(),)).fetchone()[0]
            return a.render(dict(options, prompt=row["body"],
                                 envelope_hash=env["envelope_hash"],
                                 defer_reload=bool(more)))
        if row["kind"] == "vm":
            data = dict(options, action="vm", code=row["body"])
            result = a.chamber.execute(data, a.RUN, a.ASSETS, a.fetch, a.cancel, a.progress)
            name = "QEMU-" + env["envelope_hash"] + ".md"
            (a.WORK / name).write_text(
                "Exit " + str(result["rc"]) + "\n\n" + result["text"], "utf8")
            return {"name": name}
        return {"name": a.research(row["body"], options)}

    def once(self):
        from node import recovery
        a = self.a
        with self.lock, self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if self.quit.is_set() or db.execute("select paused from prefs").fetchone()[0]:
                return
            rows = db.execute(
                "select * from jobs where state='queued' and due<=? order by due,id",
                (time.time(),),
            ).fetchall()
            if not rows:
                return
            # 0.9.7 queue packing: render batches contiguous under
            # one MOSS load, CPU/research backfill, chat preempts
            # between images via GATE (station yields while chat runs).
            try:
                from node.loop import order_station_jobs
                order = order_station_jobs(
                    [dict(r) for r in rows],
                    chat_waiting=bool(getattr(a, "chat_waiting", False)))["order"]
                by_id = {r["id"]: r for r in rows}
                row = by_id[order[0]]
            except Exception:
                row = rows[0]
            # 0.10 thermal/power governor: render batches pause on
            # heat/power/battery; job stays queued, note says why.
            if row["kind"] == "image":
                try:
                    from node import governor
                    reading = (a.governor_probe()
                               if hasattr(a, "governor_probe")
                               else governor.probe())
                    verdict = governor.decide(reading)
                    if verdict["pause_renders"]:
                        db.execute(
                            "UPDATE jobs SET note=? WHERE id=?",
                            ("governor pause: "
                             + "; ".join(verdict["reasons"]))[:350],
                            row["id"])
                        return
                except Exception:
                    pass  # governor failure never blocks the queue
            try:
                dispatch = a.signed_dispatch()
                attempt = recovery.prepare(dispatch, row)
            except recovery.PendingApproval as exc:
                db.execute(
                    "UPDATE jobs SET state='pending',attempt=?,note=? "
                    "WHERE id=?",
                    (json.dumps([exc.job, None]),
                     f"{exc.tier}-tier pending owner approval"[:350],
                     row["id"]))
                return
            except Exception as exc:
                db.execute("UPDATE jobs SET state='review',note=? WHERE id=?",
                           (str(exc)[:350], row["id"]))
                return
            db.execute("update jobs set state='running',attempt=? where id=?",
                       (json.dumps(attempt), row["id"]))
            a.cancel.clear()
            self.current = row["id"]
        try:
            note = recovery.resume(dispatch, row, attempt,
                                   lambda env: self._execute(row, env))
            state = "done"
        except Exception as exc:
            # Retry only a verified failure. Unknown effects need reconciliation.
            state, note = "review", str(exc)[:350]
            try:
                result = dispatch.transport.result_for(attempt[0]["envelope_hash"])
                if result and result.get("status") == "failed":
                    recovery.verify_receipt(dispatch, attempt[0], result)
                    if dispatch.ledger.verify()[0]:
                        state = "failed"
            except Exception:
                pass
        with self.lock, self.db() as db:
            self.current = None
            changed = db.execute(
                "update jobs set state=?,note=? where id=? and state='running'",
                (state, note, row["id"]),
            ).rowcount
            if changed and row["repeat"] and state in ("done", "failed"):
                interval = row["repeat"]
                due = (
                    row["due"]
                    + max(1, int((time.time() - row["due"]) // interval) + 1) * interval
                )
                db.execute(
                    "insert into jobs(kind,body,options,due,repeat,state) values(?,?,?,?,?,'queued')",
                    (row["kind"], row["body"], row["options"], due, interval),
                )
        a.progress("Ready")
        hook = getattr(a, "on_job_outcome", None)
        if hook is not None:
            try:
                hook(row["id"], state, note)
            except Exception:
                pass  # notify/memory never blocks the queue

    def loop(self):
        while not self.quit.wait(0.75):
            if not self.a.GATE.acquire(False):
                continue
            try:
                self.once()
            except Exception as e:
                self.a.progress("Worker error: " + str(e)[:120])
            finally:
                self.a.GATE.release()

    def shutdown(self):
        self.quit.set()
        self.a.cancel.set()
        self.vectors.close()
        self.a.unload()
        if self.thread.is_alive():
            self.thread.join(4)
