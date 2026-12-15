"""Validate deterministic partial semantic fixtures without running inference."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[2]
FONT=Path('/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc')
class SemanticFixtureTest(unittest.TestCase):
    @unittest.skipUnless(FONT.exists(),'requires Noto CJK font')
    def test_manifest_is_complete_for_synthetic_subset_and_unique(self):
        path=ROOT/'scripts/qwen36_phase61_semantic_fixtures.py'
        self.assertTrue(path.is_file(),'fixture generator is missing')
        spec=importlib.util.spec_from_file_location('semantic_fixtures',path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)/'fixtures'; module.build(out,FONT)
            manifest=json.loads((out/'manifest.json').read_text()); rows=manifest['samples']
            self.assertEqual(manifest['status'],'INCOMPLETE')
            self.assertEqual(len(rows),35)
            self.assertEqual({c:sum(r['category']==c for r in rows) for c in ('geometry','ocr','special_size')},{'geometry':10,'ocr':15,'special_size':10})
            self.assertEqual(len({r['sha256'] for r in rows}),35)
            self.assertTrue(all(r['expected'] and r['prompt'] and (out/r['image']).is_file() for r in rows))
            self.assertTrue(all(hashlib.sha256((out/r['image']).read_bytes()).hexdigest()==r['sha256'] for r in rows))
            with self.assertRaises(FileExistsError): module.build(out,FONT)
if __name__=='__main__':unittest.main()
