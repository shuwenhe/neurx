"""Phase D: multi-layer stack of complete Qwen3.5 decoder layers (mixer + MoE).

Independent reference (no torch) versus the native CUDA CompleteDecoderStack.
Because the BF16 MoE half rounds and the router top-k is discrete, errors would
compound across many layers in a naive end-to-end comparison; the primary gate is
therefore per-layer stage-wise validation: every layer's output is checked against
the independent Phase C complete-layer reference given the GPU's actual input to
that layer (so each router sees the same input as the reference). A full end-to-end
independent chain additionally guards the shallow stacks. Reuses Phase A (mixer
FP32), Phase C (complete-layer + MoE BF16) references. Loads no real checkpoint,
registers no runtime, claims no end-to-end tokens.
"""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MODEL = ROOT.parent / 'model/Qwen3.6-35B-A3B'
BUILD = ROOT / 'artifact/build/qwen36_phase_d'
sys.path.insert(0, str(HERE))
import test_qwen36_phase_a_layer as pa  # noqa: E402  mixer FP32 reference
import test_qwen36_phase_c_layer as pc  # noqa: E402  complete-layer + MoE BF16 reference

BF16_ATOL = 1.2e-2
BF16_REL_L2 = 3e-2
HIDDEN = 16


def complete_layer_spec(kind, hidden, seed, context=32, chunk=8):
    if kind == 'full_attention':
        mixer = pa.full_fixture(hidden=hidden, qh=2, kh=1, dim=8, rotary=4,
                                context=context, chunk=chunk, seed=seed)
    else:
        mixer = pa.delta_fixture(hidden=hidden, kh=1, vh=2, kd=4, vd=4, conv=4,
                                 context=context, chunk=chunk, seed=seed)
    moe = pc.moe_spec(hidden=hidden, experts=16, top_k=8, inter=8, shared=6, seed=seed + 5000)
    return dict(mixer=mixer, moe=moe)


def make_stack(layer_types, hidden=HIDDEN, context=32, chunk=8, seed0=1000):
    layers = [complete_layer_spec(t, hidden, seed0 + i, context, chunk) for i, t in enumerate(layer_types)]
    return dict(hidden=hidden, max_chunk=chunk, context=context, layers=layers)


def complete_stack_reference(specs, ops):
    """Fully independent end-to-end chain: per-layer FP32 mixer then BF16 MoE."""
    hidden = specs[0]['mixer']['hidden']
    layer_calls = [[] for _ in specs]
    length = 0
    results = []
    for op in ops:
        if op['op'] == 'reset':
            layer_calls = [[] for _ in specs]
            length = 0
            results.append(dict(op='reset'))
            continue
        x = np.asarray(op['x'], dtype=np.float32).reshape(-1, hidden)
        rows = x.shape[0]
        position = length
        hidden_state = x
        layer_outputs = []
        for i, spec in enumerate(specs):
            layer_calls[i].append(dict(x=hidden_state.ravel().tolist(), position=position))
            mixer = pa.layer_reference({**spec['mixer'], 'calls': layer_calls[i]}, np.float32)
            attn = np.asarray(mixer[-1]['output'], dtype=np.float32).reshape(-1, hidden)
            moe = pc.moe_half_reference(spec['moe'], attn)
            hidden_state = np.asarray(moe['output'], dtype=np.float32).reshape(-1, hidden)
            layer_outputs.append(hidden_state.ravel())
        length += rows
        results.append(dict(op=op['op'], length=length, output=hidden_state.ravel(),
                            layer_outputs=layer_outputs))
    return results


def metrics(actual, reference):
    a = np.asarray(actual, dtype=np.float64)
    b = np.asarray(reference, dtype=np.float64)
    delta = a - b
    norm = float(np.linalg.norm(b))
    return dict(shape=list(a.shape), dtype='float32',
                max_abs=float(np.max(np.abs(delta))) if a.size else 0.0,
                max_rel=float(np.max(np.abs(delta) / np.maximum(np.abs(b), 1e-8))) if a.size else 0.0,
                mean_abs=float(np.mean(np.abs(delta))) if a.size else 0.0,
                relative_l2=float(np.linalg.norm(delta) / norm) if norm else float(np.linalg.norm(delta)))


