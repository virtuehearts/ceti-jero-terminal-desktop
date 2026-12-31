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
