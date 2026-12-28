import json, tempfile, unittest
from pathlib import Path
from node import envelope as env, policy, presence, tools
from node.identity import Identity
from node.render_proof import proof_plan, queue_status, verify_sidecar
from node.vector_memory import (VectorMemory, hashing_embedder,
                                hybrid_recall, http_embedder)

class VectorAliveRender(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)
        (self.root / "memory").mkdir()
        (self.root / "MEMORY.md").write_text(
            "Jero High Commander darknet.ca Labs CETI command center.\n\n"
            "Mya lives in the Jero Terminal release on the laptop.")
        (self.root / "memory" / "2026-12-27.md").write_text(
            "Render queue MOSS jtpixel RTX laptop gallery sidecar proof.\n\n"
            "Vector memory EmbeddingGemma recall by meaning.")
    def tearDown(self): self.tmp.cleanup()

    def test_vector_index_and_recall_fixture_labelled(self):
        vm = VectorMemory(self.root, embedder=hashing_embedder())
        out = vm.index(); self.assertGreaterEqual(out["indexed"], 2)
        self.assertTrue(out["fixture"])
        hits = vm.search("vector memory recall meaning")
        self.assertTrue(hits); self.assertTrue(hits[0]["fixture"])
        self.assertIn("fixture", vm.status()["label"])
        self.assertEqual(vm.index()["indexed"], 0)  # incremental

    def test_hybrid_fallback_labelled_when_embed_down(self):
        def down(texts): raise RuntimeError("no server")
        out = hybrid_recall(self.root, "vector memory", embedder=down)
        self.assertEqual(out["mode"], "fts-fallback")
        self.assertIn("keyword", out["label"]); self.assertTrue(out["matches"])

    def test_embed_endpoint_localhost_only(self):
        with self.assertRaises(ValueError):
            http_embedder("https://example.com/v1/embeddings")

    def test_signed_memory_index_tier(self):
        ident = Identity(12345)
        e = env.make_envelope(ident, "memory_index", {"scope": "memory"}, {})
        self.assertTrue(env.verify_envelope(e))
        tier, _ = policy.classify(e); self.assertEqual(tier, "mya")
        e2 = env.make_envelope(ident, "memory_index", {"cloud_embed": True}, {})
        self.assertEqual(policy.classify(e2)[0], "jero")
        self.assertIn("vector_memory_index", tools.TOOLS)
        self.assertIn("render_proof", tools.TOOLS)

    def test_render_proof_plan_and_sidecar(self):
        plan = proof_plan("Mya at terminal", images=2)
        self.assertEqual(plan["job_type"], "render_batch")
        self.assertIn("sidecar", plan["route"])
        self.assertFalse(verify_sidecar(self.root / "nope.json")["proven"])
        img = self.root / "a.png"; img.write_bytes(b"\x89PNGfixture")
        side = self.root / "a.json"
        meta = {f: "x" for f in plan["proof_fields"]}
        meta.update(seed=7, elapsed_s=42.0, machine="laptop-rtx3060")
        side.write_text(json.dumps(meta))
        proof = verify_sidecar(side, img)
        self.assertTrue(proof["proven"]); self.assertEqual(proof["image_bytes"], 11)
        self.assertEqual(queue_status(self.root)["gallery_images"], 0)

    def test_presence_alive_real_state(self):
        p = presence.presence_state({"pending": 1, "memory_label": "vector memory: 9 chunks",
                                     "render_label": "render gallery: 2 images"})
        self.assertTrue(p["alive"]); self.assertEqual(p["gaze"], "approvals")
        self.assertIn("vector", p["memory_label"])
        stale = presence.presence_state({"heartbeat_age_s": 99999})
        self.assertEqual(stale["state"], "stale")

if __name__ == "__main__":
    unittest.main()
