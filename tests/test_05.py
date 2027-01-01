"""0.5 command center: briefing/panels from real state only."""

import unittest
from pathlib import Path

from node import command_center as cc

ROOT = Path(__file__).resolve().parent.parent

FIXTURE = {
    "pending": 2, "queued": 3, "running": 1,
    "heartbeat_label": "4m ago", "heartbeat_stale": False,
    "next_schedule": "nightly renders at 2026-12-27 02:00",
    "ledger_height": 42, "ledger_ok": True,
    "identity_status": "present", "node_id": "hubabc123def456",
    "fingerprint": "ab12:cd34",
    "voice_on": True, "voice_muted": False, "voice_speaking": False,
    "machines": [{"display_name": "Laptop", "node_id": "hubabc123def456",
                  "status": "online"}],
    "models_loaded": {"heretic": True, "moss": False},
    "quota": None,
    "gallery_images": 7, "gallery_sidecars": 5,
    "workers": [],
    "links": {"whatsapp": "not paired", "drive": "not paired"},
    "last_decision": "approve by mya",
}


class BriefingTests(unittest.TestCase):
    def test_greeting_by_hour(self):
        self.assertIn("Morning", cc.greeting(hour=9))
        self.assertIn("Afternoon", cc.greeting(hour=14))
        self.assertIn("Evening", cc.greeting(hour=20))
        self.assertIn("Still up", cc.greeting(hour=3))

    def test_briefing_uses_fixture_state(self):
        text = "\n".join(cc.briefing_lines(FIXTURE))
        self.assertIn("2 jobs waiting on a decision", text)
        self.assertIn("1 job running", text)
        self.assertIn("3 jobs queued", text)
        self.assertIn("Heartbeat 4m ago", text)
        self.assertIn("hubabc123def456", text)
        self.assertIn("regula_core: OK", text)
        self.assertIn("block ledger: OK", text)
        self.assertIn("Voice output enabled", text)

    def test_ledger_ok_only_when_verified(self):
        for ok, forbidden in ((None, "block ledger: OK"),
                              (False, "block ledger: OK")):
            state = dict(FIXTURE, ledger_ok=ok)
            text = "\n".join(cc.briefing_lines(state))
            self.assertNotIn(forbidden, text)
            panel = [p for p in cc.panels(state)
                     if p["id"] == "ledger"][0]
            self.assertNotIn("block ledger: OK", panel["lines"])
        failed = "\n".join(cc.briefing_lines(
            dict(FIXTURE, ledger_ok=False)))
        self.assertIn("FAILED", failed)

    def test_unknown_state_never_fabricated(self):
        text = "\n".join(cc.briefing_lines({}))
        self.assertIn("not loaded yet", text)
        self.assertIn("not verified", text)
        self.assertNotIn("hub", text.split("Node")[-1][:20])

    def test_missing_identity_stated_plainly(self):
        text = "\n".join(cc.briefing_lines(
            dict(FIXTURE, identity_status="missing", node_id="")))
        self.assertIn("No node identity yet", text)


class PanelTests(unittest.TestCase):
    def test_all_panels_present_with_targets(self):
        panels = cc.panels(FIXTURE)
        self.assertEqual(
            [p["id"] for p in panels],
            ["mya-home", "jobs", "models", "renders", "marketplace",
             "machines",
             "cloud", "scheduler", "workers", "projects", "ledger",
             "hardware", "dev", "skills", "edit",
             "github", "music", "links"])
        for panel in panels:
            self.assertIn(panel["target"],
                          {"settings", "tasks", "lab", "canvas",
                           "sandbox", "world", "reference", "home"})
            self.assertTrue(panel["lines"])

    def test_unknown_quota_stays_unknown(self):
        cloud = [p for p in cc.panels(FIXTURE)
                 if p["id"] == "cloud"][0]
        self.assertIn("quota: unknown until checked", cloud["lines"])
        known = [p for p in cc.panels(dict(FIXTURE, quota="29.9h GPU"))
                 if p["id"] == "cloud"][0]
        self.assertIn("quota: 29.9h GPU", known["lines"])

    def test_models_loaded_state_honest(self):
        models = [p for p in cc.panels(FIXTURE)
                  if p["id"] == "models"][0]
        text = "\n".join(models["lines"])
        self.assertIn("Heretic", text)
        self.assertIn("loaded", text)
        self.assertIn("Gemma 3", text)
        self.assertIn("state unknown", text)  # gemma not in fixture map
        self.assertIn("MOSS", text)
        self.assertIn("EmbeddingGemma", text)

    def test_links_not_paired(self):
        links = [p for p in cc.panels(FIXTURE) if p["id"] == "links"][0]
        self.assertIn("WhatsApp: not paired", links["lines"])
        self.assertIn("Drive sync: not paired", links["lines"])


