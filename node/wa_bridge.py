"""WhatsApp linked-device bridge supervisor (0.5.1).

Owns the Node/Baileys bridge process (bridge/whatsapp/bridge.mjs),
its pairing state, and the reply path. Session auth state lives only
in runtime/whatsapp-session (gitignored, laptop-local); the state
file node-state/whatsapp.json carries display state only — masked
number, last message time, never QR payloads or session keys.

States: not_paired -> awaiting_scan (QR live) -> paired; close with
a session on disk is "disconnected" (reconnecting), logged_out
returns to not_paired and needs a fresh scan.
"""

import json
import sqlite3
from .wa_outbox import Outbox
from collections import deque
import uuid
import subprocess
import threading
import time
from pathlib import Path

from . import pairing as pairing_mod
from .wa_control import RateLimiter, WhatsAppControl, mask_number, \
    normalize_number

ROOT = Path(__file__).resolve().parent.parent
BRIDGE_DIR = ROOT / "bridge" / "whatsapp"


def find_node(root=ROOT):
    """Bundled Node first (runtime/node), then PATH. No globals."""
    import shutil
    for cand in (root / "runtime" / "node" / "node.exe",
                 root / "runtime" / "node" / "bin" / "node"):
        if cand.exists():
            return str(cand)
    return shutil.which("node")


