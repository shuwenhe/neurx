"""Checkpoint-backed layer bindings, using the production mmap reader."""
import subprocess
import tempfile
from pathlib import Path
import unittest
from test_qwen35_stage1 import model_fixture

ROOT = Path(__file__).resolve().parents[2]
MODEL = Path('/app/shuwen/model/Qwen3.6-35B-A3B')

class CheckpointBinding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix='neurx-binding-')
        cls.probe = Path(cls.tmp.name) / 'probe'
        sources = ['hybrid_config.cpp', 'mapped_weight_store.cpp', 'architecture_registry.cpp', 'qwen35_checkpoint_binding.cpp', 'qwen35_weight_reader.cpp']
        cmd = ['g++', '-std=c++17', '-O2', '-Wall', '-Wextra', '-Werror', str(ROOT/'test/native-construction/qwen36_checkpoint_binding_probe.cpp'), *[str(ROOT/'src/runtime/model'/s) for s in sources], '-lcrypto', '-o', str(cls.probe)]
        subprocess.run(cmd, check=True, capture_output=True, text=True)

    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()

    def test_fixture_binding_and_slice_lifetime(self):
        with tempfile.TemporaryDirectory() as d:
            model_fixture(Path(d))
            r = subprocess.run([str(self.probe), d, "fixture"], capture_output=True, text=True, check=True)
            self.assertEqual(r.stdout.splitlines(), ['2 1 1 33 36', 'retained 128 63'])

    def test_real_checkpoint_all_layers(self):
        if not MODEL.is_dir(): self.skipTest('real checkpoint unavailable')
        r = subprocess.run([str(self.probe), str(MODEL)], capture_output=True, text=True, check=True, timeout=60)
        self.assertEqual(r.stdout.splitlines()[0], '40 30 10 690 693')

    def test_incompatible_checkpoint_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d); model_fixture(p)
            import json
            config = json.loads((p/'config.json').read_text())
            config['text_config']['hidden_size'] = 16
            (p/'config.json').write_text(json.dumps(config))
            r = subprocess.run([str(self.probe), d], capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn('shape/dtype mismatch', r.stderr)
