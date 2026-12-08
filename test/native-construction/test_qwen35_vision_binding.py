"""Test native visual checkpoint validation without a machine learning framework."""
import copy
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / 'artifact/build/qwen35_vision_binding'
MODEL = ROOT.parent / 'model/Qwen3.6-35B-A3B'


def fixture(path, mutation=None):
    cfg = {'model_type': 'qwen3_5_moe', 'vision_config': {
        'model_type': 'qwen3_5_moe', 'depth': 1, 'hidden_size': 4,
        'hidden_act': 'gelu_pytorch_tanh', 'intermediate_size': 6,
        'num_heads': 2, 'in_channels': 3, 'out_hidden_size': 8,
        'patch_size': 2, 'spatial_merge_size': 2, 'temporal_patch_size': 2,
        'num_position_embeddings': 16, 'deepstack_visual_indexes': []}}
    weights = {'patch_embed.proj.weight': [4, 3, 2, 2, 2],
        'patch_embed.proj.bias': [4], 'pos_embed.weight': [16, 4],
        'merger.norm.weight': [4], 'merger.norm.bias': [4],
        'merger.linear_fc1.weight': [16, 16], 'merger.linear_fc1.bias': [16],
        'merger.linear_fc2.weight': [8, 16], 'merger.linear_fc2.bias': [8]}
    for name in ['norm1', 'norm2']:
        for suffix in ['weight', 'bias']: weights[f'blocks.0.{name}.{suffix}'] = [4]
    for name, dims in [('attn.qkv', (12, 4)), ('attn.proj', (4, 4)),
                       ('mlp.linear_fc1', (6, 4)), ('mlp.linear_fc2', (4, 6))]:
        weights[f'blocks.0.{name}.weight'] = list(dims)
        weights[f'blocks.0.{name}.bias'] = [dims[0]]
    if mutation: mutation(cfg, weights)
    (path / 'config.json').write_text(json.dumps(cfg))
    header = {}; payload = bytearray()
    for name, shape in weights.items():
        size = 2
        for n in shape: size *= n
        start = len(payload); payload.extend(bytes(size))
        header['model.visual.' + name] = {'dtype': 'BF16', 'shape': shape,
                                         'data_offsets': [start, len(payload)]}
    encoded = json.dumps(header).encode()
    (path / 'model.safetensors').write_bytes(struct.pack('<Q', len(encoded)) + encoded + payload)


class VisionBindingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        BUILD.mkdir(parents=True, exist_ok=True)
        cls.binary = BUILD / 'probe'
        src = ROOT / 'src/runtime/model'
        cmd = [os.environ.get('CXX', 'g++'), '-std=c++17', '-O2', '-Wall', '-Wextra', '-Werror',
               str(ROOT / 'test/native-construction/qwen35_vision_binding_probe.cpp'),
               str(src / 'qwen35_vision_binding.cpp'), str(src / 'mapped_weight_store.cpp'),
               '-lcrypto', '-o', str(cls.binary)]
        result = subprocess.run(cmd, text=True, capture_output=True)
        if result.returncode: raise AssertionError('native probe build failed:\n' + result.stderr)

    def run_probe(self, path):
        return subprocess.run([str(self.binary), str(path)], text=True, capture_output=True, timeout=30)

    def test_fixture_validates_full_vision_schema(self):
        with tempfile.TemporaryDirectory(dir=BUILD) as d:
            p = Path(d); fixture(p); result = self.run_probe(p)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), {'tensors': 21, 'depth': 1,
                'shape': [4, 3, 2, 2, 2], 'dtype': 'BF16'})

    def test_missing_or_wrong_shape_and_unknown_vision_tensor_rejected(self):
        mutations = [lambda c,w: w.pop('blocks.0.attn.qkv.bias'),
                     lambda c,w: w.update({'blocks.0.attn.qkv.bias': [11]}),
                     lambda c,w: w.update({'unknown.weight': [1]})]
        for mutation in mutations:
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory(dir=BUILD) as d:
                p = Path(d); fixture(p, mutation); self.assertNotEqual(self.run_probe(p).returncode, 0)

    def test_unsupported_vision_settings_rejected(self):
        for key, value in [('hidden_act', 'relu'), ('num_heads', 3),
                           ('num_position_embeddings', 15), ('deepstack_visual_indexes', [0])]:
            with self.subTest(key=key), tempfile.TemporaryDirectory(dir=BUILD) as d:
                p = Path(d); fixture(p, lambda c,w: c['vision_config'].__setitem__(key, value))
                self.assertNotEqual(self.run_probe(p).returncode, 0)

    @unittest.skipUnless(MODEL.is_dir(), 'real checkpoint not installed')
    def test_real_checkpoint_vision_weights(self):
        result = self.run_probe(MODEL)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {'tensors': 333, 'depth': 27,
            'shape': [1152, 3, 2, 16, 16], 'dtype': 'BF16'})

if __name__ == '__main__': unittest.main()
