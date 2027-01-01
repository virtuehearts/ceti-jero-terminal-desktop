"""Optional local emotion-video pack for the living HUD.

Only fixed filenames under assets/video/ reach the desktop page.  The
static portrait is always the fallback: a missing, invalid, oversized,
or undecodable pack leaves the original HUD untouched.
"""
import base64
import hashlib
import json
import logging
import re

from node.hud_sprites import BASES

LOG = logging.getLogger(__name__)
CLIPS = {"enter", "loop", "exit"}
LIMITS = {"enter": 2 * 1024 * 1024, "loop": 4 * 1024 * 1024,
          "exit": 2 * 1024 * 1024}
TOTAL_LIMIT = 24 * 1024 * 1024
SET_LIMIT = sum(map(len, BASES.values()))
MANIFEST_LIMIT = 65536
MIME = {"webm": "video/webm", "mp4": "video/mp4"}


def validate(item):
    if not isinstance(item, dict) or set(item) != {"target", "expression", "clips"}:
        raise ValueError("unexpected video set fields")
    target, name = item["target"], item["expression"]
    if target not in BASES or name not in BASES[target]:
        raise ValueError("unknown artwork")
    clips = item["clips"]
    if not isinstance(clips, dict) or "loop" not in clips or not set(clips) <= CLIPS:
        raise ValueError("loop clip required; enter/exit optional")
    for kind, spec in clips.items():
        if not isinstance(spec, dict) or set(spec) - {"path", "sha256", "size"}:
            raise ValueError("invalid clip fields")
        if spec.get("path") not in (
                f"{target}-{name}-{kind}.{ext}" for ext in MIME):
            raise ValueError("invalid clip path")
        if "size" in spec and (type(spec["size"]) is not int
                               or not 1 <= spec["size"] <= LIMITS[kind]):
            raise ValueError("invalid clip size")
        if "sha256" in spec and not re.fullmatch("[0-9a-f]{64}", spec["sha256"]):
            raise ValueError("invalid clip digest")
    return target + "/" + name


def _magic_ok(ext, raw):
    if ext == "webm":
        return raw[:4] == b"\x1a\x45\xdf\xa3"  # EBML header
    # ISO-BMFF: box size + ftyp + a known MP4-family major brand.
    return (len(raw) >= 12 and raw[4:8] == b"ftyp"
            and raw[8:12] in {b"isom", b"iso2", b"mp41", b"mp42",
                              b"avc1", b"M4V ", b"dash"})


def embed(pack):
    """One URI per distinct encoded clip, even across poses and phases."""
    indices = {}
    sets = {}
    for key, item in pack.items():
        slots = {phase: indices.setdefault(uri, len(indices))
                 for phase, uri in item["clips"].items()}
        sets[key] = {"clips": slots}
    return json.dumps([list(indices), sets], separators=(",", ":"))


def load(root):
    folder = root / "assets" / "video"
    data = {}
    try:
        if not folder.exists():
            return data
        if folder.resolve() != root.resolve() / "assets" / "video":
            raise ValueError("redirected video directory")
        folder = folder.resolve()

        def read(name, limit):
            path = folder / name
            if path.resolve().parent != folder or path.is_symlink():
                raise ValueError("redirected video file")
            with path.open("rb") as stream:
                raw = stream.read(limit + 1)
            if not 0 < len(raw) <= limit:
                raise ValueError("video file outside size budget")
            return raw

        doc = json.loads(read("manifest.json", MANIFEST_LIMIT))
        if (not isinstance(doc, dict) or set(doc) != {"version", "sets"}
                or type(doc["version"]) is not int or doc["version"] != 1
                or not isinstance(doc["sets"], list)
                or not 1 <= len(doc["sets"]) <= SET_LIMIT):
            raise ValueError("invalid video manifest")
        total = 0
        for item in doc["sets"]:
            try:
                used = 0
                key = validate(item)
                if key in data:
                    raise ValueError("duplicate artwork")
                clips = {}
                for kind, spec in item["clips"].items():
                    raw = read(spec["path"], LIMITS[kind])
                    used += len(raw)
                    if total + used > TOTAL_LIMIT:
                        raise ValueError("video pack outside total size budget")
                    if "size" in spec and len(raw) != spec["size"]:
                        raise ValueError("video length mismatch")
                    if "sha256" in spec and hashlib.sha256(raw).hexdigest() != spec["sha256"]:
                        raise ValueError("video digest mismatch")
                    ext = spec["path"].rsplit(".", 1)[-1]
                    if not _magic_ok(ext, raw):
                        raise ValueError("video container mismatch")
                    clips[kind] = (f"data:{MIME[ext]};base64,"
                                   + base64.b64encode(raw).decode("ascii"))
                data[key] = {"clips": clips}
                total += used
            except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
                LOG.warning("HUD video set rejected (%s). Using static artwork for this set.",
                            type(exc).__name__)
    except (OSError, ValueError, TypeError, KeyError, AttributeError,
            RecursionError) as exc:
        LOG.warning("HUD video pack rejected (%s). Using static artwork.",
                    type(exc).__name__)
        return {}
    return data
