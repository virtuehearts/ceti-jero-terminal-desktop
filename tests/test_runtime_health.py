import unittest
from unittest.mock import patch
from pathlib import Path
import runtime_check

ROOT = Path(__file__).resolve().parents[1]


class RuntimeTests(unittest.TestCase):
    def test_both_launchers_check_before_use(self):
        for mode, launcher in [('worker','Background worker.cmd'),
                               ('desktop','Start CETI - Jero-terminal.cmd')]:
            cmd = (ROOT / launcher).read_text()
            self.assertNotIn('ready091', cmd)
            self.assertLess(cmd.index('-Component '+mode), cmd.index('python.exe'))
            self.assertIn('if errorlevel 1 goto fail', cmd)

    def test_worker_does_not_import_window(self):
        with patch.object(runtime_check.sys,'version_info',(3,12)), \
             patch.object(runtime_check.metadata,'version',side_effect={
                'cryptography':'46.0.5','segno':'1.6.6','tzdata':'2025.2'}.__getitem__), \
             patch.object(runtime_check,'import_module') as load:
            runtime_check.check('worker')
            self.assertEqual([x.args[0] for x in load.call_args_list],
                             ['cryptography','segno','tzdata'])

    def test_stale_version_refused(self):
        with patch.object(runtime_check.sys,'version_info',(3,12)), \
             patch.object(runtime_check.metadata,'version',return_value='0'):
            with self.assertRaisesRegex(RuntimeError, 'Repair'):
                runtime_check.check('desktop')
