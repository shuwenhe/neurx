"""Independent FP64 reference for the Qwen3.5-MoE hybrid operators.

Faithful, pure-stdlib (no numpy / no torch / no CUDA) port of the operator
math in the pinned official source
``artifact/review/qwen35_stage3/source/official/modeling_qwen3_5_moe.py``:

* gated DeltaNet linear attention (recurrent and chunked forms),
* gated full attention core (GQA + causal softmax + output sigmoid gate),
* partial rotary position embedding (``rotate_half`` style, non-interleaved),
* Qwen MoE router / experts / shared-expert block.

This module is a NUMERICAL REFERENCE ONLY. It is never imported by the NeurX
runtime, cannot serve as an inference backend, and runs on CPU in Python
double precision. Its purpose is to validate operator *semantics* and
*self-consistency* (for example that the chunked gated delta rule equals the
step-by-step recurrent form, and that attention is causal) without requiring a
GPU, PyTorch, or numpy.

It is deliberately NOT yet calibrated against the official Transformers BF16
GPU oracle, which hard-requires ``torch==2.6.0+cu124`` and CUDA
(``configure_runtime`` in ``qwen35_official_reference.py``). See
``docs/reports/QWEN36_35B_A3B_NATIVE_INFERENCE_REPORT.md``.
"""

from __future__ import annotations

import math

Vector = list  # list[float]
Matrix = list  # list[list[float]]


# --------------------------------------------------------------------------- #
# Scalar activations (double precision, overflow-safe)                        #
# --------------------------------------------------------------------------- #
def sigmoid(x: float) -> float:
    if x >= 0.0:
        return 1.0 / (1.0 + math.exp(-x))
    z = math.exp(x)
    return z / (1.0 + z)


def silu(x: float) -> float:
    return x * sigmoid(x)


def softplus(x: float) -> float:
    # log(1 + exp(x)); for large x this is ~x, guarding against overflow.
    if x > 20.0:
        return x + math.log1p(math.exp(-x))
    return math.log1p(math.exp(x))


def softmax(values: Vector) -> Vector:
    hi = max(values)
    exps = [math.exp(v - hi) for v in values]
    total = sum(exps)
    return [e / total for e in exps]


# --------------------------------------------------------------------------- #
# Small linear-algebra helpers                                                #
# --------------------------------------------------------------------------- #
def dot(a: Vector, b: Vector) -> float:
    return math.fsum(x * y for x, y in zip(a, b))


def matvec(rows: Matrix, vec: Vector) -> Vector:
    """rows: [out][in] weight matrix; returns rows @ vec."""
    return [dot(row, vec) for row in rows]


def rms_norm(x: Vector, weight: Vector, eps: float) -> Vector:
    var = math.fsum(v * v for v in x) / len(x)
    scale = 1.0 / math.sqrt(var + eps)
    return [v * scale * w for v, w in zip(x, weight)]


def l2norm(x: Vector, eps: float = 1e-6) -> Vector:
    inv = 1.0 / math.sqrt(math.fsum(v * v for v in x) + eps)
    return [v * inv for v in x]


# --------------------------------------------------------------------------- #
# Partial rotary position embedding (official rotate_half, non-interleaved)   #
# --------------------------------------------------------------------------- #
def rope_tables(positions: list[int], rotary_dim: int, theta: float):
    """Return (cos, sin) tables of shape [len(positions)][rotary_dim].

    inv_freq[j] = theta ** (-(2j)/rotary_dim), then cos/sin are the frequency
    block concatenated with itself (GLM-style, matching apply_rotary_pos_emb).
    """
    half = rotary_dim // 2
    inv_freq = [theta ** (-(2.0 * j) / rotary_dim) for j in range(half)]
    cos, sin = [], []
    for pos in positions:
        angles = [pos * f for f in inv_freq]
        c = [math.cos(a) for a in angles]
        s = [math.sin(a) for a in angles]
        cos.append(c + c)
        sin.append(s + s)
    return cos, sin


def apply_partial_rope(vec: Vector, cos_t: Vector, sin_t: Vector) -> Vector:
    """Rotate the first ``rotary_dim`` entries of ``vec`` (rotate_half style).

    Dimensions at index >= rotary_dim are passed through unchanged.
    """
    rotary_dim = len(cos_t)
    half = rotary_dim // 2
    out = list(vec)
    rot = vec[:rotary_dim]
    # rotate_half(rot) = concat(-rot[half:], rot[:half])
    rotated = [-rot[i + half] for i in range(half)] + [rot[i] for i in range(half)]
    for i in range(rotary_dim):
        out[i] = rot[i] * cos_t[i] + rotated[i] * sin_t[i]
    return out


