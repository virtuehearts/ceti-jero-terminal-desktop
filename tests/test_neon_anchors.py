"""Neon measured anchors (2026-12-28) + sprite_pack validator/crop/pin."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from node import hud_sprites  # noqa: E402
import sprite_pack  # noqa: E402

ANCHORS = json.loads((ROOT / "docs/living-hud-anchors.json").read_text("utf8"))
TEMPLATE = json.loads((ROOT / "docs/living-hud-manifest-template.json").read_text("utf8"))


class NeonAnchors(unittest.TestCase):
    def test_eight_sets_template_passes_loader_validate(self):
        self.assertEqual(len(TEMPLATE["sets"]), 8)
        keys = {hud_sprites.validate(item) for item in TEMPLATE["sets"]}
        self.assertEqual(len(keys), 8)
        self.assertEqual(sum(len(s["layers"]) for s in TEMPLATE["sets"]), 56)

    def test_anchors_match_neon_measurements(self):
        by_key = {(s["target"], s["expression"]): s for s in ANCHORS["sets"]}
        self.assertEqual(by_key[("heads", "neutral")]["anchors"],
                         {"eyes": [0.6914, 0.4219], "mouth": [0.7109, 0.5273]})
        self.assertEqual(by_key[("heads", "speaking")]["anchors"]["eyes"], [0.7422, 0.4648])
        self.assertEqual(by_key[("portrait", "standing")]["anchors"],
                         {"eyes": [0.5578, 0.2], "mouth": [0.5689, 0.2306]})
        self.assertEqual(by_key[("portrait", "portrait-concerned")]["anchors"]["mouth"],
                         [0.6226, 0.5962])
        self.assertEqual(by_key[("portrait", "explaining")]["anchors"]["eyes"], [0.5, 0.1986])
        # Template anchors are the measured ones, never [0.5, 0.5] placeholders
        # (explaining eyes x is genuinely 0.5; its y is not).
        for item in TEMPLATE["sets"]:
            measured = by_key[(item["target"], item["expression"])]["anchors"]
            self.assertEqual(item["anchors"], measured)

    def test_crop_boxes_square_inside_canvas_centered_on_anchor(self):
        for item in ANCHORS["sets"]:
            width, height = item["canvas"]
            for feature in ("eyes", "mouth"):
                x0, y0, x1, y1 = item["crops"][feature]
                self.assertEqual(x1 - x0, y1 - y0, item)
                self.assertTrue(0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height, item)
                ax, ay = item["anchors"][feature]
                self.assertAlmostEqual((x0 + x1) / 2, ax * width, delta=1.0)
                self.assertAlmostEqual((y0 + y1) / 2, ay * height, delta=1.0)

    def test_no_fake_hashes_in_template(self):
        for item in TEMPLATE["sets"]:
            for spec in item["layers"].values():
                self.assertEqual(set(spec), {"path"})


class SpritePackTool(unittest.TestCase):
    def _pack(self, folder):
        doc = {"version": 1, "sets": [dict(TEMPLATE["sets"][0])]}
        for spec in doc["sets"][0]["layers"].values():
            (folder / spec["path"]).write_bytes(b"\x89PNG-fixture-" + spec["path"].encode())
        manifest = folder / "manifest.json"
        manifest.write_text(json.dumps(doc), "utf8")
        return manifest

    def test_validate_pin_roundtrip_and_tamper_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            manifest = self._pack(folder)
            self.assertEqual(sprite_pack.main(["validate", str(manifest)]), 0)
            self.assertEqual(sprite_pack.main(["pin", str(manifest)]), 0)
            doc = json.loads(manifest.read_text("utf8"))
            for spec in doc["sets"][0]["layers"].values():
                raw = (folder / spec["path"]).read_bytes()
                self.assertEqual(spec["size"], len(raw))
                self.assertEqual(spec["sha256"], hashlib.sha256(raw).hexdigest())
            self.assertEqual(sprite_pack.main(["validate", str(manifest)]), 0)
            victim = folder / doc["sets"][0]["layers"]["eyes-open"]["path"]
            victim.write_bytes(b"tampered")
            self.assertEqual(sprite_pack.main(["validate", str(manifest)]), 1)

    def test_validate_missing_layer_and_bad_anchor_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            manifest = self._pack(folder)
            (folder / "heads-neutral-eyes-half.png").unlink()
            self.assertEqual(sprite_pack.main(["validate", str(manifest)]), 1)
            doc = json.loads(manifest.read_text("utf8"))
            doc["sets"][0]["anchors"]["eyes"] = {"x": 0.5, "y": 0.5}  # Neon scaffold form
            manifest.write_text(json.dumps(doc), "utf8")
            self.assertEqual(sprite_pack.main(["validate", str(manifest)]), 1)

    def test_crop_sixteen_reference_boxes_from_masters(self):
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("Pillow not installed")
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(sprite_pack.main(["crop", "--out", tmp]), 0)
            names = sorted(p.name for p in Path(tmp).glob("*.png"))
            self.assertEqual(len(names), 16)
            self.assertIn("heads-neutral-eyes-ref.png", names)
            self.assertIn("portrait-portrait-concerned-mouth-ref.png", names)


if __name__ == "__main__":
    unittest.main()