class PhaseDStack(unittest.TestCase):
    records = []
    memory = []

    @classmethod
    def setUpClass(cls):
        BUILD.mkdir(parents=True, exist_ok=True)
        cls.probe = BUILD / 'probe'
        if os.environ.get('QWEN36_PHASE_D_PROBE'):
            cls.probe = Path(os.environ['QWEN36_PHASE_D_PROBE'])
            return
        cuda = ROOT / 'backend/platform/cuda'
        command = ['nvcc', '-std=c++17', '-O2', '-lineinfo', '-U_FORTIFY_SOURCE',
                   '-D_FORTIFY_SOURCE=0', '--fmad=false', '-arch=sm_89',
                   str(HERE / 'qwen36_phase_d_stack_probe.cu'),
                   str(cuda / 'hybrid_complete_stack.cu'),
                   str(cuda / 'hybrid_complete_layer.cu'),
                   str(cuda / 'hybrid_moe_layer.cu'),
                   str(cuda / 'hybrid_decoder_layer.cu'),
                   str(cuda / 'hybrid_attention_cuda.cu'),
                   str(cuda / 'hybrid_deltanet_cuda.cu'),
                   str(cuda / 'hybrid_deltanet_bf16.cu'),
                   str(cuda / 'hybrid_moe_bf16.cu'),
                   '-o', str(cls.probe)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=300)
        (BUILD / 'build.log').write_text(' '.join(command) + '\n' + result.stdout + result.stderr)
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)

    def run_probe(self, payload, success=True):
        result = subprocess.run([str(self.probe)], input=json.dumps(payload),
                                capture_output=True, text=True, timeout=300)
        self.assertEqual(result.returncode, 0 if success else 1, result.stdout[:4000] + result.stderr)
        return json.loads(result.stdout)

    def per_layer_validate(self, spec, x, label):
        """Primary gate: each layer vs independent reference given its GPU input."""
        actual = self.run_probe({**spec, 'ops': [dict(op='prefill', x=x.ravel().tolist())], 'trace': True})
        self.assertEqual(actual['layer_count'], len(spec['layers']))
        layer_outputs = actual['ops'][0]['layer_outputs']
        previous = np.asarray(x, dtype=np.float32).reshape(-1, HIDDEN)
        for i, layer in enumerate(spec['layers']):
            ref = pc.complete_reference(layer['mixer'], layer['moe'],
                                        [dict(x=previous.ravel().tolist(), position=0)])[0]
            got = np.asarray(layer_outputs[i], dtype=np.float32).reshape(-1, HIDDEN)
            m = metrics(got.ravel(), ref['output'])
            m.update(label=label, depth=len(spec['layers']), layer=i, kind=actual['kinds'][i])
            self.records.append(m)
            self.assertLessEqual(m['max_abs'], BF16_ATOL, m)
            self.assertLessEqual(m['relative_l2'], BF16_REL_L2, m)
            previous = got
        return actual

    # --- B2-style progressive depth (real complete layers) ----------------
    def test_d_1_single_complete_layer(self):
        spec = make_stack(['linear_attention'])
        x = np.random.default_rng(1).standard_normal((4, HIDDEN)).astype('f4') * 0.2
        self.per_layer_validate(spec, x, 'd1')

    def test_d_2_mixed_two_layers_end_to_end(self):
        spec = make_stack(['linear_attention', 'full_attention'])
        x = np.random.default_rng(2).standard_normal((5, HIDDEN)).astype('f4') * 0.2
        actual = self.per_layer_validate(spec, x, 'd2')
        # Shallow end-to-end independent chain cross-check.
        ref = complete_stack_reference(spec['layers'], [dict(op='prefill', x=x.ravel().tolist())])
        np.testing.assert_allclose(actual['ops'][0]['output'], ref[0]['output'],
                                   rtol=4e-2, atol=1.6e-2)

    def test_d_4_mixed_layers(self):
        spec = make_stack(['linear_attention', 'linear_attention', 'linear_attention', 'full_attention'])
        x = np.random.default_rng(4).standard_normal((5, HIDDEN)).astype('f4') * 0.2
        self.per_layer_validate(spec, x, 'd4')

    def test_d_8_mixed_layers(self):
        types = ['linear_attention', 'linear_attention', 'linear_attention', 'full_attention'] * 2
        spec = make_stack(types)
        x = np.random.default_rng(5).standard_normal((4, HIDDEN)).astype('f4') * 0.2
        self.per_layer_validate(spec, x, 'd8')

    def test_d_40_layer_real_ordering(self):
        config = json.loads((MODEL / 'config.json').read_text())['text_config']
        layer_types = config['layer_types']
        self.assertEqual(len(layer_types), config['num_hidden_layers'])
        self.assertEqual(layer_types.count('linear_attention'), 30)
        self.assertEqual(layer_types.count('full_attention'), 10)
        spec = make_stack(layer_types)
        x = np.random.default_rng(6).standard_normal((3, HIDDEN)).astype('f4') * 0.2
        actual = self.per_layer_validate(spec, x, 'd40')
        self.assertEqual(actual['layer_count'], 40)
        self.assertEqual(actual['kinds'], layer_types)  # every configured layer executed in order

    # --- decode / prefill equivalence (cuda self-consistency) -------------
    def test_d_decode_equals_prefill(self):
        spec = make_stack(['linear_attention', 'full_attention', 'linear_attention', 'full_attention'])
        x = np.random.default_rng(21).standard_normal((5, HIDDEN)).astype('f4') * 0.2
        prefill = self.run_probe({**spec, 'ops': [dict(op='prefill', x=x.ravel().tolist())]})
        prefill_rows = np.asarray(prefill['ops'][0]['output']).reshape(5, HIDDEN)
        decode = self.run_probe({**spec, 'ops': [dict(op='decode', x=row.tolist()) for row in x]})
        decode_rows = np.stack([np.asarray(c['output']) for c in decode['ops']])
        np.testing.assert_allclose(decode_rows, prefill_rows, rtol=3e-2, atol=1.5e-2)

    # --- state isolation --------------------------------------------------
    def test_d_two_stacks_isolated(self):
        spec = make_stack(['linear_attention', 'full_attention', 'linear_attention'], seed0=3000)
        xa = np.random.default_rng(31).standard_normal((3, HIDDEN)).astype('f4') * 0.2
        xb = np.random.default_rng(32).standard_normal((3, HIDDEN)).astype('f4') * 0.2
        alone_b = self.run_probe({**spec, 'ops': [dict(op='prefill', x=xb.ravel().tolist())]})
        alone_b_out = np.asarray(alone_b['ops'][0]['output'])
        interleaved = self.run_probe(dict(isolation=True, stack_a=spec, stack_b=spec, steps=[
            dict(target='a', op='prefill', x=xa.ravel().tolist()),
            dict(target='b', op='prefill', x=xb.ravel().tolist()),
            dict(target='a', op='reset'),
            dict(target='b', op='decode', x=xb[0].tolist())]))
        steps = interleaved['steps']
        np.testing.assert_array_equal(np.asarray(steps[1]['output']), alone_b_out)  # bit-exact isolation
        self.assertEqual(steps[3]['length'], 4)
        self.assertNotIn('error', steps[3])

    def test_d_reset_restores_state(self):
        spec = make_stack(['full_attention', 'linear_attention'], seed0=3100)
        x = np.random.default_rng(33).standard_normal((3, HIDDEN)).astype('f4') * 0.2
        result = self.run_probe({**spec, 'ops': [
            dict(op='prefill', x=x.ravel().tolist()),
            dict(op='reset'),
            dict(op='prefill', x=x.ravel().tolist())]})
        np.testing.assert_array_equal(np.asarray(result['ops'][0]['output']),
                                      np.asarray(result['ops'][2]['output']))

    def test_d_invalid_shapes_rejected(self):
        spec = make_stack(['linear_attention', 'full_attention'], context=4, chunk=4)
        row = (np.random.default_rng(34).standard_normal(HIDDEN).astype('f4') * 0.2).tolist()
        bad = self.run_probe({**spec, 'ops': [
            dict(op='prefill', x=row[:-1]),
            dict(op='prefill', x=row * 6),
            dict(op='decode', x=row), dict(op='decode', x=row), dict(op='decode', x=row),
            dict(op='decode', x=row), dict(op='decode', x=row)]})
        ops = bad['ops']
        self.assertIn('error', ops[0])
        self.assertIn('error', ops[1])
        self.assertIn('error', ops[6])

    # --- memory / latency -------------------------------------------------
    def test_d_memory_and_latency_scale(self):
        allocs = []
        for depth in [1, 2, 4, 8]:
            types = (['linear_attention', 'linear_attention', 'linear_attention', 'full_attention']
                     * ((depth + 3) // 4))[:depth]
            spec = make_stack(types, seed0=4000)
            x = np.random.default_rng(40).standard_normal((3, HIDDEN)).astype('f4') * 0.2
            result = self.run_probe({**spec, 'ops': [dict(op='prefill', x=x.ravel().tolist())]})
            self.memory.append(dict(depth=depth, layer_bytes=result['allocated'],
                                    gpu_build_bytes=int(result['gpu_free_before'] - result['gpu_free_after_build']),
                                    prefill_ms=result['ops'][0]['elapsed_ms']))
            allocs.append(result['allocated'])
        for shallow, deep in zip(allocs, allocs[1:]):
            self.assertGreater(deep, shallow)
        # Compare repeated layer compositions now that the mixer allocations
        # are counted alongside the shared wrapper and MoE workspace.
        self.assertEqual(allocs[1], 2 * allocs[0])
        self.assertEqual(allocs[3], 2 * allocs[2])

    @classmethod
    def tearDownClass(cls):
        (BUILD / 'numerics.json').write_text(json.dumps(cls.records, indent=2) + '\n')
        (BUILD / 'memory.json').write_text(json.dumps(cls.memory, indent=2) + '\n')


if __name__ == '__main__':
    unittest.main(verbosity=2)
