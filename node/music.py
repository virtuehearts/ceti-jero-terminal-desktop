"""CETI sound engine player state + commands (0.7).

Engine: CETI PlantLab detuned-synth lineage (analog synth v3,
engine v2 granular cloud), EMU8000-style sends emulated in
WebAudio (music/engine.js). 16 deep-space ambient tracks: slow
synth pads, detuned EMU8000 character, deterministic seeds.
Ambience on by default; music ducks under Mya's TTS voice.
This module is the state/command logic; synthesis lives in the
vendored engine JS. Manifest hash is signed with identity.dat
when an identity is present (sign_manifest).
"""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "music" / "tracks.json"
ENGINE = ROOT / "music" / "engine.js"

DEFAULT_CONFIG = {
    "ambience_on": True,      # ambience on by default (Jero rule)
    "volume": 0.55,
    "duck_under_voice": True,
    "announce_tracks": False,  # Mya announces track changes (config)
}


def load_manifest(path=None):
    data = json.loads(Path(path or MANIFEST).read_text("utf8"))
    tracks = data.get("tracks") or []
    if len(tracks) != 16:
        raise ValueError(f"music manifest must hold 16 tracks, "
                         f"found {len(tracks)}")
    titles = [t["title"] for t in tracks]
    if len(set(titles)) != 16:
        raise ValueError("music track titles must be unique")
    for t in tracks:
        for field in ("title", "mood", "tempo_bpm", "seed"):
            if field not in t:
                raise ValueError(f"track missing {field}: {t!r}")
    return data


def manifest_hash(data):
    body = {k: v for k, v in data.items()
            if k not in ("manifest_sha256", "signature",
                         "signature_note")}
    canon = json.dumps(body, sort_keys=True).encode()
    return hashlib.sha256(canon).hexdigest()


def verify_manifest(data=None):
    data = data or load_manifest()
    return manifest_hash(data) == data.get("manifest_sha256")


def sign_manifest(identity, data=None):
    """Sign the manifest hash with the node identity. Returns a
    copy carrying signature + signer node id. Never fabricates:
    without an identity the manifest stays unsigned."""
    data = dict(data or load_manifest())
    digest = manifest_hash(data)
    data["manifest_sha256"] = digest
    data["signature"] = identity.sign(digest.encode())
    data["signed_by"] = identity.node_id
    data.pop("signature_note", None)
    return data


class PlayerState:
    """Transport state mirrored by the in-app player."""

    def __init__(self, config=None, tracks=None):
        self.config = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        self.tracks = tracks or load_manifest()["tracks"]
        self.index = 0
        self.playing = False
        self.ducked = False

    @property
    def volume(self):
        return self.config["volume"]

    @property
    def effective_volume(self):
        return self.volume * (0.22 if self.ducked else 1.0)

    def current(self):
        return self.tracks[self.index]

    def play(self, index=None):
        if index is not None:
            self.index = index % len(self.tracks)
        self.playing = True
        return self.describe()

    def pause(self):
        self.playing = False
        return self.describe()

    def toggle(self):
        return self.pause() if self.playing else self.play()

    def next(self):
        return self.play(self.index + 1)

    def prev(self):
        return self.play(self.index - 1)

    def set_volume(self, value):
        self.config["volume"] = max(0.0, min(1.0, float(value)))
        return self.describe()

    def set_ambience(self, on):
        self.config["ambience_on"] = bool(on)
        if not on:
            self.playing = False
        return self.describe()

    def duck(self, speaking):
        """TTS voice speaking -> music ducks; silence restores."""
        self.ducked = bool(speaking) and self.config["duck_under_voice"]
        return self.effective_volume

    def describe(self):
        t = self.current()
        state = "playing" if self.playing else "paused"
        duck = " · ducked under voice" if self.ducked else ""
        return (f"{state}: {self.index + 1}/16 {t['title']} "
                f"({t['mood']}, {t['tempo_bpm']} bpm) "
                f"vol {self.volume:.2f}{duck}")

    def track_list(self):
        lines = []
        for i, t in enumerate(self.tracks):
            mark = "▶" if i == self.index and self.playing else " "
            lines.append(f"{mark} {i + 1:2d}. {t['title']} — "
                         f"{t['mood']} · {t['tempo_bpm']} bpm")
        return "\n".join(lines)


def music_command(player, text):
    """Shared NODE> / WhatsApp music commands. Returns reply text
    or None if not a music command."""
    raw = (text or "").strip().lower()
    if raw in ("music", "tracks", "track list", "music list"):
        return player.track_list()
    if raw in ("music play", "play music"):
        return player.play()
    if raw in ("music pause", "music stop", "pause music"):
        return player.pause()
    if raw in ("music next", "next track"):
        return player.next()
    if raw in ("music prev", "previous track"):
        return player.prev()
    if raw.startswith("music play "):
        arg = raw[len("music play "):].strip()
        if arg.isdigit():
            return player.play(int(arg) - 1)
        for i, t in enumerate(player.tracks):
            if arg in t["title"].lower():
                return player.play(i)
        return f"No track matching {arg!r}. Try: tracks"
    if raw.startswith("music volume "):
        try:
            return player.set_volume(float(raw.split()[-1]))
        except ValueError:
            return "music volume <0.0-1.0>"
    if raw in ("ambience on", "music ambience on"):
        return player.set_ambience(True)
    if raw in ("ambience off", "music ambience off"):
        return player.set_ambience(False)
    return None
