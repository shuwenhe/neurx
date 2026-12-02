"""Phase C: MoE decoder half-layer and the complete Qwen3.5 decoder layer.

Independent reference (no torch) versus the native CUDA MoEDecoderLayer and
CompleteDecoderLayer. The MoE block math reuses the already-exercised numpy
BF16 reference ``qwen35_moe_reference.moe_reference``; the mixer half reuses the
Phase A FP32 single-layer reference. This suite adds only the post-attention
RMSNorm, the residual adds, and the two-half composition, validating every
intermediate (FP32 norms tightly, BF16 MoE at BF16 tolerance). It loads no real
checkpoint, implements no runtime registration, and claims no end-to-end tokens.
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
BUILD = ROOT / 'artifact/build/qwen36_phase_c'
sys.path.insert(0, str(HERE))
import test_qwen36_phase_a_layer as pa  # noqa: E402  mixer FP32 reference + input_rmsnorm
from qwen35_moe_reference import moe_reference  # noqa: E402  independent BF16 MoE reference

FP32_ATOL = 5e-5          # FP32 norms / mixer intermediates
FP32_REL_L2 = 5e-5
BF16_ATOL = 1.2e-2        # BF16 MoE block output (storage BF16, FP32 accumulation)
BF16_REL_L2 = 3e-2
FP32_TENSORS = {'normed', 'mixer_normed', 'mixer', 'attn_output', 'moe_normed'}
BF16_TENSORS = {'moe', 'output'}


def moe_spec(hidden=16, experts=16, top_k=8, inter=8, shared=6, seed=700):
    rng = np.random.default_rng(seed)
    s = dict(hidden=hidden, experts=experts, top_k=top_k, intermediate=inter,
             shared_intermediate=shared, eps=1e-6)
    s['post_attn_ln'] = (1 + rng.standard_normal(hidden) * 0.1).astype('f4').tolist()
    s['router'] = (rng.standard_normal((experts, hidden)) * 0.2).astype('f4').reshape(-1).tolist()
    s['shared_gate'] = (rng.standard_normal(hidden) * 0.2).astype('f4').tolist()
    s['shared_gate_proj'] = (rng.standard_normal((shared, hidden)) * 0.2).astype('f4').reshape(-1).tolist()
    s['shared_up_proj'] = (rng.standard_normal((shared, hidden)) * 0.2).astype('f4').reshape(-1).tolist()
    s['shared_down_proj'] = (rng.standard_normal((hidden, shared)) * 0.2).astype('f4').reshape(-1).tolist()
    s['experts_gate_up'] = [(rng.standard_normal((2 * inter, hidden)) * 0.2).astype('f4').reshape(-1).tolist()
                            for _ in range(experts)]
    s['experts_down'] = [(rng.standard_normal((hidden, inter)) * 0.2).astype('f4').reshape(-1).tolist()
                         for _ in range(experts)]
    return s


def _moe_block_reference(spec, normed_2d):
    payload = {k: spec[k] for k in ('hidden', 'experts', 'top_k', 'intermediate',
                                    'shared_intermediate', 'router', 'shared_gate',
                                    'shared_gate_proj', 'shared_up_proj', 'shared_down_proj',
                                    'experts_gate_up', 'experts_down')}
    payload['x'] = normed_2d.astype('f4').reshape(-1).tolist()
    return moe_reference(payload)


def moe_half_reference(spec, x_2d):
    hidden = spec['hidden']
    x_2d = np.asarray(x_2d, dtype=np.float32).reshape(-1, hidden)
    normed = pa.input_rmsnorm(x_2d, spec['post_attn_ln'], spec['eps'], np.float32)
    block = _moe_block_reference(spec, normed)
    moe = np.asarray(block['output'], dtype=np.float32).reshape(-1, hidden)
    output = (x_2d + moe).astype(np.float32)
    return dict(normed=normed.ravel(), moe=moe.ravel(), output=output.ravel(),
                top_indices=block['top_indices'])


def complete_reference(mixer_spec, moe_s, calls):
    mixed = pa.layer_reference({**mixer_spec, 'calls': calls}, np.float32)
    results = []
    for call, mref in zip(calls, mixed):
        if 'reset' in call:
            results.append(dict(reset=True))
            continue
        attn = np.asarray(mref['output'], dtype=np.float32).reshape(-1, mixer_spec['hidden'])
        half = moe_half_reference(moe_s, attn)
        results.append(dict(mixer_normed=mref['normed'], mixer=mref['mixer'],
                            attn_output=attn.ravel(), moe_normed=half['normed'],
                            moe=half['moe'], output=half['output']))
    return results


def metrics(actual, reference):
    a = np.asarray(actual, dtype=np.float64)
    b = np.asarray(reference, dtype=np.float64)
    delta = a - b
    norm = float(np.linalg.norm(b))
    return dict(
        shape=list(a.shape), dtype='float32',
        max_abs=float(np.max(np.abs(delta))) if a.size else 0.0,
        max_rel=float(np.max(np.abs(delta) / np.maximum(np.abs(b), 1e-8))) if a.size else 0.0,
        mean_abs=float(np.mean(np.abs(delta))) if a.size else 0.0,
        relative_l2=float(np.linalg.norm(delta) / norm) if norm else float(np.linalg.norm(delta)),
    )


class PhaseCLayer(unittest.TestCase):
    records = []

    @classmethod
    def setUpClass(cls):
        BUILD.mkdir(parents=True, exist_ok=True)
        cls.probe = BUILD / 'probe'
        if os.environ.get('QWEN36_PHASE_C_PROBE'):
            cls.probe = Path(os.environ['QWEN36_PHASE_C_PROBE'])
            return
        cuda = ROOT / 'backend/platform/cuda'
        command = ['nvcc', '-std=c++17', '-O2', '-lineinfo', '-U_FORTIFY_SOURCE',
                   '-D_FORTIFY_SOURCE=0', '--fmad=false', '-arch=sm_89',
                   str(HERE / 'qwen36_phase_c_layer_probe.cu'),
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
                                capture_output=True, text=True, timeout=180)
        self.assertEqual(result.returncode, 0 if success else 1, result.stdout[:4000] + result.stderr)
        return json.loads(result.stdout)

    def check_tensor(self, got, ref, key, label):
        m = metrics(got, ref)
        m.update(tensor=key, label=label)
        self.records.append(m)
        atol = FP32_ATOL if key in FP32_TENSORS else BF16_ATOL
        rel = FP32_REL_L2 if key in FP32_TENSORS else BF16_REL_L2
        self.assertLessEqual(m['max_abs'], atol, m)
        self.assertLessEqual(m['relative_l2'], rel, m)

    # --- MoE half-layer ---------------------------------------------------
    def _check_moe_half(self, spec, x, label):
        payload = dict(mode='moe', max_rows=x.shape[0], **spec,
                       calls=[dict(x=x.ravel().tolist())])
        got = self.run_probe(payload)['calls'][0]
        self.assertNotIn('error', got)
        ref = moe_half_reference(spec, x)
        for key in ('normed', 'moe', 'output'):
            self.check_tensor(got[key], ref[key], key, label)

    def test_moe_half_single_token(self):
        spec = moe_spec(seed=701)
        x = np.random.default_rng(1).standard_normal((1, spec['hidden'])).astype('f4') * 0.2
        self._check_moe_half(spec, x, 'moe_half_single')

    def test_moe_half_multi_token(self):
        spec = moe_spec(seed=702)
        x = np.random.default_rng(2).standard_normal((5, spec['hidden'])).astype('f4') * 0.2
        self._check_moe_half(spec, x, 'moe_half_multi')

    def test_moe_half_larger_config(self):
        spec = moe_spec(hidden=32, experts=32, top_k=8, inter=16, shared=8, seed=703)
        x = np.random.default_rng(3).standard_normal((4, spec['hidden'])).astype('f4') * 0.2
        self._check_moe_half(spec, x, 'moe_half_large')

    def test_moe_half_topk_1_and_all(self):
        for top_k, label in [(1, 'moe_half_topk1'), (8, 'moe_half_topk_all')]:
            spec = moe_spec(hidden=24, experts=8, top_k=top_k, inter=12, shared=6, seed=704 + top_k)
            x = np.random.default_rng(10 + top_k).standard_normal((3, spec['hidden'])).astype('f4') * 0.2
            self._check_moe_half(spec, x, label)

    def test_moe_half_hotspot_router_matches_indices(self):
        spec = moe_spec(hidden=32, experts=16, top_k=8, inter=16, shared=8, seed=705)
        router = np.full((16, 32), -20.0, dtype='f4')
        router[3] = 20.0
        spec['router'] = router.reshape(-1).tolist()
        x = np.random.default_rng(5).standard_normal((4, spec['hidden'])).astype('f4') * 0.2
        self._check_moe_half(spec, x, 'moe_half_hotspot')

    # --- Complete decoder layer ------------------------------------------
    def _check_complete(self, mixer_spec, moe_s, calls, label):
        got = self.run_probe(dict(mode='complete', mixer=mixer_spec, moe=moe_s, calls=calls))
        ref = complete_reference(mixer_spec, moe_s, calls)
        for index, (call_got, call_ref) in enumerate(zip(got['calls'], ref)):
            if 'reset' in call_ref:
                continue
            self.assertNotIn('error', call_got, call_got)
            for key in ('mixer_normed', 'mixer', 'attn_output', 'moe_normed', 'moe', 'output'):
                self.check_tensor(call_got[key], call_ref[key], key, f'{label}_op{index}')
        return got

    def test_complete_deltanet_plus_moe(self):
        mixer = pa.delta_fixture(hidden=16, kh=1, vh=2, kd=4, vd=4, conv=4, context=32, chunk=8, seed=81)
        moe_s = moe_spec(hidden=16, seed=801)
        x = np.random.default_rng(11).standard_normal((5, 16)).astype('f4') * 0.2
        self._check_complete(mixer, moe_s, [dict(x=x.ravel().tolist(), position=0)], 'complete_delta')

    def test_complete_full_attention_plus_moe(self):
        mixer = pa.full_fixture(hidden=16, qh=2, kh=1, dim=8, rotary=4, context=32, chunk=8, seed=82)
        moe_s = moe_spec(hidden=16, seed=802)
        x = np.random.default_rng(12).standard_normal((5, 16)).astype('f4') * 0.2
        self._check_complete(mixer, moe_s, [dict(x=x.ravel().tolist(), position=0)], 'complete_full')

    def test_complete_decode_equals_prefill(self):
        mixer = pa.full_fixture(hidden=16, qh=2, kh=1, dim=8, rotary=4, context=32, chunk=8, seed=83)
        moe_s = moe_spec(hidden=16, seed=803)
        x = np.random.default_rng(13).standard_normal((5, 16)).astype('f4') * 0.2
        prefill = self.run_probe(dict(mode='complete', mixer=mixer, moe=moe_s,
                                      calls=[dict(x=x.ravel().tolist(), position=0)]))
        prefill_rows = np.asarray(prefill['calls'][0]['output']).reshape(5, 16)
        decode = self.run_probe(dict(mode='complete', mixer=mixer, moe=moe_s,
                                     calls=[dict(x=row.tolist(), position=i) for i, row in enumerate(x)]))
        decode_rows = np.stack([np.asarray(c['output']) for c in decode['calls']])
        np.testing.assert_allclose(decode_rows, prefill_rows, rtol=2e-2, atol=1.2e-2)

    def test_complete_reset_and_errors(self):
        mixer = pa.delta_fixture(hidden=16, kh=1, vh=2, kd=4, vd=4, conv=4, context=4, chunk=4, seed=84)
        moe_s = moe_spec(hidden=16, seed=804)
        row = (np.random.default_rng(14).standard_normal(16).astype('f4') * 0.2).tolist()
        calls = [dict(x=row, position=0), dict(x=row[:-1], position=1), dict(reset=True),
                 dict(x=row, position=0)]
        got = self.run_probe(dict(mode='complete', mixer=mixer, moe=moe_s, calls=calls))['calls']
        self.assertNotIn('error', got[0])
        self.assertIn('error', got[1])
        self.assertEqual(got[3]['length'], 1)

    @classmethod
    def tearDownClass(cls):
        (BUILD / 'numerics.json').write_text(json.dumps(cls.records, indent=2) + '\n')


if __name__ == '__main__':
    unittest.main(verbosity=2)
