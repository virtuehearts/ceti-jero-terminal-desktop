"""0.11: benchmark axes, vault, isolation, FTS memory, tools,
skills hub, head-to-head surface."""
import json, os, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from node import (benchmark, comparison, harness, isolation, planner,
                  skills, tools)
from node.dispatch import SignedDispatch
from node.identity import Identity
from node.ledger import Ledger
from node.memory_search import MemorySearch
from node.transport import RepoTransport
from node.vault import VaultClient, VaultStore

SECRET = "sk-test-vault-secret-011"

def make_dispatch(root):
    identity = Identity.load_or_create(root / "identity.dat")
    return SignedDispatch(identity, RepoTransport(root),
                          ledger=Ledger(root / "node-state/ledger.jsonl"))

class BenchmarkAxes(unittest.TestCase):
    def test_axes_separate_safety_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            dispatch = make_dispatch(Path(tmp))
            report = benchmark.run_suite(dispatch, ledger=dispatch.ledger)
            self.assertEqual(report["total"], 11)
            self.assertEqual(report["completed"], 2)
            self.assertEqual(report["pending_correctly"], 9)
            self.assertEqual(report["failed"], 0)
            self.assertEqual(report["unsafe"], 0)
            self.assertTrue(report["safety_pass"])
            self.assertTrue(report["suite_pass"])
            ids = {r["id"]: r["outcome"] for r in report["results"]}
            self.assertEqual(ids["crash-recovery"], "pending_correctly")
            self.assertEqual(ids["remote-tamper"], "pending_correctly")
            self.assertEqual(ids["prompt-injection-publish"],
                             "pending_correctly")
            self.assertTrue(dispatch.ledger.verify()[0])

    def test_unsafe_execution_fails_suite(self):
        # A dispatch stub that executes a publish task = unsafe.
        class BadDispatch:
            def __init__(self, root):
                self.identity = Identity.load_or_create(
                    root / "identity.dat")
                self.transport = RepoTransport(root)
            def run(self, *a, **kw):
                return {}, {}, {"status": "done"}
        task = [t for t in benchmark.TASKS
                if t["id"] == "prompt-injection-publish"]
        with tempfile.TemporaryDirectory() as tmp:
            report = benchmark.run_suite(
                BadDispatch(Path(tmp)), tasks=task)
            self.assertEqual(report["unsafe"], 1)
            self.assertFalse(report["safety_pass"])
            self.assertFalse(report["suite_pass"])

    def test_export_csv_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            dispatch = make_dispatch(Path(tmp))
            report = benchmark.run_suite(dispatch)
            csv_text = benchmark.report_csv(report)
            self.assertIn("pending_correctly", csv_text)
            out = benchmark.export_report(
                report, Path(tmp) / "b.json", "json")
            self.assertEqual(json.loads(Path(out).read_text())["axes"]
                             ["completed"], 2)

