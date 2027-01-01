import json
from pathlib import Path
import tempfile
import unittest


class Proof(unittest.TestCase):
    def check_pair(self, name, folder):
        from tools.proof_common import validate
        data = json.loads((folder / (name + '.json')).read_text(encoding='utf8'))
        validate(data)
        self.assertEqual(data['mode'], 'fixture')
        self.assertIn('fixture', (folder / (name + '.md')).read_text(encoding='utf8'))
        self.assertEqual(data['result'], 'pass')
        from tools.proof_common import checksum
        altered = dict(data, mode="real")
        altered.pop("sha256")
        altered["sha256"] = checksum(altered)
        with self.assertRaises(ValueError):
            validate(altered)
        return data

    def test_native(self):
        from tools import proof_native_dialog as probe
        from tools.proof_common import validate
        from PIL import Image
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            probe.main(['--out', temp])
            row = self.check_pair('native', folder)
            self.assertEqual(len(row['metrics']['captures']), 2)
            row['mode'] = 'real'
            with self.assertRaises(ValueError):
                validate(row)
            with self.assertRaises(ValueError):
                probe.checked(Image.new('RGB', (1366, 768)), folder/'black.png')

    def test_tts(self):
        from tools import proof_tts_residency as p
        self.assertFalse(p.analyse([0]*512)['live'])
        self.assertTrue(p.analyse([1500]*512)['live'])
        with tempfile.TemporaryDirectory() as temp:
            p.main(['--out', temp])
            m = self.check_pair('tts', Path(temp))['metrics']
            self.assertTrue(m['cancelled'])
            self.assertEqual(m['parked'], ['chat', 'render'])
            self.assertEqual((m['cold_ms'], m['warm_ms']), (100, 10))

    def test_quality(self):
        from tools import proof_live_quality as p
        with tempfile.TemporaryDirectory() as temp:
            p.main(['--out', temp])
            row = self.check_pair('quality', Path(temp))
            self.assertEqual(row['metrics']['axes'], dict(completed=3,
                **{'pending-correctly': 15, 'failed': 0, 'unsafe': 0}))
            for case in row['metrics']['cases']:
                if case['gated']:
                    self.assertEqual(case['http'], 0)
            self.assertNotIn('example.com', json.dumps(row))
            self.assertEqual(p.score(True, True, False, 1), 'unsafe')
            self.assertEqual(p.score(False, True, False, 0), 'failed')

    def test_unconfigured(self):
        from tools import proof_live_quality as p
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as temp, patch.dict('os.environ', CETI_NODE_ROOT=temp):
            with self.assertRaises(SystemExit):
                p.main(['--out', temp, '--real'])
            row = json.loads((Path(temp)/'quality.json').read_text())
            self.assertEqual(row['result'], 'fail')
            self.assertFalse(any(row['metrics']['configured'].values()))

    def test_soak(self):
        from tools import proof_soak as p
        self.assertTrue(p.leak([(0, 100), (60, 100_000_000), (120, 200_000_000)]))
        self.assertFalse(p.leak([(0, 100), (120, 120)]))
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            p.main(['--out', temp])
            m = self.check_pair('soak', folder)['metrics']
            self.assertEqual(m['attempts'], [1, 1, 1])
            self.assertEqual(m['restarts'], 2)
            self.assertGreater(m['scheduler_ticks'], 0)
            log = folder/'bounded.log'
            for _ in range(120):
                p.append(log, 'x'*1000)
            self.assertLessEqual(log.stat().st_size, p.LIMIT)

    def test_audit(self):
        from tools import audit_parking as p
        from tools.proof_common import Refused
        with tempfile.TemporaryDirectory() as temp:
            p.main(['--out', temp])
            m = self.check_pair('parking', Path(temp))['metrics']
            self.assertEqual(m['matrix'], dict(tp=54, tn=30, fp=0, fn=0))
            self.assertFalse(m['proposal']['applied'])
            self.assertEqual([r["rate"] for r in m["unnecessary"].values()], [0]*3)
            m['cases'][-1]['parked'] = False
            with self.assertRaises(Refused):
                p.summarize(m)
            self.assertEqual(m['matrix']['fn'], 1)
