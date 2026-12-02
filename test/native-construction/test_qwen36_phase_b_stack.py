"""Phase B: multi-layer hybrid decoder stack (mixer half only, no MoE).

Independent FP64/FP32 multi-layer oracle versus the native CUDA HybridDecoderStack.
The oracle chains the already-validated Phase A single-layer reference (input
RMSNorm -> mixer -> residual) across layers, keeping each layer's own accumulated
calls so attention KV cache and DeltaNet recurrent state are modelled per layer.
It never calls the production stack as its own reference. Covers progressive depth
(1/2/4/8/40), per-layer state isolation, numerical equivalence across prefill /
decode / chunked / prefill+decode / reset paths, and memory/latency measurement.
"""
import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MODEL = ROOT.parent / 'model/Qwen3.6-35B-A3B'
BUILD = ROOT / 'artifact/build/qwen36_phase_b'
sys.path.insert(0, str(HERE))
import test_qwen36_phase_a_layer as pa  # noqa: E402  reuse Phase A single-layer oracle + fixtures

REF_MAX_ABS = 5e-5          # cuda(FP32) vs independent FP32 reference, per intermediate
REF_RELATIVE_L2 = 2e-4      # accumulates mildly with depth; actual values recorded
EQUIV_ATOL = 2e-4           # cuda prefill vs cuda incremental decode (same kernels)
EQUIV_RTOL = 2e-4


def make_layer(kind, hidden, seed, context=64, chunk=8):
    if kind == 'full_attention':
        return pa.full_fixture(hidden=hidden, qh=2, kh=1, dim=8, rotary=4,
                               context=context, chunk=chunk, seed=seed)
    return pa.delta_fixture(hidden=hidden, kh=1, vh=2, kd=4, vd=4, conv=4,
                            context=context, chunk=chunk, seed=seed)


def make_stack(layer_types, hidden=16, context=64, chunk=8, seed0=1000):
    layers = [make_layer(t, hidden, seed0 + i, context, chunk) for i, t in enumerate(layer_types)]
    return dict(hidden=hidden, max_chunk=chunk, context=context, layers=layers)


def stack_reference(spec, ops, dtype):
    """Chain the Phase A single-layer reference with per-layer accumulated calls."""
    hidden = spec['hidden']
    layers = spec['layers']
    layer_calls = [[] for _ in layers]
    length = 0
    results = []
    for op in ops:
        if op['op'] == 'reset':
            layer_calls = [[] for _ in layers]
            length = 0
            results.append(dict(op='reset', length=0))
            continue
        x = np.asarray(op['x'], dtype=dtype).reshape(-1, hidden)
        rows = x.shape[0]
        position = length
        hidden_state = x
        layer_outputs = []
        for index, layer in enumerate(layers):
            normed = pa.input_rmsnorm(hidden_state, layer['input_ln'], layer['eps'], dtype)
            layer_calls[index].append(dict(x=normed.ravel().tolist(), position=position))
            oracle = pa.stage2.reference if layer['type'] == 'full_attention' else pa.stage3.reference
            mixed = oracle({**layer, 'calls': layer_calls[index]}, dtype)
            mixer = np.asarray(mixed[-1]['output'], dtype=dtype).reshape(-1, hidden)
            hidden_state = (hidden_state + mixer).astype(dtype)
            layer_outputs.append(hidden_state.ravel())
        length += rows
        results.append(dict(op=op['op'], length=length,
                            output=hidden_state.ravel(), layer_outputs=layer_outputs))
    return results


def metrics(actual, reference):
    a = np.asarray(actual, dtype=np.float64)
    b = np.asarray(reference, dtype=np.float64)
    delta = a - b
    norm = float(np.linalg.norm(b))
    return dict(
        shape=list(a.shape),
        dtype='float32',
        max_abs=float(np.max(np.abs(delta))) if a.size else 0.0,
        max_rel=float(np.max(np.abs(delta) / np.maximum(np.abs(b), 1e-8))) if a.size else 0.0,
        mean_abs=float(np.mean(np.abs(delta))) if a.size else 0.0,
        relative_l2=float(np.linalg.norm(delta) / norm) if norm else float(np.linalg.norm(delta)),
    )