class SuggestionTests(unittest.TestCase):
    def test_pending_approval_first(self):
        self.assertEqual(cc.suggestions(FIXTURE)[0]["command"],
                         "approvals")

    def test_clear_queue_suggests_work(self):
        state = dict(FIXTURE, pending=0, queued=0, running=0)
        labels = [s["label"] for s in cc.suggestions(state)]
        self.assertTrue(any("render batch" in x for x in labels))

    def test_stale_heartbeat_surfaces(self):
        state = dict(FIXTURE, pending=0, heartbeat_stale=True)
        self.assertTrue(any("stale" in s["label"]
                            for s in cc.suggestions(state)))


class RenderTests(unittest.TestCase):
    def test_page_has_mya_panels_prompt_no_simulated(self):
        page = cc.render_page(FIXTURE)
        self.assertIn("MYA // COMMAND CENTER", page)
        self.assertIn("mya-mirror.webp", page)
        self.assertIn("NODE&gt;", page)
        self.assertIn("VOX", page)
        self.assertIn("MACHINES // NODES", page)
        self.assertIn("unknown until checked", page)
        lowered = page.lower()
        self.assertNotIn("mock hardware", lowered)
        self.assertNotIn("local fiction", lowered)
        self.assertNotIn("simulated", lowered)

    def test_app_home_is_default_landing(self):
        index = (ROOT / "index.html").read_text("utf8")
        self.assertIn('id="home"', index)
        self.assertIn('home: ["00", "Command center"]', index)
        self.assertIn('go("home")', index)
        self.assertIn("MYA // WORKBENCH — DESKTOP FULL BRANCH", index)
        self.assertIn("renderHome", index)
        self.assertIn("api.briefing()", index)

    def test_terminal_generate_writes_command_center(self):
        import tempfile
        from node import registry as registry_mod
        from node import terminal
        from node.transport import RepoTransport
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            written = terminal.generate(
                root, registry_mod.Registry(root / "machines.json"),
                RepoTransport(root), ledger_ok=True, ledger_height=3)
            names = [p.name for p in written]
            self.assertIn("command-center.html", names)
            page = (root / "terminal" / "command-center.html").read_text(
                "utf8")
            self.assertIn("COMMAND CENTER", page)
            self.assertIn("No node identity yet", page)


if __name__ == "__main__":
    unittest.main()


