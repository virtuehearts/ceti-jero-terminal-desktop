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


# --- 0.8 full synthesis system: parameter specs mirror
# music/engine.js PARAM_SPECS; knobs map 1:1 to engine params. ---
PARAM_SPECS = {
    "detune": (0, 25, 7.5), "brightness": (200, 2400, 800),
    "driftRate": (0, .3, .06), "driftDepth": (0, 40, 14),
    "wow": (0, 1, .45), "grainDensity": (0, 1, .55),
    "density": (0, 1, .34), "tension": (0, 1, .3),
    "pianoDecay": (.5, 9, 4.6), "pianoHarmonics": (0, 1, .5),
    "bellRatio2": (1.5, 4, 2.76), "bellRatio3": (3, 8, 5.4),
    "bellDecay": (1, 12, 6), "ghostLevel": (0, 1, .32),
    "arpLevel": (0, 1, .3), "reverbMix": (0, 1, .38),
    "reverbDecay": (.5, 9, 4.5), "echoTime": (.05, 1.2, .42),
    "echoFeedback": (0, .85, .42), "echoMix": (0, 1, .3),
    "chorusRate": (0, 1, .17), "chorusDepth": (0, 12, 4),
    "chorusMix": (0, 1, .28), "shimmerMix": (0, 1, .26),
    "shimmerFeedback": (0, .85, .48), "sidechain": (0, 1, .3),
    "pulseLevel": (0, 1, .3), "tempoScale": (.5, 1.6, 1),
    "master": (0, 1, .55),
}
LAYERS = ("pads", "drone", "motif", "arp", "pulse", "texture",
          "grains", "ghosts")


def clamp_param(name, value):
    if name not in PARAM_SPECS:
        return None
    lo, hi, _ = PARAM_SPECS[name]
    return max(lo, min(hi, float(value)))


def default_params():
    return {k: spec[2] for k, spec in PARAM_SPECS.items()}


def validate_preset(preset):
    """Clamp/validate a preset dict; unknown params dropped,
    never trusted blindly. Returns clean preset."""
    if not isinstance(preset, dict):
        raise ValueError("preset must be an object")
    params = {}
    for k, v in (preset.get("params") or {}).items():
        c = clamp_param(k, v)
        if c is not None:
            params[k] = c
    layers = {k: bool(v) for k, v in
              (preset.get("layers") or {}).items() if k in LAYERS}
    return {"name": str(preset.get("name") or "user preset")[:80],
            "track": int(preset.get("track") or 0) % 16,
            "params": params, "layers": layers}


def preset_hash(preset):
    body = {k: v for k, v in validate_preset(preset).items()}
    return hashlib.sha256(
        json.dumps(body, sort_keys=True).encode()).hexdigest()


def sign_preset(identity, preset):
    clean = validate_preset(preset)
    digest = preset_hash(clean)
    clean["preset_sha256"] = digest
    clean["signature"] = identity.sign(digest.encode())
    clean["signed_by"] = identity.node_id
    return clean


def save_preset(path, preset, identity=None):
    """Append/replace by name in a JSON preset file (runtime,
    local). Signed when an identity is present; unsigned is
    stated, never fabricated."""
    path = Path(path)
    data = {"presets": []}
    if path.exists():
        data = json.loads(path.read_text("utf8"))
    clean = (sign_preset(identity, preset) if identity
             else validate_preset(preset))
    data["presets"] = [p for p in data["presets"]
                       if p.get("name") != clean["name"]]
    data["presets"].append(clean)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1), "utf8")
    return clean


def load_presets(path):
    path = Path(path)
    if not path.exists():
        return []
    return json.loads(path.read_text("utf8")).get("presets", [])


def mutate_params(params, amount=0.18, seed=12345):
    """Deterministic mutation within musical bounds (clamped)."""
    state = seed & 0xFFFFFFFF
    out = dict(params)
    for k, (lo, hi, _d) in PARAM_SPECS.items():
        if k == "master":
            continue
        state = (state * 1664525 + 1013904223) & 0xFFFFFFFF
        r = state / 4294967296
        out[k] = clamp_param(
            k, out.get(k, _d) + (r * 2 - 1) * (hi - lo) * amount)
    return out


class VoiceWaveform:
    """Mya04-style voice waveform state. Levels come only from a
    real analyser feed (set_level from playback); silent state
    is an honest idle/breathing pattern, labelled as such."""

    def __init__(self):
        self.speaking = False
        self.level = 0.0
        self.source = "idle"  # idle | analyser

    def set_speaking(self, on):
        self.speaking = bool(on)
        if not on:
            self.level = 0.0
            self.source = "idle"
        return self.describe()

    def feed_level(self, level):
        """Real analyser level from TTS playback (0..1)."""
        self.level = max(0.0, min(1.0, float(level)))
        self.source = "analyser"
        self.speaking = self.level > 0.01
        return self.level

    def describe(self):
        if self.source == "analyser" and self.speaking:
            return f"voice waveform: speaking (level {self.level:.2f})"
        return "voice waveform: idle (silent, breathing pattern)"
