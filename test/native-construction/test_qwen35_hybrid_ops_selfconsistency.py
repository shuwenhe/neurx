"""Self-consistency tests for the independent Qwen3.5 hybrid-operator reference.

These tests require NO GPU, NO PyTorch and NO numpy: they run anywhere Python 3
runs. They validate operator *semantics* and the equivalences that the native
acceptance gates demand, by checking two independent formulations against each
other and checking mathematical invariants:

* Gated DeltaNet:  chunked form  ==  step-by-step recurrent form
  (Phase C acceptance: "Full Prefill 与 Chunk Prefill 一致性").
* Gated DeltaNet:  incremental decode with carried state  ==  full prefill
  (Phase C acceptance: "Prefill 与逐 Token Decode 一致性" / state cache).
* Partial RoPE:    pass-through dims are untouched, position 0 is identity,
  rotation preserves per-pair norm (Phase D).
* Gated attention: causal (future tokens never change past outputs) and GQA
  head grouping is exact (Phase D).
* MoE:             router top-k weights renormalise to 1 and match the sorted
  probabilities; the scatter and dense expert paths agree (Phase E).

They do NOT assert numerical equivalence to the official Transformers BF16 GPU
oracle, which is environment-blocked (needs torch 2.6.0+cu124 + CUDA). See
docs/reports/QWEN36_35B_A3B_NATIVE_INFERENCE_REPORT.md.
"""

from __future__ import annotations

import json
import math
import random
import unittest
from pathlib import Path

import qwen35_hybrid_ops_reference as ref

MODEL = Path(__file__).resolve().parents[2].parent / "model/Qwen3.6-35B-A3B"


def rng(seed):
    return random.Random(seed)


def rand_matrix(r, rows, cols, scale=1.0):
    return [[r.gauss(0.0, scale) for _ in range(cols)] for _ in range(rows)]


def max_abs_diff(a, b):
    worst = 0.0
    for ra, rb in zip(a, b):
        for xa, xb in zip(ra, rb):
            worst = max(worst, abs(xa - xb))
    return worst


def gen_delta_inputs(r, T, dk, dv):
    q = rand_matrix(r, T, dk)
    k = rand_matrix(r, T, dk)
    v = rand_matrix(r, T, dv)
    # realistic log-decay g <= 0 (= -exp(A_log)*softplus(...)) keeps decay in (0,1]
    g = [-ref.softplus(r.gauss(0.0, 1.0)) * math.exp(r.gauss(-1.0, 0.5)) for _ in range(T)]
    beta = [ref.sigmoid(r.gauss(0.0, 1.0)) for _ in range(T)]
    return q, k, v, g, beta