class WhatsAppBridge:
    def __init__(self, root=ROOT, control=None, node=None,
                 clock=time.time, popen=subprocess.Popen, notice_stopped=None):
        self.root = Path(root)
        self.session_dir = self.root / "runtime" / "whatsapp-session"
        self.state_path = self.root / "node-state" / "whatsapp.json"
        self.control = control or WhatsAppControl()
        self.node = node
        self.clock = clock
        self.popen = popen
        self.proc = None
        self.state = "not_paired"
        self.qr_payload = ""
        self.paired_number = ""
        self.last_message_at = None
        self.last_error = ""
        self.limiter = RateLimiter(clock=clock)
        self._lock = threading.RLock()
        self._outbound = deque()
        self._waiting = None
        self._timer = None
        self.delete_pending = False
        self._load_state()
        self.outbox = Outbox(self.state_path.with_name("wa-outbox.sqlite"), self.control.identity)
        self.queue_error = ""
        try:
            row = self.outbox.load()
            if row and row["queue"]:
                if not self.paired_number or self.paired_number != row["account"]:
                    raise ValueError
                self._outbound.extend((item["cmd"], (notice_stopped or self._unknown_guard)
                                       if item["guarded"] else None) for item in row["queue"])
                self._waiting = row["waiting"]
                if self._waiting:
                    self.last_error = "Delivery unconfirmed. Replies parked to prevent duplicates."
        except (OSError, sqlite3.Error, ValueError, TypeError, IndexError, KeyError, AttributeError):
            self._park()

    def _unknown_guard(self):
        return None

    def _park(self):
        self.queue_error = "WhatsApp queue parked. Inspect wa-outbox.sqlite and node identity."
        return False

    def _persist(self):
        if self.queue_error:
            return False
        try:
            self.outbox.save(self.paired_number, self._outbound, self._waiting)
            return True
        except (OSError, sqlite3.Error, ValueError, TypeError, AttributeError):
            return self._park()

    # -- persisted display state ---------------------------------------
    def _load_state(self):
        try:
            data = json.loads(self.state_path.read_text("utf-8"))
            if not isinstance(data, dict) or not isinstance(data.get("paired_number", ""), str):
                raise ValueError()
        except FileNotFoundError:
            return
        except (OSError, ValueError):
            self.last_error = "Saved pairing state unavailable. Check storage."
            return
        self.paired_number = data.get("paired_number", "")
        self.last_message_at = data.get("last_message_at")
        if self.paired_number and self.session_dir.exists():
            self.state = "disconnected"
            self.control.paired_number = normalize_number(
                self.paired_number)

        if data.get("delete_pending"):
            self._deletion_failed()

    def _deletion_failed(self):
        self.delete_pending = True
        self.state = "cleanup_uncertain"
        self.last_error = "Cannot remove WhatsApp session. Retry unpairing."

    def _save_state(self):
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps({
            "state": self.state,
            "paired_number": self.paired_number,
            "delete_pending": self.delete_pending,
            "last_message_at": self.last_message_at,
        }, indent=2) + "\n", "utf-8")

    def status(self):
        return {
            "state": self.state,
            "label": self.label(),
            "paired_masked": mask_number(self.paired_number)
            if self.paired_number else "",
            "last_message_at": self.last_message_at,
            "outbound_pending": len(self._outbound),
            "awaiting_ack": bool(self._waiting),
            "running": bool(self.proc and self.proc.poll() is None),
            "qr": self.qr_payload if self.state == "awaiting_scan" else "",
            "error": self.queue_error or self.last_error,
            "queue_parked": bool(self.queue_error or self._waiting),
        }

    def label(self):
        if self.delete_pending:
            return self.last_error
        if self.queue_error:
            return self.queue_error
        return {
            "cleanup_uncertain": "Cleanup uncertain. Retry stopping WhatsApp.",
            "not_paired": "not paired",
            "awaiting_scan": "awaiting scan",
            "paired": f"paired {mask_number(self.paired_number)}"
            if self.paired_number else "paired",
            "disconnected": "paired, reconnecting",
        }.get(self.state, self.state)

    # -- lifecycle -------------------------------------------------------
    def start(self):
        with self._lock:
            if self.proc and self.proc.poll() is None:
                return self.status()
            if self.delete_pending:
                return self.status()
            node = self.node or find_node(self.root)
            if not node:
                self.last_error = ("Node runtime not found. Run Install WhatsApp.cmd "
                                   "— it installs a "
                                   "private Node under runtime/.")
                return self.status()
            if not (BRIDGE_DIR / "node_modules" / "@whiskeysockets" /
                    "baileys" / "package.json").is_file():
                self.last_error = ("Bridge dependencies not installed. "
                                   "Run Install WhatsApp.cmd — it installs them "
                                   "locally under bridge/whatsapp/.")
                return self.status()
            self.session_dir.mkdir(parents=True, exist_ok=True)
            self.proc = self.popen(
                [node, str(BRIDGE_DIR / "bridge.mjs"),
                 str(self.session_dir)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, text=True,
                cwd=str(BRIDGE_DIR))
            self.last_error = ""
            if self.state == "not_paired":
                self.state = "awaiting_scan"
            threading.Thread(target=self._reader, daemon=True).start()
            self._save_state()
            return self.status()

    def _reap(self):
        try:
            if self.proc and self.proc.poll() is None:
                try:
                    self.proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
                    self.proc.wait(timeout=5)
        except (OSError, subprocess.SubprocessError):
            self.state = "cleanup_uncertain"
            self.last_error = "Cannot confirm WhatsApp stopped. Retry before reconnecting."
            return False
        self.proc = None
        if self.state == "cleanup_uncertain" and not self.delete_pending:
            self.state = "disconnected" if self.paired_number else "not_paired"
            self.last_error = ""
        return True

    def stop(self):
        with self._lock:
            if self.proc and self.proc.poll() is None:
                self._send({"cmd": "shutdown"})
            if not self._reap():
                return self.status()
            if self.state == "awaiting_scan" and not self.paired_number:
                self.state = "not_paired"
                self.qr_payload = ""
            elif self.state == "paired":
                self.state = "disconnected"
            self._save_state()
            return self.status()

    def unpair(self):
        """Logout + wipe the local session. Re-pair needs a fresh scan."""
        with self._lock:
            if self.proc and self.proc.poll() is None:
                self._send({"cmd": "logout"})
                time.sleep(0.5)
                self._send({"cmd": "shutdown"})
            if not self._reap():
                return self.status()
            import shutil
            try:
                shutil.rmtree(self.session_dir)
            except FileNotFoundError:
                pass
            except OSError:
                self._deletion_failed()
                self._save_state()
                return self.status()
            self.delete_pending = False
            self.last_error = self._discard_pending()
            self.state = "not_paired"
            self.qr_payload = ""
            self.paired_number = ""
            self.control.paired_number = ""
            self._save_state()
            return self.status()

    # -- bridge protocol -------------------------------------------------
    def _send(self, obj):
        if self.proc and self.proc.stdin:
            try:
                self.proc.stdin.write(json.dumps(obj) + "\n")
                self.proc.stdin.flush()
                return True
            except (OSError, ValueError):
                self.last_error = "Bridge write failed. Check the connection."
        return False

    def _reader(self):
        proc = self.proc
        if not proc or not proc.stdout:
            return
        for line in proc.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except ValueError:
                continue
            with self._lock:
                if self.proc is not proc or self.state == "cleanup_uncertain":
                    return
                self.handle_event(event)

    def handle_event(self, event):
        """One bridge event. Public for fixture tests."""
        kind = event.get("type")
        if kind == "qr":
            self.qr_payload = event.get("data", "")
            if self.state != "paired":
                self.state = "awaiting_scan"
        elif kind == "connection":
            if event.get("state") == "open":
                self.state = "paired"
                self.qr_payload = ""
                me = normalize_number(event.get("me", ""))
                if not me:
                    self.state = "disconnected"
                    self.last_error = "Cannot confirm WhatsApp account. Replies held."
                    return
                if self.paired_number and me != self.paired_number:
                    self.last_error = self._discard_pending()
                elif not self._waiting:
                    self.last_error = ""
                if me:
                    self.paired_number = me
                    self.control.paired_number = me
                self._save_state()
                self._flush()
            elif event.get("state") == "close" and self.state == "paired":
                self.state = "disconnected"
                if self._waiting:
                    self.last_error = "Delivery unconfirmed. Holding replies to avoid duplicate sends."
                self._save_state()
        elif kind == "logged_out":
            self.last_error = "WhatsApp session expired. Pair again. " + self._discard_pending()
            self.state = "not_paired"
            self.qr_payload = ""
            self.paired_number = ""
            self.control.paired_number = ""
            self._save_state()
        elif kind == "sent":
            self.control.note_sent(event.get("id", ""))
            if self._waiting and event.get("ref") == self._waiting:
                self._outbound.popleft()
                self._waiting = None
                if not self._persist():
                    return
                self.last_error = ""
                self._flush()
        elif kind == "error":
            self.last_error = "WhatsApp bridge error. Check connection and pending replies."
        elif kind == "message" and self.state == "paired":
            self.last_message_at = int(self.clock())
            self._save_state()
            reply = self.control.handle(event)
            if reply:
                self.deliver(reply)

    def deliver(self, reply, *, stopped=None):
        """Public: send a reply through limiter + bridge (Neon)."""
        if stopped:
            delay = self.limiter.delay_before_next()
            if delay > 0:
                time.sleep(delay)
            if stopped():
                return False
        with self._lock:
            if self.state not in ("paired", "disconnected") or not self.paired_number:
                self.last_error = "WhatsApp unpaired. Reply not queued."
                return False
            if self.queue_error:
                return False
            if len(self._outbound) >= 100:
                self.last_error = "WhatsApp queue full. Reply not queued."
                return False
            cmd = dict(cmd="send", to=reply["to"], text=reply.get("text", ""),
                       ref=uuid.uuid4().hex)
            if reply.get("image"):
                cmd.update(cmd="sendImage", path=str(reply["image"]), caption=cmd.pop("text"))
            self._outbound.append((cmd, stopped))
            if not self._persist():
                self._outbound.pop()
                return False
            self._flush()
            return True

    def _discard_pending(self):
        count = len(self._outbound)
        self._outbound.clear()
        self._waiting = None
        if count:
            self._persist()
        return f"{count} pending replies cancelled." if count else ""

    def _resume(self):
        with self._lock:
            self._timer = None
            self._flush()

    def _flush(self):
        # One in flight. Never replay an ambiguous write across a reconnect.
        if self.queue_error or self.state != "paired" or self._waiting or self._timer:
            return
        while self._outbound:
            cmd, stopped = self._outbound[0]
            decision = stopped() if stopped else False
            if decision is None:
                self.last_error = "Notification parked. Stop status unavailable."
                return
            if decision:
                self._outbound.popleft()
                if not self._persist():
                    return
                self.last_error = "Notification stopped before delivery."
                continue
            delay = self.limiter.delay_before_next()
            if delay > 0 or not self.limiter.allow():
                self._timer = threading.Timer(delay or 1.0, self._resume)
                self._timer.daemon = True
                self._timer.start()
                return
            # Commit the ambiguous boundary BEFORE the first byte can leave.
            self._waiting = cmd["ref"]
            if not self._persist():
                return
            if not self._send(cmd):
                self.state = "disconnected"
                self.last_error = "WhatsApp write failed. Replies held."
            return

    def qr_data_uri(self):
        if not self.qr_payload:
            return None
        return pairing_mod.qr_data_uri(self.qr_payload)