class LoraShippingTests(unittest.TestCase):
    def test_manifest_ready_pinned_download(self):
        from node import loras
        manifest = loras.load_manifest(ROOT)
        lora = next(x for x in manifest["loras"]
                    if x["name"] == "jtpixel-style")
        self.assertEqual(lora["trigger"], "jtpixel")
        self.assertEqual(lora["status"], "ready")
        self.assertEqual(len(lora["sha256"]), 64)
        self.assertEqual(lora["size_bytes"], 148711360)
        self.assertEqual(lora["download"]["route"],
                         "google-drive-private")
        status = loras.lora_status(ROOT)
        # Binary not in git: absent here means download-required,
        # present (laptop) means ready. Never pending, never fake.
        self.assertIn(status["status"], ("download-required", "ready"))
        if status["status"] == "download-required":
            self.assertIn("fetch on first use", status["label"])

    def _fixture_root(self, tmp, stage_all=False):
        # Isolated manifest fixture (CI has no GGUFs; a laptop may).
        # Production pins in ROOT are never touched.
        import hashlib
        import json
        from node import loras
        root = Path(tmp)
        (root / "loras").mkdir()
        manifest = loras.load_manifest(ROOT)
        blob = b"GGUF-fixture-lora"
        if stage_all:
            for item in manifest["loras"]:
                item["status"] = "ready"
                item["sha256"] = hashlib.sha256(blob).hexdigest()
                item["size_bytes"] = len(blob)
                (root / "loras" / item["files"]["gguf"]).write_bytes(blob)
        (root / "loras" / "manifest.json").write_text(
            json.dumps(manifest), "utf8")
        return root, manifest, blob

    def test_package_check_refuses_missing_lora(self):
        import tempfile
        from node import loras
        with tempfile.TemporaryDirectory() as tmp:
            root, _, _ = self._fixture_root(tmp)
            with self.assertRaises(ValueError) as ctx:
                loras.package_check(root)
            self.assertIn("release blocked", str(ctx.exception))

    def test_stack_default_for_game_project_fails_loud_pending(self):
        import tempfile
        from node import loras
        with tempfile.TemporaryDirectory() as tmp:
            root, _, _ = self._fixture_root(tmp)
            with self.assertRaises(ValueError):
                loras.stack_for_render(root, project="jero-terminal")
            off = loras.stack_for_render(root, project="jero-terminal",
                                         use_jtpixel=False)
            self.assertFalse(off["enabled"])
            plain = loras.stack_for_render(root, project="other")
            self.assertFalse(plain["enabled"])

    def test_ready_lora_stack_and_sidecar(self):
        import hashlib
        import tempfile
        from node import gallery, loras
        with tempfile.TemporaryDirectory() as tmp:
            # Stage EVERY manifest entry: package_check requires all
            # LoRAs ready, not just jtpixel (CI missing-GGUF fix).
            root, manifest, blob = self._fixture_root(
                tmp, stage_all=True)
            status = loras.lora_status(root)
            self.assertEqual(status["status"], "ready")
            stack = loras.stack_for_render(root, project="jero-terminal")
            self.assertTrue(stack["enabled"])
            self.assertIn("<lora:jtpixel-style-F16:1.0>",
                          stack["prompt_tag"])
            self.assertEqual(stack["trigger"], "jtpixel")
            image = root / "render.png"
            image.write_bytes(b"png")
            gallery.write_sidecar(
                image, "jtpixel street", 7, "moss",
                loras=loras.sidecar_records(stack))
            sidecar = gallery.read_sidecar(image)
            self.assertEqual(sidecar["loras"][0]["name"], "jtpixel-style")
            self.assertEqual(sidecar["loras"][0]["weight"], 1.0)
            self.assertEqual(sidecar["loras"][0]["sha256"],
                             hashlib.sha256(blob).hexdigest())
            checked = loras.package_check(root)
            self.assertEqual(len(checked), len(manifest["loras"]))
            self.assertTrue(all(c["status"] == "ready"
                                for c in checked))

    def test_models_panel_shows_lora_slot(self):
        models = [p for p in cc.panels(FIXTURE)
                  if p["id"] == "models"][0]
        self.assertTrue(any("LoRA" in line for line in models["lines"]))
        labelled = [p for p in cc.panels(dict(
            FIXTURE, lora_label="JT pixel style LoRA: pending training"))
            if p["id"] == "models"][0]
        self.assertIn("JT pixel style LoRA: pending training",
                      labelled["lines"])

    def test_panels_carry_world_art(self):
        for panel in cc.panels(FIXTURE):
            self.assertTrue(panel["art"].startswith("World/assets/"))
        page = cc.render_page(FIXTURE)
        self.assertIn("World/assets/new0.webp", page)
        self.assertIn("Artwork", (ROOT / "loras" / "README.md")
                      .read_text("utf8"))


class HardwareTests(unittest.TestCase):
    def test_budget_math(self):
        from node import hardware
        b = hardware.budget("balanced")
        self.assertEqual(b["vram_total_mb"], 6144)
        self.assertTrue(b["fits_vram"])
        self.assertTrue(b["ram_headroom_ok"])
        chat = hardware.budget("chat-max")
        # 0.9 chat-max = 9B hybrid: less VRAM, more RAM, 32k ctx
        self.assertLess(chat["vram_used_mb"], b["vram_used_mb"])
        self.assertGreater(chat["ram_used_mb"], b["ram_used_mb"])

    def test_render_preempts_chat_not_reverse(self):
        from node import hardware
        plan = hardware.eviction_plan("moss", ["heretic", "pockettts"])
        self.assertIn("heretic", plan["evict"])
        self.assertTrue(plan["fits"])
        self.assertIn("preempts", plan["notice"])
        chat = hardware.eviction_plan("heretic", ["moss"])
        self.assertNotIn("moss", chat["evict"])

    def test_packing_batches_renders_backfills(self):
        from node import hardware
        jobs = [{"id": "c1", "kind": "chat", "est_minutes": 2},
                {"id": "r1", "kind": "render", "est_minutes": 30},
                {"id": "k1", "kind": "cloud", "est_minutes": 5},
                {"id": "r2", "kind": "render", "est_minutes": 30}]
        packed = hardware.pack_queue(jobs)
        self.assertEqual(packed["order"], ["r1", "r2", "k1", "c1"])
        self.assertTrue(packed["rationale"])

    def test_probe_parse_and_unknown(self):
        from node import hardware
        parsed = hardware.parse_nvidia_smi("4200, 6144, 87")
        self.assertEqual(parsed["vram_used_mb"], 4200)
        self.assertEqual(parsed["gpu_util_pct"], 87)
        self.assertIsNone(hardware.parse_nvidia_smi("garbage"))
        lines = hardware.utilisation_lines({})
        self.assertIn("estimate", lines[0])
        real = hardware.utilisation_lines(
            {"hardware_probe": {"gpu": parsed, "ram_free_mb": 8000}})
        self.assertIn("nvidia-smi", real[0])
        self.assertIn("8000", real[1])