# --------------------------------------------------------------------------- #
# Gated DeltaNet linear attention (single head)                               #
# --------------------------------------------------------------------------- #
# q, k: [T][dk]; v: [T][dv]; g, beta: [T] (scalar gate / beta per step).
# ``g`` is the already-computed log-decay (official code feeds the raw gate and
# exponentiates inside); here we accept the same ``g`` used by both forms so the
# recurrent and chunked implementations are compared on identical inputs.
def delta_rule_recurrent(q, k, v, g, beta, use_l2norm=True, initial_state=None):
    T = len(q)
    dk = len(q[0])
    dv = len(v[0])
    if use_l2norm:
        q = [l2norm(r) for r in q]
        k = [l2norm(r) for r in k]
    scale = 1.0 / math.sqrt(dk)
    q = [[x * scale for x in r] for r in q]
    state = [row[:] for row in initial_state] if initial_state else [[0.0] * dv for _ in range(dk)]
    out = [[0.0] * dv for _ in range(T)]
    for t in range(T):
        gt = math.exp(g[t])
        bt = beta[t]
        for a in range(dk):
            for b in range(dv):
                state[a][b] *= gt
        kv_mem = [math.fsum(state[a][b] * k[t][a] for a in range(dk)) for b in range(dv)]
        delta = [(v[t][b] - kv_mem[b]) * bt for b in range(dv)]
        for a in range(dk):
            ka = k[t][a]
            srow = state[a]
            for b in range(dv):
                srow[b] += ka * delta[b]
        out[t] = [math.fsum(state[a][b] * q[t][a] for a in range(dk)) for b in range(dv)]
    return out, state


def delta_rule_chunk(q, k, v, g, beta, chunk_size=64, use_l2norm=True, initial_state=None):
    T = len(q)
    dk = len(q[0])
    dv = len(v[0])
    if use_l2norm:
        q = [l2norm(r) for r in q]
        k = [l2norm(r) for r in k]
    scale = 1.0 / math.sqrt(dk)
    q = [[x * scale for x in r] for r in q]

    pad = (chunk_size - T % chunk_size) % chunk_size
    Tp = T + pad
    qp = q + [[0.0] * dk for _ in range(pad)]
    kp = k + [[0.0] * dk for _ in range(pad)]
    vp = v + [[0.0] * dv for _ in range(pad)]
    gp = list(g) + [0.0] * pad
    bp = list(beta) + [0.0] * pad

    v_beta = [[vp[t][d] * bp[t] for d in range(dv)] for t in range(Tp)]
    k_beta = [[kp[t][d] * bp[t] for d in range(dk)] for t in range(Tp)]

    state = [row[:] for row in initial_state] if initial_state else [[0.0] * dv for _ in range(dk)]
    out = [[0.0] * dv for _ in range(Tp)]
    nch = Tp // chunk_size

    for c in range(nch):
        base = c * chunk_size
        n = chunk_size
        qc = [qp[base + i] for i in range(n)]
        kc = [kp[base + i] for i in range(n)]
        kbc = [k_beta[base + i] for i in range(n)]
        vbc = [v_beta[base + i] for i in range(n)]

        gcum = []
        acc = 0.0
        for i in range(n):
            acc += gp[base + i]
            gcum.append(acc)
        decay = [[(math.exp(gcum[i] - gcum[j]) if i >= j else 0.0) for j in range(n)] for i in range(n)]

        # attn = -((k_beta @ key^T) * decay) on the strict lower triangle.
        attn = [[0.0] * n for _ in range(n)]
        for i in range(n):
            for j in range(i):
                attn[i][j] = -(dot(kbc[i], kc[j]) * decay[i][j])
        # forward substitution: attn[i,:i] += attn[i,:i] @ attn[:i,:i]
        for i in range(1, n):
            row = [attn[i][a] for a in range(i)]
            for b in range(i):
                s = row[b]
                for a in range(i):
                    s += row[a] * attn[a][b]
                attn[i][b] = s
        for i in range(n):
            attn[i][i] += 1.0

        # value <- attn @ v_beta ;  k_cumdecay <- attn @ (k_beta * exp(gcum))
        value_c = [[math.fsum(attn[i][j] * vbc[j][d] for j in range(n)) for d in range(dv)] for i in range(n)]
        kexp = [[kbc[j][a] * math.exp(gcum[j]) for a in range(dk)] for j in range(n)]
        k_cumdecay = [[math.fsum(attn[i][j] * kexp[j][a] for j in range(n)) for a in range(dk)] for i in range(n)]

        glast = gcum[n - 1]
        # v_new[i] = value_c[i] - (k_cumdecay[i] . state), using the pre-chunk state.
        v_new = []
        for i in range(n):
            v_prime = [math.fsum(k_cumdecay[i][a] * state[a][d] for a in range(dk)) for d in range(dv)]
            v_new.append([value_c[i][d] - v_prime[d] for d in range(dv)])

        # core_out[i] = (q_i * exp(gcum[i])) @ state  +  (q_i k_j^T decay_ij) @ v_new
        for i in range(n):
            gexp_i = math.exp(gcum[i])
            attn_inter = [math.fsum(qc[i][a] * gexp_i * state[a][d] for a in range(dk)) for d in range(dv)]
            attn2 = [dot(qc[i], kc[j]) * decay[i][j] for j in range(n)]
            out[base + i] = [attn_inter[d] + math.fsum(attn2[j] * v_new[j][d] for j in range(n)) for d in range(dv)]

        # state <- state*exp(glast) + sum_i (kc[i]*exp(glast-gcum[i])) outer v_new[i]
        new_state = [[state[a][d] * math.exp(glast) for d in range(dv)] for a in range(dk)]
        for i in range(n):
            w = math.exp(glast - gcum[i])
            vn = v_new[i]
            for a in range(dk):
                ka = kc[i][a] * w
                nrow = new_state[a]
                for d in range(dv):
                    nrow[d] += ka * vn[d]
        state = new_state

    return out[:T], state


