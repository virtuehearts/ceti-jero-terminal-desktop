"""Optional local HUD artwork. Only fixed filenames reach the desktop page."""
import base64
import hashlib
import json
import logging
import re

LOG = logging.getLogger(__name__)
BASES = {"heads": {"neutral", "listening", "speaking", "curious", "worried", "pleased"},
         "portrait": {"standing", "explaining", "listening", "technician",
                      "terminal-avatar", "portrait-concerned", "checking",
                      "parked", "error", "alert", "empty", "offline"}}
REQUIRED = {"eyes-open", "eyes-half", "eyes-closed", "mouth-closed",
            "mouth-small", "mouth-open", "mouth-wide"}


def validate(item):
    if set(item) != {"target", "expression", "anchors", "layers"}:
        raise ValueError("unexpected sprite set fields")
    target, name = item["target"], item["expression"]
    if name not in BASES[target]:
        raise ValueError("unknown artwork")
    if set(item["anchors"]) != {"eyes", "mouth"}:
        raise ValueError("missing anchors")
    for point in item["anchors"].values():
        if not isinstance(point, list) or len(point) != 2 or any(
                type(v) not in (float, int) or not 0 <= v <= 1 for v in point):
            raise ValueError("invalid anchor")
    layers = item["layers"]
    if not REQUIRED <= set(layers) <= REQUIRED | {"hair", "brow"}:
        raise ValueError("incomplete or unknown layers")
    for key, spec in layers.items():
        if set(spec) - {"path", "sha256", "size"} or spec["path"] not in (
                f"{target}-{name}-{key}.{ext}" for ext in ("webp", "png")):
            raise ValueError("invalid path")
        if "size" in spec and (type(spec["size"]) is not int or not 1 <= spec["size"] <= 65536):
            raise ValueError("invalid size")
        if "sha256" in spec and not re.fullmatch("[0-9a-f]{64}", spec["sha256"]):
            raise ValueError("invalid digest")
    return target + "/" + name


def load(root):
    folder = root / "assets" / "sprites"
    data = {}
    try:
        if not folder.exists():
            return data
        if folder.resolve() != root.resolve() / "assets" / "sprites":
            raise ValueError("redirected sprite directory")

        def read(name):
            path = folder / name
            if path.resolve().parent != folder.resolve() or path.is_symlink():
                raise ValueError("redirected sprite")
            with path.open("rb") as stream:
                raw = stream.read(65537)
            if not 0 < len(raw) <= 65536:
                raise ValueError("sprite file outside size budget")
            return raw

        doc = json.loads(read("manifest.json"))
        if (set(doc) != {"version", "sets"} or type(doc["version"]) is not int
                or doc["version"] != 1 or not isinstance(doc["sets"], list)
                or not 1 <= len(doc["sets"]) <= 12):
            raise ValueError("invalid sprite manifest")
        for item in doc["sets"]:
            key = validate(item)
            if key in data:
                raise ValueError("duplicate artwork")
            images = {}
            for layer, spec in item["layers"].items():
                raw = read(spec["path"])
                if "size" in spec and len(raw) != spec["size"]:
                    raise ValueError("sprite length mismatch")
                if "sha256" in spec and hashlib.sha256(raw).hexdigest() != spec["sha256"]:
                    raise ValueError("sprite digest mismatch")
                mime = spec["path"].split(".")[-1]
                images[layer] = f"data:image/{mime};base64," + base64.b64encode(raw).decode("ascii")
            data[key] = dict(anchors=item["anchors"], images=images)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError) as exc:
        LOG.warning("HUD sprite pack rejected (%s). Using base artwork.", type(exc).__name__)
        return {}
    return data