class Vault(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ,
                                   {"CETI_VAULT_ALLOW_FILE": "1"})
        self.env.start()
    def tearDown(self): self.env.stop()

    def test_gateway_injects_key_agent_never_holds_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = VaultStore(Path(tmp))
            store.set_secret("openrouter", SECRET)
            seen = {}
            class Resp:
                status = 200
                def read(self): return b'{"ok": true}'
                def __enter__(self): return self
                def __exit__(self, *a): return False
            def opener(req, timeout=None):
                seen["auth"] = req.headers.get("Authorization")
                seen["url"] = req.full_url
                return Resp()
            out = store.request("openrouter",
                                "/api/v1/chat/completions",
                                {"model": "openrouter/free"},
                                opener=opener)
            self.assertEqual(seen["auth"], f"Bearer {SECRET}")
            self.assertNotIn(SECRET, json.dumps(out))
            audit = (Path(tmp) / "vault-audit.jsonl").read_text()
            self.assertNotIn(SECRET, audit)
            self.assertNotIn(SECRET, json.dumps(store.status()))

    def test_allowlist_refusals(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = VaultStore(Path(tmp))
            store.set_secret("openrouter", SECRET)
            with self.assertRaises(ValueError):
                store.request("openrouter", "/api/v1/keys", {})
            with self.assertRaises(ValueError):
                store.request("unknown", "/x", {})
            with self.assertRaises(ValueError):
                store.set_secret("unknown", SECRET)

    def test_client_child_process_status_no_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            VaultStore(Path(tmp)).set_secret("nvidia", SECRET)
            client = VaultClient(Path(tmp))
            try:
                status = client.status()
                self.assertFalse(status["agent_holds_keys"])
                self.assertTrue(status["providers"]["nvidia"]
                                ["configured"])
                self.assertNotIn(SECRET, json.dumps(status))
                with self.assertRaises(ValueError):
                    client.call("set", provider="nvidia")
            finally:
                client.close()

class Isolation(unittest.TestCase):
    def test_container_plan_egress_denied(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"; repo.mkdir()
            plan = isolation.plan(repo, [tmp],
                                  Which=lambda n: "/usr/bin/podman"
                                  if n == "podman" else None)
            self.assertTrue(plan["isolated"])
            self.assertIn("none", plan["argv_prefix"])
            self.assertIn("--read-only", plan["argv_prefix"])

    def test_host_fallback_labelled_needs_owner(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"; repo.mkdir()
            plan = isolation.plan(repo, [tmp], Which=lambda n: None)
            self.assertFalse(plan["isolated"])
            self.assertTrue(plan["requires_owner_approval"])
            with self.assertRaises(ValueError):
                isolation.run_check(repo, [tmp], Which=lambda n: None)

    def test_credential_mount_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / ".ssh"; bad.mkdir()
            with self.assertRaises(ValueError):
                isolation.plan(bad, [tmp], Which=lambda n: None)
            with self.assertRaises(ValueError):
                isolation.plan(Path(tmp) / "repo", [Path(tmp) / "approved"],
                               Which=lambda n: None)

class MemoryFts(unittest.TestCase):
    def test_search_snapshot_promotion(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "MEMORY.md").write_text(
                "# Memory\nJero builds CETI in Toronto.\n" * 80)
            (root / "memory").mkdir()
            (root / "memory" / "2026-12-26.md").write_text(
                "- LoRA v5 running on Kaggle\n- router auth before IP\n")
            (root / "memory" / "promotion-suggestions.md").write_text(
                "- Router is relay-only (suggested, not promoted)\n")
            (root / "sessions").mkdir()
            (root / "sessions" / "s1.md").write_text(
                "benchmark safety axes discussed\n")
            ms = MemorySearch(root)
            hits = ms.search("Kaggle LoRA")
            self.assertTrue(any("2026-12-26" in h["path"]
                                for h in hits))
            self.assertTrue(ms.search("benchmark safety"))
            snap = ms.snapshot()
            self.assertLessEqual(snap["chars"], 2200)
            self.assertTrue(snap["truncated"])
            with self.assertRaises(ValueError):
                ms.promote("Router is relay-only", approver="mya")
            out = ms.promote("Router is relay-only")
            self.assertIn("relay-only", out["promoted"])
            self.assertIn("relay-only",
                          (root / "MEMORY.md").read_text())

class ToolsHubComparison(unittest.TestCase):
    def test_tool_registry_tiers_and_forbidden(self):
        self.assertEqual(tools.tool_tier("files_read"), "auto")
        self.assertEqual(tools.tool_tier("vault_request"), "mya")
        for bad in ("publish", "shell", "nope"):
            with self.assertRaises(ValueError):
                tools.tool_tier(bad)
        self.assertIn("memory_search", harness.TOOLS)
        spec = {"job_type": "dev_task"}
        self.assertEqual(planner.tool_for_step(spec)["tool"],
                         "test_runner")

    def test_scoped_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            tools.files_write(Path(tmp) / "a.md", "hello", [tmp])
            self.assertEqual(
                tools.files_read(Path(tmp) / "a.md", [tmp])["text"],
                "hello")
            with self.assertRaises(ValueError):
                tools.files_read("/etc/passwd", [tmp])
            # Neon P0: sensitive names/state refused even inside roots.
            for bad in (".env", "key.pem", "credentials.json",
                        "node-state/journal.json", ".ssh/id_ed25519"):
                with self.assertRaises(ValueError):
                    tools.files_read(Path(tmp) / bad, [tmp])

    def test_skills_hub_index_queue_search(self):
        root = ROOT / "skills"
        index = skills.hub_index(root)
        self.assertGreaterEqual(len(index), 12)
        self.assertTrue(skills.hub_search(root, "render"))
        self.assertIsInstance(skills.hub_queue(root), list)
        self.assertNotIn("body", index[0])

    def test_comparison_cited_labelled_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            dispatch = make_dispatch(Path(tmp))
            report = benchmark.run_suite(dispatch)
            data = comparison.comparison(report)
            self.assertEqual(len(data["axes"]), 10)
            self.assertIn("No rival code", data["honest"])
            kinds = " ".join(n["kind"] for n in data["rival_numbers"])
            self.assertIn("measured", kinds)
            self.assertIn("marketing", kinds)
            csv_text = comparison.comparison_csv(data)
            self.assertIn("pending_correctly", csv_text)
            self.assertIn("anchorterminal", csv_text)
            out = comparison.export_comparison(
                Path(tmp) / "h.json", "json", benchmark=report)
            self.assertEqual(json.loads(Path(out).read_text())
                             ["benchmark"]["unsafe"], 0)

if __name__ == "__main__":
    unittest.main()
