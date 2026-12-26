import app, core, tempfile, unittest, time, hashlib
from pathlib import Path
from unittest.mock import patch, Mock


class Worker(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=".")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        paths = patch.multiple(
            app, RUN=self.root, WORK=self.root, station=None, proc=None
        )
        paths.start()
        self.addCleanup(paths.stop)
        app.cancel.clear()
        self.s = app.station = core.Station(app, self.root / "id")
        self.addCleanup(self.s.shutdown)

    def test_node(self):
        ident = core.identity(self.root / "id")
        self.assertEqual(ident, self.s.identity)
        self.assertEqual(32, (self.root / "id/identity.dat").stat().st_size)
        self.assertEqual(
            ident["node_id"],
            "hub" + hashlib.sha256(bytes.fromhex(ident["public_key"])).hexdigest()[:12],
        )
        self.assertNotIn("secret", ident)

    def test_memory(self):
        with patch.object(self.s.vectors, "embed", return_value=[1.0] + [0.0] * 767):
            self.s.remember("Retro Tokyo")
            self.assertEqual(self.s.recall("test")[0]["text"], "Retro Tokyo")
            self.s.control(dict(cmd="forget", id=1))
            self.assertFalse(self.s.recall("test"))

    def test_budget(self):
        with patch.object(app, "free_ram", return_value=12.0):
            plan = app.placement(dict(gpu="1"), None)
            self.assertEqual(
                plan[:6],
                ["--backend", "vulkan1", "--max-vram", "5.5", "--max-ram", "9"],
            )
            self.assertNotIn("--params-backend", plan)
        with patch.object(
            app.subprocess,
            "run",
            return_value=Mock(
                stdout=b"Vulkan0: iGPU\nVulkan1: NVIDIA GeForce RTX 3060"
            ),
        ):
            self.assertEqual(app.adapter("llama", "auto"), 1)

    def test_render(self):
        events = []
        app.proc = Mock()
        app.proc.poll.return_value = None
        app.proc.wait.side_effect = lambda *a: events.append("wait")

        def render(args, *a):
            self.assertIsNone(app.proc)
            self.assertTrue(str(args[2]).endswith("MOSS-Image-Uncensored-Q8_0.gguf"))
            events.append("render")
            args[-1].write_bytes(b"not-a-real-image" * 2)

        with (
            patch.object(app, "binary", return_value="sd-cli"),
            patch.object(app, "fetch", side_effect=lambda k: k),
            patch.object(app, "run", side_effect=render),
            patch.object(
                self.s.vectors, "close", side_effect=lambda: events.append("release")
            ),
        ):
            app.render(dict(prompt="test", gpu="0"))
            self.assertEqual(events, ["wait", "release", "render"])

    def test_schedule(self):
        self.s.control(dict(cmd="add", kind="image", items=["a", "b"]))
        self.s.control(dict(cmd="pause", value=True))
        with patch.object(app, "render", return_value={"name": "saved.png"}) as f:
            self.s.once()
            f.assert_not_called()
            self.s.control(dict(cmd="pause", value=False))
            self.s.control(dict(cmd="cancel", id=1))
            self.s.once()
            self.assertEqual(f.call_args.args[0]["prompt"], "b")
        self.s.control(dict(cmd="add", kind="research", items=["x"], repeat=3600))
        with patch.object(app, "research", return_value="report.md") as f:
            self.s.once()
            self.s.once()
            f.assert_called_once()
            self.assertGreater(self.s.listing()["jobs"][0]["due"], time.time() + 3550)

    def test_recover(self):
        self.s.control(dict(cmd="add", kind="image", items=["test"]))
        with self.s.db() as db:
            db.execute("update jobs set state='running'")
        s = core.Station(app, self.root / "id")
        self.assertEqual(s.listing()["jobs"][0]["state"], "queued")

    def test_vm(self):
        with self.assertRaises(ValueError):
            self.s.control(dict(cmd="add", kind="vm", items=["exit"], whpx=False))
        self.s.control(
            dict(
                cmd="add",
                kind="vm",
                items=["print(1)"],
                whpx=True,
                lang="python",
                seconds=300,
            )
        )
        with patch.object(
            app.chamber, "execute", return_value=dict(rc=0, text="1")
        ) as fn:
            self.s.once()
            self.assertEqual(fn.call_args.args[0]["seconds"], 300)
            self.assertEqual(self.s.listing()["jobs"][0]["state"], "done")


if __name__ == "__main__":
    unittest.main()
