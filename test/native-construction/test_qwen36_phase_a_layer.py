"""Phase A: single hybrid decoder sub-layer (input RMSNorm -> mixer -> residual).

Independent FP64/FP32 oracle versus the native CUDA HybridDecoderLayer. The mixer
math reuses the already-validated stage2 (Gated Full Attention) and stage3 (Gated
DeltaNet) references; this suite adds only the input RMSNorm and residual add and
validates every intermediate tensor (normed, mixer, output), not just the final
output. Removing the input normalization, the residual, or the unified dispatch
must change the measured tensors. No production runtime or preflight is touched.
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
BUILD = ROOT / 'artifact/build/qwen36_phase_a'
sys.path.insert(0, str(HERE))
import test_qwen35_stage2 as stage2  # noqa: E402  reuse validated attention oracle
import test_qwen35_stage3 as stage3  # noqa: E402  reuse validated deltanet oracle

ATOL = 2e-5          # cuda(FP32) vs independent FP32 reference, matches stage2/3 gates
RELATIVE_L2 = 5e-5
TENSORS = ('normed', 'mixer', 'output')


def full_fixture(hidden=12, qh=4, kh=2, dim=8, rotary=4, context=32, chunk=8, seed=521):
    rng = np.random.default_rng(seed)
    j = dict(type='full_attention', hidden=hidden, qh=qh, kh=kh, dim=dim, rotary=rotary,
             context=context, chunk=chunk, theta=1e7, eps=1e-6)
    for name, shape in [('qg', (qh * dim * 2, hidden)), ('k', (kh * dim, hidden)),
                        ('v', (kh * dim, hidden)), ('o', (hidden, qh * dim))]:
        j[name] = (rng.standard_normal(shape) * .15).astype('f4').ravel().tolist()
    for name in ['qnorm', 'knorm']:
        j[name] = (rng.standard_normal(dim) * .1).astype('f4').tolist()
    j['input_ln'] = (1 + rng.standard_normal(hidden) * .1).astype('f4').tolist()
    return j


def delta_fixture(hidden=7, kh=2, vh=4, kd=3, vd=4, conv=4, context=64, chunk=8, seed=781):
    rng = np.random.default_rng(seed)
    raw = 2 * kh * kd + vh * vd
    j = dict(type='linear_attention', hidden=hidden, kh=kh, vh=vh, kd=kd, vd=vd, conv=conv,
             context=context, chunk=chunk, eps=1e-6)
    for key, shape in [('qkv', (raw, hidden)), ('z', (vh * vd, hidden)), ('a', (vh, hidden)),
                       ('b', (vh, hidden)), ('out', (hidden, vh * vd)), ('conv_weight', (raw, conv))]:
        j[key] = (rng.standard_normal(shape) * .2).astype('f4').ravel().tolist()
    j['norm'] = (1 + rng.standard_normal(vd) * .1).astype('f4').tolist()
    j['alog'] = (rng.standard_normal(vh) * .2).astype('f4').tolist()
    j['dt'] = (rng.standard_normal(vh) * .2).astype('f4').tolist()
    j['input_ln'] = (1 + rng.standard_normal(hidden) * .1).astype('f4').tolist()
    return j


def input_rmsnorm(rows, weight, eps, dtype):
    """Match neurx::cuda::kernels::rms_norm: sequential square sum then rsqrt."""
    rows = np.asarray(rows, dtype=dtype)
    weight = np.asarray(weight, dtype=dtype)
    out = np.empty_like(rows)
    hidden = rows.shape[1]
    for r in range(rows.shape[0]):
        square = dtype(0)
        for c in range(hidden):
            square = dtype(square + dtype(rows[r, c] * rows[r, c]))
        inverse = dtype(1) / dtype(np.sqrt(dtype(square / dtype(hidden)) + dtype(eps)))
        out[r] = (rows[r] * inverse * weight).astype(dtype)
    return out


def layer_reference(j, dtype):
    """Complete sub-layer: residual=x; h=RMSNorm(x); h=mixer(h); out=residual+h."""
    hidden = j['hidden']
    mixer_calls, raw = [], []
    for call in j['calls']:
        if 'reset' in call:
            mixer_calls.append(dict(reset=True))
            raw.append(None)
            continue
        x = np.asarray(call['x'], dtype=dtype).reshape(-1, hidden)
        normed = input_rmsnorm(x, j['input_ln'], j['eps'], dtype)
        mixer_calls.append(dict(x=normed.ravel().tolist(), position=call['position']))
        raw.append(x)
    oracle = stage2.reference if j['type'] == 'full_attention' else stage3.reference
    mixed = oracle({**j, 'calls': mixer_calls}, dtype)
    results = []
    for call_result, x, original in zip(mixed, raw, j['calls']):
        if 'reset' in original:
            results.append(dict(reset=True))
            continue
        normed = input_rmsnorm(x, j['input_ln'], j['eps'], dtype)
        mixer = np.asarray(call_result['output'], dtype=dtype).reshape(-1, hidden)
        output = (x + mixer).astype(dtype)
        results.append(dict(normed=normed.ravel(), mixer=mixer.ravel(), output=output.ravel()))
    return results


def tensor_metrics(actual, reference32, reference64):
    a = np.asarray(actual, dtype=np.float64)
    b = np.asarray(reference32, dtype=np.float64)
    c = np.asarray(reference64, dtype=np.float64)
    delta = a - b
    denom = np.maximum(np.abs(b), 1e-8)
    norm = float(np.linalg.norm(b))
    return dict(
        shape=list(a.shape),
        dtype='float32',
        finite=bool(np.all(np.isfinite(a))),
        max_abs=float(np.max(np.abs(delta))) if a.size else 0.0,
        max_rel=float(np.max(np.abs(delta) / denom)) if a.size else 0.0,
        mean_abs=float(np.mean(np.abs(delta))) if a.size else 0.0,
        relative_l2=float(np.linalg.norm(delta) / norm) if norm else float(np.linalg.norm(delta)),
        ref32_ref64_max_abs=float(np.max(np.abs(b - c))) if a.size else 0.0,
    )


class PhaseALayer(unittest.TestCase):
    metrics = []

    @classmethod
    def setUpClass(cls):
        BUILD.mkdir(parents=True, exist_ok=True)
        cls.probe = BUILD / 'probe'
        if os.environ.get('QWEN36_PHASE_A_PROBE'):
            cls.probe = Path(os.environ['QWEN36_PHASE_A_PROBE'])
            return
        cuda = ROOT / 'backend/platform/cuda'
        command = ['nvcc', '-std=c++17', '-O2', '-lineinfo', '-U_FORTIFY_SOURCE',
                   '-D_FORTIFY_SOURCE=0', '--fmad=false', '-arch=sm_89',
                   str(HERE / 'qwen36_phase_a_layer_probe.cu'),
                   str(cuda / 'hybrid_decoder_layer.cu'),
                   str(cuda / 'hybrid_attention_cuda.cu'),
                   str(cuda / 'hybrid_deltanet_cuda.cu'),
                   str(cuda / 'hybrid_deltanet_bf16.cu'),
                   '-o', str(cls.probe)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=180)
        (BUILD / 'build.log').write_text(' '.join(command) + '\n' + result.stdout + result.stderr)
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)

    def run_probe(self, payload, success=True):
        result = subprocess.run([str(self.probe)], input=json.dumps(payload),
                                capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0 if success else 1, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def compare(self, j):
        actual = self.run_probe(j)
        reference32 = layer_reference(j, np.float32)
        reference64 = layer_reference(j, np.float64)
        self.assertEqual(len(actual['calls']), len(reference64))
        for index, (got, ref32, ref64) in enumerate(zip(actual['calls'], reference32, reference64)):
            if 'reset' in ref64:
                continue
            self.assertNotIn('error', got)
            for key in TENSORS:
                metric = tensor_metrics(got[key], ref32[key], ref64[key])
                metric.update(case=self.id(), call=index, tensor=key)
                self.metrics.append(metric)
                self.assertEqual(metric['shape'][0], int(np.asarray(ref64[key]).size), metric)
                self.assertTrue(metric['finite'], metric)
                self.assertLessEqual(metric['max_abs'], ATOL, metric)
                self.assertLessEqual(metric['relative_l2'], RELATIVE_L2, metric)
        return actual

    # --- A1 Gated DeltaNet single layer -----------------------------------
    def test_delta_prefill_all_intermediates(self):
        j = delta_fixture()
        j['calls'] = [dict(x=np.random.default_rng(1).standard_normal((5, j['hidden'])).astype('f4').ravel().tolist(), position=0)]
        self.compare(j)

    def test_delta_real_head_dimensions(self):
        j = delta_fixture(kd=128, vd=128, kh=16, vh=32, context=8, chunk=5)
        j['calls'] = [dict(x=np.random.default_rng(2).standard_normal((4, j['hidden'])).astype('f4').ravel().tolist(), position=0)]
        self.compare(j)

    def test_delta_decode_equals_prefill(self):
        j = delta_fixture()
        x = np.random.default_rng(3).standard_normal((5, j['hidden'])).astype('f4')
        j['calls'] = [dict(x=x.ravel().tolist(), position=0)]
        prefill = self.compare(j)['calls'][0]
        j['calls'] = [dict(x=row.tolist(), position=i) for i, row in enumerate(x)]
        steps = self.compare(j)['calls']
        np.testing.assert_allclose(np.concatenate([s['output'] for s in steps]),
                                   prefill['output'], rtol=1e-6, atol=1e-7)

    # --- A2 Gated Full Attention single layer -----------------------------
    def test_full_prefill_all_intermediates(self):
        j = full_fixture()
        j['calls'] = [dict(x=np.random.default_rng(4).standard_normal((5, j['hidden'])).astype('f4').ravel().tolist(), position=0)]
        self.compare(j)

    def test_full_real_head_dimensions_partial_rope(self):
        j = full_fixture(dim=256, rotary=64, qh=16)
        j['calls'] = [dict(x=np.random.default_rng(5).standard_normal((5, j['hidden'])).astype('f4').ravel().tolist(), position=0)]
        self.compare(j)

    def test_full_decode_equals_prefill_kv_cache(self):
        j = full_fixture()
        x = np.random.default_rng(6).standard_normal((5, j['hidden'])).astype('f4')
        j['calls'] = [dict(x=x.ravel().tolist(), position=0)]
        prefill = self.compare(j)['calls'][0]
        j['calls'] = [dict(x=row.tolist(), position=i) for i, row in enumerate(x)]
        steps = self.compare(j)['calls']
        np.testing.assert_allclose(np.concatenate([s['output'] for s in steps]),
                                   prefill['output'], rtol=2e-5, atol=2e-6)

    def test_full_causal_future_tokens_do_not_change_prefix(self):
        j = full_fixture()
        x = np.random.default_rng(7).standard_normal((5, j['hidden'])).astype('f4')
        j['calls'] = [dict(x=x.ravel().tolist(), position=0)]
        base = self.run_probe(j)['calls'][0]['output']
        x[-2:] = 100.0
        j['calls'] = [dict(x=x.ravel().tolist(), position=0)]
        perturbed = self.run_probe(j)['calls'][0]['output']
        np.testing.assert_array_equal(base[:-2 * j['hidden']], perturbed[:-2 * j['hidden']])

    def test_full_continuous_decode_nonzero_positions(self):
        j = full_fixture(context=2048)
        rng = np.random.default_rng(8)
        j['calls'] = [dict(x=rng.standard_normal(j['hidden']).astype('f4').tolist(), position=i) for i in range(48)]
        self.compare(j)

    # --- A3 Unified dispatcher --------------------------------------------
    def test_unified_dispatch_by_layer_types(self):
        hidden = 12
        full = full_fixture(hidden=hidden)
        delta = delta_fixture(hidden=hidden)
        layer_types = ['linear_attention', 'linear_attention', 'linear_attention', 'full_attention']
        x = np.random.default_rng(9).standard_normal((3, hidden)).astype('f4')
        payload = dict(unified=True, layer_types=layer_types, full=full, delta=delta,
                       calls=[dict(x=x.ravel().tolist(), position=0)])
        result = self.run_probe(payload)
        self.assertTrue(result['dispatch_consistent'])
        self.assertEqual([layer['kind'] for layer in result['layers']], layer_types)
        for layer, requested in zip(result['layers'], layer_types):
            source = dict(full if requested == 'full_attention' else delta)
            source['calls'] = [dict(x=x.ravel().tolist(), position=0)]
            reference = layer_reference(source, np.float32)[0]
            for key in TENSORS:
                metric = tensor_metrics(layer[key], reference[key], reference[key])
                self.assertLessEqual(metric['max_abs'], ATOL, (requested, key, metric))

    def test_unified_single_entry_handles_both_kinds(self):
        # The identical HybridDecoderLayer::forward drives both mixer kinds.
        hidden = 10
        for fixture in (full_fixture(hidden=hidden, qh=2, kh=1, dim=6, rotary=4),
                        delta_fixture(hidden=hidden, kh=1, vh=2, kd=4, vd=5, conv=3)):
            fixture['calls'] = [dict(x=np.random.default_rng(11).standard_normal((4, hidden)).astype('f4').ravel().tolist(), position=0)]
            actual = self.compare(fixture)
            self.assertIn(actual['kind'], ('full_attention', 'linear_attention'))

    # --- A4 Error handling / residual integrity ---------------------------
    def test_reset_and_invalid_input_rejected(self):
        j = delta_fixture(context=5, chunk=5)
        row = np.random.default_rng(12).standard_normal((1, j['hidden'])).astype('f4').ravel().tolist()
        j['calls'] = [dict(x=row, position=0), dict(x=row[:-1], position=1), dict(reset=True),
                      dict(x=row, position=0)]
        calls = self.run_probe(j)['calls']
        self.assertNotIn('error', calls[0])
        self.assertIn('error', calls[1])
        self.assertEqual(calls[3]['length'], 1)

    def test_residual_is_actually_added(self):
        # With a zero mixer output the layer would equal the residual; a nonzero
        # input_ln guarantees the mixer contributes, so output != input and the
        # output must equal input + mixer elementwise.
        j = full_fixture()
        x = np.random.default_rng(13).standard_normal((3, j['hidden'])).astype('f4')
        j['calls'] = [dict(x=x.ravel().tolist(), position=0)]
        call = self.run_probe(j)['calls'][0]
        got = np.asarray(call['output'])
        recomposed = x.ravel() + np.asarray(call['mixer'])
        np.testing.assert_allclose(got, recomposed, rtol=0, atol=1e-6)
        self.assertGreater(np.max(np.abs(got - x.ravel())), 1e-4)

    @classmethod
    def tearDownClass(cls):
        (BUILD / 'numerics.json').write_text(json.dumps(cls.metrics, indent=2) + '\n')


if __name__ == '__main__':
    unittest.main(verbosity=2)