class GatedDeltaNet(unittest.TestCase):
    def test_chunk_equals_recurrent_across_boundaries(self):
        dk, dv = 12, 16
        for seed, T in enumerate([1, 2, 3, 4, 7, 8, 31, 63, 64, 65, 100, 128]):
            r = rng(1000 + seed)
            q, k, v, g, beta = gen_delta_inputs(r, T, dk, dv)
            for l2 in (True, False):
                rec_out, rec_state = ref.delta_rule_recurrent(q, k, v, g, beta, use_l2norm=l2)
                chk_out, chk_state = ref.delta_rule_chunk(q, k, v, g, beta, chunk_size=64, use_l2norm=l2)
                self.assertLess(max_abs_diff(rec_out, chk_out), 1e-8, f"T={T} l2={l2} output")
                self.assertLess(max_abs_diff(rec_state, chk_state), 1e-8, f"T={T} l2={l2} state")

    def test_chunk_equals_recurrent_small_chunk_size(self):
        dk, dv = 8, 8
        for seed, T in enumerate([5, 16, 33, 50]):
            r = rng(2000 + seed)
            q, k, v, g, beta = gen_delta_inputs(r, T, dk, dv)
            rec_out, rec_state = ref.delta_rule_recurrent(q, k, v, g, beta)
            chk_out, chk_state = ref.delta_rule_chunk(q, k, v, g, beta, chunk_size=16)
            self.assertLess(max_abs_diff(rec_out, chk_out), 1e-8, f"T={T}")
            self.assertLess(max_abs_diff(rec_state, chk_state), 1e-8, f"T={T}")

    def test_incremental_decode_matches_full_prefill(self):
        dk, dv = 10, 14
        for seed, T in enumerate([8, 33, 64, 70]):
            r = rng(3000 + seed)
            q, k, v, g, beta = gen_delta_inputs(r, T, dk, dv)
            full_out, full_state = ref.delta_rule_recurrent(q, k, v, g, beta)
            for split in (1, T // 2, T - 1):
                pre_out, pre_state = ref.delta_rule_recurrent(
                    q[:split], k[:split], v[:split], g[:split], beta[:split])
                suf_out, suf_state = ref.delta_rule_recurrent(
                    q[split:], k[split:], v[split:], g[split:], beta[split:], initial_state=pre_state)
                merged = pre_out + suf_out
                self.assertLess(max_abs_diff(full_out, merged), 1e-9, f"T={T} split={split} out")
                self.assertLess(max_abs_diff(full_state, suf_state), 1e-9, f"T={T} split={split} state")

    def test_chunk_honours_nonzero_initial_state(self):
        dk, dv = 8, 8
        r = rng(4242)
        q, k, v, g, beta = gen_delta_inputs(r, 40, dk, dv)
        init = rand_matrix(r, dk, dv, scale=0.3)
        rec_out, rec_state = ref.delta_rule_recurrent(q, k, v, g, beta, initial_state=init)
        chk_out, chk_state = ref.delta_rule_chunk(q, k, v, g, beta, chunk_size=16, initial_state=init)
        self.assertLess(max_abs_diff(rec_out, chk_out), 1e-8)
        self.assertLess(max_abs_diff(rec_state, chk_state), 1e-8)

    def test_runs_on_real_architecture_dims(self):
        cfg = json.loads((MODEL / "config.json").read_text())["text_config"]
        dk = cfg["linear_key_head_dim"]
        dv = cfg["linear_value_head_dim"]
        self.assertEqual((dk, dv), (128, 128))
        r = rng(777)
        q, k, v, g, beta = gen_delta_inputs(r, 5, dk, dv)
        rec_out, _ = ref.delta_rule_recurrent(q, k, v, g, beta)
        chk_out, _ = ref.delta_rule_chunk(q, k, v, g, beta, chunk_size=64)
        self.assertEqual(len(rec_out), 5)
        self.assertEqual(len(rec_out[0]), dv)
        self.assertLess(max_abs_diff(rec_out, chk_out), 1e-8)


class PartialRoPE(unittest.TestCase):
    def test_passthrough_dims_unchanged_and_pos0_identity(self):
        head_dim, rotary_dim, theta = 16, 8, 1_000_0.0
        r = rng(55)
        vec = [r.gauss(0.0, 1.0) for _ in range(head_dim)]
        cos0, sin0 = ref.rope_tables([0], rotary_dim, theta)
        rotated0 = ref.apply_partial_rope(vec, cos0[0], sin0[0])
        for i in range(head_dim):
            self.assertAlmostEqual(rotated0[i], vec[i], places=12, msg=f"pos0 dim {i}")
        cos, sin = ref.rope_tables([5], rotary_dim, theta)
        rotated = ref.apply_partial_rope(vec, cos[0], sin[0])
        for i in range(rotary_dim, head_dim):
            self.assertAlmostEqual(rotated[i], vec[i], places=12, msg=f"passthrough dim {i}")

    def test_rotation_preserves_pairwise_norm(self):
        rotary_dim, theta = 8, 1_000_0.0
        half = rotary_dim // 2
        r = rng(56)
        vec = [r.gauss(0.0, 1.0) for _ in range(rotary_dim)]
        cos, sin = ref.rope_tables([3], rotary_dim, theta)
        rot = ref.apply_partial_rope(vec, cos[0], sin[0])
        for i in range(half):
            before = vec[i] ** 2 + vec[i + half] ** 2
            after = rot[i] ** 2 + rot[i + half] ** 2
            self.assertAlmostEqual(before, after, places=10, msg=f"pair {i}")

    def test_relative_position_invariance_of_dot_product(self):
        # RoPE makes q.k depend only on the relative offset: rotating q at p+d
        # and k at p gives the same score as q at d and k at 0.
        rotary_dim, theta = 8, 1_000_0.0
        r = rng(57)
        q = [r.gauss(0, 1) for _ in range(rotary_dim)]
        k = [r.gauss(0, 1) for _ in range(rotary_dim)]
        cos, sin = ref.rope_tables([0, 3, 10, 13], rotary_dim, theta)
        q_at_3 = ref.apply_partial_rope(q, cos[1], sin[1])
        k_at_0 = ref.apply_partial_rope(k, cos[0], sin[0])
        q_at_13 = ref.apply_partial_rope(q, cos[3], sin[3])
        k_at_10 = ref.apply_partial_rope(k, cos[2], sin[2])
        self.assertAlmostEqual(ref.dot(q_at_3, k_at_0), ref.dot(q_at_13, k_at_10), places=9)


class GatedAttention(unittest.TestCase):
    def _inputs(self, r, H, Hkv, T, hd):
        query = [rand_matrix(r, T, hd) for _ in range(H)]
        gate = [rand_matrix(r, T, hd) for _ in range(H)]
        key = [rand_matrix(r, T, hd) for _ in range(Hkv)]
        value = [rand_matrix(r, T, hd) for _ in range(Hkv)]
        return query, gate, key, value

    def test_attention_is_causal(self):
        H, Hkv, T, hd = 4, 2, 7, 6
        r = rng(90)
        query, gate, key, value = self._inputs(r, H, Hkv, T, hd)
        scaling = hd ** -0.5
        short = ref.gated_attention(query, gate, key, value, scaling)
        # extend by one future token; earlier outputs must not change.
        for h in range(H):
            query[h].append([r.gauss(0, 1) for _ in range(hd)])
            gate[h].append([r.gauss(0, 1) for _ in range(hd)])
        for kv in range(Hkv):
            key[kv].append([r.gauss(0, 1) for _ in range(hd)])
            value[kv].append([r.gauss(0, 1) for _ in range(hd)])
        longer = ref.gated_attention(query, gate, key, value, scaling)
        for h in range(H):
            self.assertLess(max_abs_diff([short[h][t] for t in range(T)],
                                         [longer[h][t] for t in range(T)]), 1e-12, f"head {h}")

    def test_gqa_grouping_matches_explicit_repeat(self):
        H, Hkv, T, hd = 6, 3, 5, 4
        r = rng(91)
        query, gate, key, value = self._inputs(r, H, Hkv, T, hd)
        scaling = hd ** -0.5
        grouped = ref.gated_attention(query, gate, key, value, scaling)
        group = H // Hkv
        rep_key = [key[h // group] for h in range(H)]
        rep_val = [value[h // group] for h in range(H)]
        repeated = ref.gated_attention(query, gate, rep_key, rep_val, scaling)
        self.assertLess(max_abs_diff(
            [grouped[h][t] for h in range(H) for t in range(T)],
            [repeated[h][t] for h in range(H) for t in range(T)]), 1e-12)


class MoE(unittest.TestCase):
    def test_router_renormalises_and_selects_topk(self):
        num_experts, hidden, top_k = 16, 10, 4
        r = rng(120)
        weight = rand_matrix(r, num_experts, hidden)
        hidden_vec = [r.gauss(0, 1) for _ in range(hidden)]
        idx, scores = ref.moe_router(hidden_vec, weight, top_k)
        self.assertEqual(len(idx), top_k)
        self.assertEqual(len(set(idx)), top_k)
        self.assertAlmostEqual(math.fsum(scores), 1.0, places=12)
        # the selected experts must be the top_k by softmax probability.
        probs = ref.softmax(ref.matvec(weight, hidden_vec))
        expected = sorted(range(num_experts), key=lambda e: (-probs[e], e))[:top_k]
        self.assertEqual(idx, expected)

    def test_scatter_and_dense_expert_paths_agree(self):
        num_experts, hidden, inter, top_k, tokens_n = 8, 6, 5, 2, 4
        r = rng(121)
        weight = rand_matrix(r, num_experts, hidden)
        gate_up = [rand_matrix(r, 2 * inter, hidden) for _ in range(num_experts)]
        down = [rand_matrix(r, hidden, inter) for _ in range(num_experts)]
        tokens = rand_matrix(r, tokens_n, hidden)
        indices, scores = [], []
        for h in tokens:
            i, s = ref.moe_router(h, weight, top_k)
            indices.append(i)
            scores.append(s)
        dense = ref.moe_experts_dense(tokens, indices, scores, gate_up, down)
        scatter = ref.moe_experts_scatter(tokens, indices, scores, gate_up, down, num_experts)
        self.assertLess(max_abs_diff(dense, scatter), 1e-10)

    def test_sparse_block_adds_gated_shared_expert(self):
        num_experts, hidden, inter, shared_inter, top_k = 8, 6, 5, 7, 2
        r = rng(122)
        weight = rand_matrix(r, num_experts, hidden)
        gate_up = [rand_matrix(r, 2 * inter, hidden) for _ in range(num_experts)]
        down = [rand_matrix(r, hidden, inter) for _ in range(num_experts)]
        shared_gate_up = rand_matrix(r, 2 * shared_inter, hidden)
        shared_down = rand_matrix(r, hidden, shared_inter)
        shared_gate_w = [r.gauss(0, 1) for _ in range(hidden)]
        tokens = rand_matrix(r, 3, hidden)
        out, indices, scores = ref.sparse_moe_block(
            tokens, weight, gate_up, down, shared_gate_up, shared_down, shared_gate_w, top_k, num_experts)
        routed = ref.moe_experts_dense(tokens, indices, scores, gate_up, down)
        for t, h in enumerate(tokens):
            shared = ref._expert_mlp(h, shared_gate_up, shared_down)
            g = ref.sigmoid(ref.dot(shared_gate_w, h))
            expected = [routed[t][d] + g * shared[d] for d in range(hidden)]
            self.assertLess(max_abs_diff([out[t]], [expected]), 1e-10, f"token {t}")


class RmsNormGated(unittest.TestCase):
    def test_matches_manual_definition(self):
        r = rng(130)
        n = 12
        core = [r.gauss(0, 1) for _ in range(n)]
        gate = [r.gauss(0, 1) for _ in range(n)]
        weight = [abs(r.gauss(1, 0.1)) for _ in range(n)]
        eps = 1e-6
        got = ref.rms_norm_gated(core, gate, weight, eps)
        var = math.fsum(v * v for v in core) / n
        scale = 1.0 / math.sqrt(var + eps)
        expected = [core[i] * scale * weight[i] * ref.silu(gate[i]) for i in range(n)]
        self.assertLess(max_abs_diff([got], [expected]), 1e-12)


if __name__ == "__main__":
    unittest.main(verbosity=2)