class PhaseBStack(unittest.TestCase):
    records = []
    memory = []

    @classmethod
    def setUpClass(cls):
        BUILD.mkdir(parents=True, exist_ok=True)
        cls.probe = BUILD / 'probe'
        if os.environ.get('QWEN36_PHASE_B_PROBE'):
            cls.probe = Path(os.environ['QWEN36_PHASE_B_PROBE'])
            return
        cuda = ROOT / 'backend/platform/cuda'
        command = ['nvcc', '-std=c++17', '-O2', '-lineinfo', '-U_FORTIFY_SOURCE',
                   '-D_FORTIFY_SOURCE=0', '--fmad=false', '-arch=sm_89',
                   str(HERE / 'qwen36_phase_b_stack_probe.cu'),
                   str(cuda / 'hybrid_decoder_stack.cu'),
                   str(cuda / 'hybrid_decoder_layer.cu'),
                   str(cuda / 'hybrid_attention_cuda.cu'),
                   str(cuda / 'hybrid_deltanet_cuda.cu'),
                   str(cuda / 'hybrid_deltanet_bf16.cu'),
                   '-o', str(cls.probe)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=240)
        (BUILD / 'build.log').write_text(' '.join(command) + '\n' + result.stdout + result.stderr)
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)

    def run_probe(self, payload, success=True):
        started = time.perf_counter()
        result = subprocess.run([str(self.probe)], input=json.dumps(payload),
                                capture_output=True, text=True, timeout=240)
        wall = time.perf_counter() - started
        self.assertEqual(result.returncode, 0 if success else 1, result.stdout[:4000] + result.stderr)
        parsed = json.loads(result.stdout)
        parsed['_wall_seconds'] = wall
        return parsed

    def validate_against_reference(self, spec, ops, label):
        actual = self.run_probe({**spec, 'ops': ops, 'trace': True})
        reference = stack_reference(spec, ops, np.float32)
        depth = len(spec['layers'])
        # FP32 rounding accumulates through the per-layer residual adds, so the
        # absolute-error budget grows with depth while the magnitude-independent
        # relative_l2 gate stays strict (the real correctness check).
        max_abs_tol = REF_MAX_ABS * max(1.0, depth / 4.0)
        for op_index, (got, ref) in enumerate(zip(actual['ops'], reference)):
            if ref['op'] == 'reset':
                continue
            self.assertNotIn('error', got, got)
            self.assertEqual(got['length'], ref['length'])
            final = metrics(got['output'], ref['output'])
            final.update(label=label, depth=depth, op=op_index, tensor='final')
            self.records.append(final)
            self.assertLessEqual(final['max_abs'], max_abs_tol, final)
            self.assertLessEqual(final['relative_l2'], REF_RELATIVE_L2, final)
            for layer_index, (layer_out, layer_ref) in enumerate(zip(got['layer_outputs'], ref['layer_outputs'])):
                m = metrics(layer_out, layer_ref)
                m.update(label=label, depth=depth, op=op_index, layer=layer_index,
                         kind=actual['kinds'][layer_index], tensor='layer')
                self.records.append(m)
                self.assertLessEqual(m['max_abs'], max_abs_tol, m)
                self.assertLessEqual(m['relative_l2'], REF_RELATIVE_L2, m)
        return actual

    # --- B2 progressive integration ---------------------------------------
    def test_b2_1_single_deltanet_layer(self):
        spec = make_stack(['linear_attention'])
        x = np.random.default_rng(1).standard_normal((5, spec['hidden'])).astype('f4')
        self.validate_against_reference(spec, [dict(op='prefill', x=x.ravel().tolist())], 'b2.1')

    def test_b2_2_single_full_attention_layer(self):
        spec = make_stack(['full_attention'])
        x = np.random.default_rng(2).standard_normal((5, spec['hidden'])).astype('f4')
        self.validate_against_reference(spec, [dict(op='prefill', x=x.ravel().tolist())], 'b2.2')

    def test_b2_3_two_mixed_layers(self):
        spec = make_stack(['linear_attention', 'full_attention'])
        x = np.random.default_rng(3).standard_normal((6, spec['hidden'])).astype('f4')
        self.validate_against_reference(spec, [dict(op='prefill', x=x.ravel().tolist())], 'b2.3')

    def test_b2_4_four_mixed_layers(self):
        spec = make_stack(['linear_attention', 'linear_attention', 'linear_attention', 'full_attention'])
        x = np.random.default_rng(4).standard_normal((6, spec['hidden'])).astype('f4')
        self.validate_against_reference(spec, [dict(op='prefill', x=x.ravel().tolist())], 'b2.4')

    def test_b2_5_eight_mixed_layers(self):
        types = (['linear_attention', 'linear_attention', 'linear_attention', 'full_attention'] * 2)
        spec = make_stack(types)
        x = np.random.default_rng(5).standard_normal((6, spec['hidden'])).astype('f4')
        self.validate_against_reference(spec, [dict(op='prefill', x=x.ravel().tolist())], 'b2.5')

    def test_b2_6_forty_layer_real_ordering(self):
        config = json.loads((MODEL / 'config.json').read_text())['text_config']
        layer_types = config['layer_types']
        self.assertEqual(len(layer_types), config['num_hidden_layers'])
        self.assertEqual(layer_types.count('linear_attention'), 30)
        self.assertEqual(layer_types.count('full_attention'), 10)
        spec = make_stack(layer_types)
        x = np.random.default_rng(6).standard_normal((4, spec['hidden'])).astype('f4')
        actual = self.validate_against_reference(spec, [dict(op='prefill', x=x.ravel().tolist())], 'b2.6')
        self.assertEqual(actual['layer_count'], 40)
        self.assertEqual(actual['kinds'], layer_types)  # every configured layer executed in order

    # --- B4 numerical equivalence across execution paths ------------------
    def test_b4_prefill_decode_chunk_equivalence(self):
        types = ['linear_attention', 'full_attention', 'linear_attention', 'full_attention']
        spec = make_stack(types)
        hidden = spec['hidden']
        x = np.random.default_rng(21).standard_normal((5, hidden)).astype('f4')

        prefill = self.run_probe({**spec, 'ops': [dict(op='prefill', x=x.ravel().tolist())]})
        prefill_rows = np.asarray(prefill['ops'][0]['output']).reshape(5, hidden)

        decode_ops = [dict(op='decode', x=row.tolist()) for row in x]
        decode = self.run_probe({**spec, 'ops': decode_ops})
        decode_rows = np.stack([np.asarray(op['output']) for op in decode['ops']])
        np.testing.assert_allclose(decode_rows, prefill_rows, rtol=EQUIV_RTOL, atol=EQUIV_ATOL)

        chunk_ops = [dict(op='prefill', x=x[:2].ravel().tolist()),
                     dict(op='prefill', x=x[2:].ravel().tolist())]
        chunk = self.run_probe({**spec, 'ops': chunk_ops})
        chunk_rows = np.concatenate([np.asarray(op['output']).reshape(-1, hidden) for op in chunk['ops']])
        np.testing.assert_allclose(chunk_rows, prefill_rows, rtol=EQUIV_RTOL, atol=EQUIV_ATOL)

        mixed_ops = [dict(op='prefill', x=x[:2].ravel().tolist())] + \
                    [dict(op='decode', x=row.tolist()) for row in x[2:]]
        mixed = self.run_probe({**spec, 'ops': mixed_ops})
        mixed_last = np.asarray(mixed['ops'][-1]['output'])
        np.testing.assert_allclose(mixed_last, prefill_rows[-1], rtol=EQUIV_RTOL, atol=EQUIV_ATOL)

    def test_b4_reset_then_fresh_request_matches(self):
        types = ['linear_attention', 'full_attention', 'linear_attention']
        spec = make_stack(types)
        hidden = spec['hidden']
        x = np.random.default_rng(22).standard_normal((4, hidden)).astype('f4')
        clean = self.run_probe({**spec, 'ops': [dict(op='prefill', x=x.ravel().tolist())]})
        clean_out = np.asarray(clean['ops'][0]['output'])
        polluted = np.random.default_rng(99).standard_normal((3, hidden)).astype('f4')
        reused = self.run_probe({**spec, 'ops': [
            dict(op='prefill', x=polluted.ravel().tolist()),
            dict(op='reset'),
            dict(op='prefill', x=x.ravel().tolist())]})
        reused_out = np.asarray(reused['ops'][2]['output'])
        np.testing.assert_allclose(reused_out, clean_out, rtol=EQUIV_RTOL, atol=EQUIV_ATOL)

    # --- B3 state isolation -----------------------------------------------
    def test_b3_two_stacks_do_not_share_state(self):
        types = ['linear_attention', 'full_attention', 'linear_attention', 'full_attention']
        spec = make_stack(types, seed0=3000)
        hidden = spec['hidden']
        xa = np.random.default_rng(31).standard_normal((3, hidden)).astype('f4')
        xb = np.random.default_rng(32).standard_normal((3, hidden)).astype('f4')

        alone_b = self.run_probe({**spec, 'ops': [dict(op='prefill', x=xb.ravel().tolist())]})
        alone_b_out = np.asarray(alone_b['ops'][0]['output'])

        interleaved = self.run_probe(dict(isolation=True, stack_a=spec, stack_b=spec, steps=[
            dict(target='a', op='prefill', x=xa.ravel().tolist()),
            dict(target='b', op='prefill', x=xb.ravel().tolist()),
            dict(target='a', op='reset'),
            dict(target='b', op='decode', x=xb[0].tolist())]))
        steps = interleaved['steps']
        b_prefill = np.asarray(steps[1]['output'])
        # B's prefill is unaffected by A running first.
        np.testing.assert_allclose(b_prefill, alone_b_out, rtol=EQUIV_RTOL, atol=EQUIV_ATOL)
        # Resetting A does not disturb B: B can still decode at position 3.
        self.assertEqual(steps[3]['length'], 4)
        self.assertNotIn('error', steps[3])

    def test_b3_reset_restores_independent_state(self):
        spec = make_stack(['full_attention', 'linear_attention'], seed0=3100)
        hidden = spec['hidden']
        x = np.random.default_rng(33).standard_normal((3, hidden)).astype('f4')
        result = self.run_probe({**spec, 'ops': [
            dict(op='prefill', x=x.ravel().tolist()),
            dict(op='reset'),
            dict(op='prefill', x=x.ravel().tolist())]})
        first = np.asarray(result['ops'][0]['output'])
        after_reset = np.asarray(result['ops'][2]['output'])
        np.testing.assert_allclose(after_reset, first, rtol=EQUIV_RTOL, atol=EQUIV_ATOL)

    def test_b3_invalid_shapes_and_positions_rejected(self):
        spec = make_stack(['linear_attention', 'full_attention'], context=5, chunk=5)
        hidden = spec['hidden']
        row = np.random.default_rng(34).standard_normal(hidden).astype('f4').tolist()
        bad = self.run_probe({**spec, 'ops': [
            dict(op='prefill', x=row[:-1]),                 # not a multiple of hidden
            dict(op='prefill', x=(row * 6)),                # exceeds max_chunk
            dict(op='decode', x=row), dict(op='decode', x=row), dict(op='decode', x=row),
            dict(op='decode', x=row), dict(op='decode', x=row),
            dict(op='decode', x=row)]})                     # exceeds context
        ops = bad['ops']
        self.assertIn('error', ops[0])
        self.assertIn('error', ops[1])
        self.assertIn('error', ops[7])                      # context overflow surfaces

    # --- B5 memory and latency --------------------------------------------
    def test_b5_memory_scales_with_depth(self):
        builds = []
        allocs = []
        for depth in [1, 2, 4, 8]:
            types = (['linear_attention', 'linear_attention', 'linear_attention', 'full_attention']
                     * ((depth + 3) // 4))[:depth]
            spec = make_stack(types, seed0=4000)
            x = np.random.default_rng(40).standard_normal((4, spec['hidden'])).astype('f4')
            result = self.run_probe({**spec, 'ops': [dict(op='prefill', x=x.ravel().tolist())]})
            build_bytes = result['gpu_free_before'] - result['gpu_free_after_build']
            prefill_ms = result['ops'][0]['elapsed_ms']
            self.memory.append(dict(depth=depth, gpu_build_bytes=int(build_bytes),
                                    layer_buffer_bytes=result['allocated'],
                                    prefill_ms=prefill_ms, wall_seconds=result['_wall_seconds']))
            builds.append(build_bytes)
            allocs.append(result['allocated'])
        # Coarse GPU free-memory delta is quantized (~2 MiB granularity) so only a
        # monotonic check is meaningful; the precisely tracked per-layer buffer
        # bytes must scale strictly with depth.
        for shallow, deep in zip(builds, builds[1:]):
            self.assertGreaterEqual(deep, shallow)
        for shallow, deep in zip(allocs, allocs[1:]):
            self.assertGreater(deep, shallow)
        # The two-layer stack repeats one DeltaNet layer twice. The eight-layer
        # stack repeats the four-layer mixed pattern twice. Mixer weights and
        # state are included, so the two mixer kinds can report different bytes.
        self.assertEqual(allocs[1], 2 * allocs[0])
        self.assertEqual(allocs[3], 2 * allocs[2])

    @classmethod
    def tearDownClass(cls):
        (BUILD / 'numerics.json').write_text(json.dumps(cls.records, indent=2) + '\n')
        (BUILD / 'memory.json').write_text(json.dumps(cls.memory, indent=2) + '\n')


if __name__ == '__main__':
    unittest.main(verbosity=2)
