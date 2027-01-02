"""Mya's voice: PocketTTS (Mya-03), always on by default.

This is the queue logic, not the synthesizer. The desktop app injects
a `synthesize(text) -> audio_ref` callable (the speak.py / PocketTTS
path); this module decides what gets spoken, in what order, and when
to stop. Text is always shown alongside — voice never replaces it.

Rules (Jero, 2026-12-26): TTS always on. Spoken replies and material
notifications (job done/failed, approval needed, heartbeat material
change) go through one queue. Interrupt cuts the current line and
drops queued chatter, keeping urgent lines. Mute silences output but
keeps the queue honest (lines are marked muted, not spoken).
"""

import threading
import time

DEFAULT_CONFIG = {
    "tts_always_on": True,
    "muted": False,
    "volume": 0.9,
    "voice": "mya-03",
    "engine": "pocket-tts",
}

KINDS = ("reply", "job", "approval", "heartbeat", "system")
URGENT = ("approval", "system")


class VoiceQueue:
    """Thread-safe spoken-line queue with mute/interrupt/volume."""

    def __init__(self, synthesize=None, config=None):
        self.config = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        self._synthesize = synthesize
        self._lock = threading.Lock()
        self._queue = []
        self._speaking = None
        self._seq = 0
        self.history = []

    # -- configuration -------------------------------------------------
    @property
    def always_on(self):
        return bool(self.config["tts_always_on"])

    @property
    def muted(self):
        return bool(self.config["muted"]) or not self.always_on

    def _drain_queue_muted(self):
        # Queued lines must not speak stale after a later unmute:
        # muting marks them muted and clears the queue (0.11.11).
        # Urgent approval/system lines survive mute (Mya's home:
        # a parked approval must still be announced).
        kept = []
        for line in self._queue:
            if line.get("urgent"):
                kept.append(line)
            else:
                line["state"] = "muted"
        self._queue = kept

    def set_muted(self, muted):
        with self._lock:
            self.config["muted"] = bool(muted)
            if self.muted:
                self._drain_queue_muted()
            return self.config["muted"]

    def set_always_on(self, on):
        with self._lock:
            self.config["tts_always_on"] = bool(on)
            if self.muted:
                self._drain_queue_muted()
            return self.config["tts_always_on"]

    def set_volume(self, volume):
        volume = max(0.0, min(1.0, float(volume)))
        with self._lock:
            self.config["volume"] = volume
            return volume

    # -- queue ---------------------------------------------------------
    def enqueue(self, text, kind="reply", message_id=None,
                urgent=False):
        """Queue a line to speak. Returns the line record.

        When muted / not always-on the line is still recorded (text is
        always shown) with state 'muted' and never synthesized.
        Urgent approval/system lines are the one exception: mute is
        respected for everything else, a parked approval still speaks.
        """
        urgent = bool(urgent) and kind in URGENT
        if kind not in KINDS:
            raise ValueError(f"unknown voice kind {kind!r}")
        text = " ".join(str(text).split())[:700]
        if not text:
            raise ValueError("empty voice line")
        with self._lock:
            self._seq += 1
            line = {
                "seq": self._seq,
                "kind": kind,
                "text": text,
                "state": "muted" if self.muted and not urgent else "queued",
                "urgent": urgent,
                "volume": self.config["volume"],
                "voice": self.config["voice"],
                "message_id": message_id,
                "at": time.time(),
            }
            if line["state"] == "queued":
                self._queue.append(line)
            self.history.append(line)
            return dict(line)

    def notify(self, event, text, urgent=False):
        """Material notifications: job/approval/heartbeat events."""
        kind = {"job_done": "job", "job_failed": "job",
                "approval_needed": "approval",
                "heartbeat": "heartbeat"}.get(event, "system")
        return self.enqueue(text, kind=kind, urgent=urgent)

    def next_line(self, kind=None, seq=None, message_id=None):
        """Pop the next matching line (Astra #9): a reply clip binds
        to its originating message/seq; notifications drain
        separately and can never attach to a chat reply."""
        with self._lock:
            for i, line in enumerate(self._queue):
                if self.muted and not line.get("urgent"):
                    continue
                if kind is not None and line["kind"] != kind:
                    continue
                if seq is not None and line["seq"] != seq:
                    continue
                if message_id is not None \
                        and line.get("message_id") != message_id:
                    continue
                line = self._queue.pop(i)
                line["state"] = "speaking"
                self._speaking = line
                return dict(line)
            return None

    def take(self, seq=None, message_id=None):
        """Take a bound reply, or a notification when unaddressed.

        Reconciles PR #15 with 0.9.2: seq/message_id select only the
        originating reply; no address selects only non-reply lines,
        so briefings/jobs can never attach to a chat message. The
        taken line is marked speaking like next_line().
        """
        if seq is None and message_id is None:
            with self._lock:
                for i, line in enumerate(self._queue):
                    if self.muted and not line.get("urgent"):
                        continue
                    if line["kind"] != "reply":
                        line = self._queue.pop(i)
                        line["state"] = "speaking"
                        self._speaking = line
                        return dict(line)
                return None
        return self.next_line(kind="reply", seq=seq,
                              message_id=message_id)

    def finish_current(self):
        with self._lock:
            if self._speaking is not None:
                self._speaking["state"] = "spoken"
                self._speaking = None

    def interrupt(self, keep_urgent=True):
        """Cut the current line; drop queued chatter.

        Urgent lines (approval/system) survive unless keep_urgent is
        False. Returns how many queued lines were dropped.
        """
        with self._lock:
            if self._speaking is not None:
                self._speaking["state"] = "interrupted"
                self._speaking = None
            kept, dropped = [], 0
            for line in self._queue:
                if keep_urgent and line["kind"] in URGENT:
                    kept.append(line)
                else:
                    line["state"] = "dropped"
                    dropped += 1
            self._queue = kept
            return dropped

    def speak_next(self, kind=None, seq=None, message_id=None,
                   notifications_only=False):
        """Synthesize the next queued line via the injected callable.

        Returns (line, audio_ref) or (None, None). Raises if no
        synthesizer is wired — voice is never faked.
        """
        if notifications_only:
            line = self.take()
        else:
            line = self.next_line(kind=kind, seq=seq,
                                  message_id=message_id)
        if line is None:
            return None, None
        if self._synthesize is None:
            self._fail_current("synthesizer not wired")
            line["state"] = "failed"
            raise RuntimeError(
                "PocketTTS synthesizer not wired on this machine yet")
        try:
            audio = self._synthesize(line["text"])
            if not audio:
                raise RuntimeError("Voice unavailable. No audio was returned.")
        except Exception as exc:
            self._fail_current(str(exc))
            line["state"] = "failed"
            raise
        self.finish_current()
        # The returned record must not keep claiming "speaking"
        # after synthesis finished (0.11.11).
        line["state"] = "spoken"
        return line, audio

    def _fail_current(self, error):
        with self._lock:
            if self._speaking is not None:
                self._speaking["state"] = "failed"
                self._speaking["error"] = str(error)[:200]
                self._speaking = None

    def status(self):
        with self._lock:
            return {
                "tts_always_on": self.always_on,
                "muted": self.muted,
                "volume": self.config["volume"],
                "voice": self.config["voice"],
                "engine": self.config["engine"],
                "speaking": bool(self._speaking),
                "queued": len(self._queue),
            }