class WhatsAppControlTests(unittest.TestCase):
    def test_command_families(self):
        from node import whatsapp
        cases = {
            "status": "status", "briefing": "briefing",
            "pending": "pending", "pause": "pause", "resume": "resume",
            "gallery": "gallery", "help": "help",
        }
        for text, cmd in cases.items():
            self.assertEqual(whatsapp.parse_command(text)["cmd"], cmd)
        self.assertEqual(
            whatsapp.parse_command("queue render a red door")["job_type"],
            "render_batch")
        self.assertEqual(
            whatsapp.parse_command("queue kaggle train style")["job_type"],
            "kaggle_launch")
        self.assertEqual(
            whatsapp.parse_command("queue cloud draft notes")["job_type"],
            "cloud_inference")
        self.assertEqual(
            whatsapp.parse_command("queue worker browse docs")["job_type"],
            "qemu_worker")
        self.assertEqual(
            whatsapp.parse_command("schedule daily02:00 render batch")
            ["cmd"], "schedule")
        self.assertEqual(
            whatsapp.parse_command("model gemma-vision")["model"],
            "gemma-vision")
        self.assertFalse(whatsapp.parse_command("voice off")["on"])
        self.assertEqual(
            whatsapp.parse_command("kill abc123def456")["cmd"], "kill")
        self.assertIn("queue render", whatsapp.HELP_TEXT)

    def test_strangers_refused_and_confirmation_step(self):
        from node import whatsapp
        with self.assertRaises(PermissionError):
            whatsapp.stage_intent("+1000", "status", "+1999")
        staged = whatsapp.stage_intent(
            "+1999", "approve abc123def456", "+1999",
            job_type="publish")
        self.assertTrue(staged["needs_confirmation"])
        self.assertTrue(staged["needs_signed_decision"])
        queued = whatsapp.stage_intent(
            "+1999", "queue render a door", "+1999")
        self.assertTrue(queued["needs_signed_proposal"])


class MyaSideQueueTests(unittest.TestCase):
    def test_queue_approve_execute_round_trip(self):
        import tempfile
        from node import cli
        from node.executor import Executor
        from node.identity import Identity
        from node.ledger import Ledger
        from node.policy import load_policy
        from node.transport import RepoTransport
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "node").mkdir()
            policy_path = root / "node" / "policy.json"
            import json as _json
            policy_path.write_text(_json.dumps({
                "caps": {}, "trusted_approvers": {"mya": [], "jero": []}}),
                "utf8")
            mya_id = root / "mya-identity.dat"
            laptop_id = root / "laptop-identity.dat"
            base = ["--root", str(root)]
            cli.main(base + ["--identity", str(mya_id), "queue", "render",
                             "--prompt", "jtpixel toronto terminal",
                             "--project", "jero-terminal",
                             "--images", "8"])
            transport = RepoTransport(root)
            proposals = transport.proposals()
            self.assertEqual(len(proposals), 1)
            envelope = proposals[0]
            self.assertEqual(envelope["job_type"], "render_batch")
            # register Mya as trusted approver (public identity only)
            mya = Identity.load_or_create(mya_id)
            cli.main(base + ["approver", "--role", "mya",
                             "--node-id", mya.node_id,
                             "--public-key", mya.public_dict()
                             .get("public_key", "")])
            cli.main(base + ["--identity", str(mya_id), "approve",
                             envelope["envelope_hash"][:16],
                             "--role", "mya", "--reason", "within caps"])
            laptop = Identity.load_or_create(laptop_id)
            executor = Executor(
                laptop, transport, policy=load_policy(policy_path),
                seen_path=root / "node-state" / "seen.json",
                ledger=Ledger(root / "node-state" / "ledger.jsonl"),
                dry_run=True)
            outcomes = executor.poll_once()
            self.assertTrue(any(o.get("outcome") == "dry-run"
                                for o in outcomes), outcomes)
            # Dry preview stores no result and consumes nothing (#4).
            self.assertEqual(transport.results(), [])
            self.assertTrue(transport.pending())