def rms_norm_gated(core: Vector, gate: Vector, weight: Vector, eps: float) -> Vector:
    """Qwen3_5MoeRMSNormGated: RMSNorm(core) * weight * silu(gate)."""
    normed = rms_norm(core, weight, eps)
    return [normed[i] * silu(gate[i]) for i in range(len(core))]


# --------------------------------------------------------------------------- #
# Gated full attention core (GQA + causal softmax + output sigmoid gate)      #
# --------------------------------------------------------------------------- #
# query/gate: [H][T][hd]; key/value: [Hkv][T][hd]; group = H // Hkv.
def gated_attention(query, gate, key, value, scaling):
    H = len(query)
    Hkv = len(key)
    group = H // Hkv
    T = len(query[0])
    hd = len(query[0][0])
    out = [[[0.0] * hd for _ in range(T)] for _ in range(H)]
    for h in range(H):
        kv = h // group
        for t in range(T):
            scores = [dot(query[h][t], key[kv][s]) * scaling for s in range(t + 1)]
            weights = softmax(scores)
            attended = [math.fsum(weights[s] * value[kv][s][d] for s in range(t + 1)) for d in range(hd)]
            out[h][t] = [attended[d] * sigmoid(gate[h][t][d]) for d in range(hd)]
    return out


# --------------------------------------------------------------------------- #
# Qwen MoE: router, experts (scatter + dense forms), shared expert            #
# --------------------------------------------------------------------------- #
def moe_router(hidden: Vector, weight_rows: Matrix, top_k: int):
    """weight_rows: [num_experts][hidden]. Returns (indices, scores)."""
    logits = matvec(weight_rows, hidden)
    probs = softmax(logits)
    order = sorted(range(len(probs)), key=lambda e: (-probs[e], e))[:top_k]
    chosen = [probs[e] for e in order]
    denom = math.fsum(chosen)
    scores = [c / denom for c in chosen]
    return order, scores


def _expert_mlp(hidden: Vector, gate_up_rows: Matrix, down_rows: Matrix) -> Vector:
    gu = matvec(gate_up_rows, hidden)
    inter = len(down_rows[0])
    gate = gu[:inter]
    up = gu[inter:]
    act = [silu(gate[i]) * up[i] for i in range(inter)]
    return matvec(down_rows, act)


def moe_experts_dense(tokens, indices, scores, gate_up, down):
    """Per-token loop over that token's selected experts (independent form)."""
    H = len(tokens[0])
    out = [[0.0] * H for _ in tokens]
    for t, hidden in enumerate(tokens):
        acc = [0.0] * H
        for pos, e in enumerate(indices[t]):
            contrib = _expert_mlp(hidden, gate_up[e], down[e])
            w = scores[t][pos]
            for d in range(H):
                acc[d] += contrib[d] * w
        out[t] = acc
    return out


def moe_experts_scatter(tokens, indices, scores, gate_up, down, num_experts):
    """Official-style scatter: gather tokens per expert, then index_add."""
    H = len(tokens[0])
    out = [[0.0] * H for _ in tokens]
    for e in range(num_experts):
        for t in range(len(tokens)):
            for pos, chosen in enumerate(indices[t]):
                if chosen != e:
                    continue
                contrib = _expert_mlp(tokens[t], gate_up[e], down[e])
                w = scores[t][pos]
                for d in range(H):
                    out[t][d] += contrib[d] * w
    return out


def sparse_moe_block(tokens, router_w, gate_up, down, shared_gate_up, shared_down, shared_gate_w, top_k, num_experts):
    H = len(tokens[0])
    indices, scores = [], []
    for hidden in tokens:
        idx, sc = moe_router(hidden, router_w, top_k)
        indices.append(idx)
        scores.append(sc)
    routed = moe_experts_scatter(tokens, indices, scores, gate_up, down, num_experts)
    out = []
    for t, hidden in enumerate(tokens):
        shared = _expert_mlp(hidden, shared_gate_up, shared_down)
        g = sigmoid(dot(shared_gate_w, hidden))
        out.append([routed[t][d] + g * shared[d] for d in range(H)])
    return out, indices, scores
