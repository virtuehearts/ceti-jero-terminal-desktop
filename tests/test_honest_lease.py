import threading
import unittest
from unittest.mock import patch
import test_autonomy_brain as f


class Cleanup(unittest.TestCase):
    def test_release_error(self):
        with f.tempfile.TemporaryDirectory() as folder:
            root, ident = f.Path(folder), f._test_identity()
            mgr = f.SubAgentManager(root, ident, shared_stop=f.SharedStop(root, ident))
            threads = []
            def broken(_):
                threads.append(threading.current_thread())
                raise OSError("fixture journal failure")
            with patch.object(mgr.journal, "release_lease", broken):
                result = mgr.run_batch("cleanup", [dict(id="task", kind="research", goal="local read",
                              resource_class="cpu_readonly")],
                              lambda *_: dict(ok=True, provider="local", dry_run=True, receipt_hash="fixture123"),
                              parent_remaining_caps=dict(max_steps=3, max_minutes=5, max_tokens=2000,
                                                         max_tool_calls=3, max_sim_sats=0),
                              expected_provider="local", allow_dry_run=True)
                self.assertEqual(len(threads), 1)
                threads[0].join(3)
                self.assertFalse(threads[0].is_alive())
                self.assertEqual(mgr.active_leases(), [])
                self.assertEqual(result["results"]["task"]["status"], "failed")
