# GPU Numerical Validation — GLM-4.7

Commit: `e7d91e4ec8b0a1e56b7d2594cf6f52e325192fd7`

## Status: BLOCKED (GPU inference not executed)

---

## What Cannot Be Measured

Since GPU inference is blocked by insufficient VRAM, no GPU logits were produced.
The following comparisons cannot be made:

| Comparison | Status |
|---|---|
| GPU logits vs CPU reference logits | BLOCKED |
| GPU argmax token vs CPU argmax | BLOCKED |
| Max absolute error (GPU vs CPU) | BLOCKED |
| RMS error | BLOCKED |
| NaN/Inf detection in GPU path | BLOCKED |
| Greedy token sequence agreement | BLOCKED |

---

## Existing CPU Numerical Reference (Available for Future Comparison)

The following CPU reference data was produced during P0.4/P0.5 and is available:

| Artifact | Location |
|---|---|
| Full first-token trace (47 layers + hidden + 154880 logits) | `/tmp/neurx_glm47_full.txt` (from P0.4) |
| Reference checksums | `reports/glm47/P04_ACTIVATION_CHECKSUMS.txt` |
| Independent NumPy scalar-formula reference | `tests/glm47/full_forward_reference.py` |

**Published CPU-reference errors (Phase P0.4/P0.6):**
- Layer 0 max abs: 1.15e-07
- Layer 46 max abs: 2.60e-04
- Final hidden max abs: 1.80e-06
- Logits max abs: 1.01e-04
- Argmax token: 3422 (consistent across CPU runs)

---

## Planned Numerical Validation Protocol

When GPU inference is available, compare GPU output against the CPU reference:

```python
# Tolerance levels for GPU vs CPU (float16/BF16 GPU arithmetic vs float32 CPU)
LAYER_MAX_ABS_TOL  = 0.005   # BF16 rounding accumulates across 47 layers
LOGITS_MAX_ABS_TOL = 0.010   # Larger tolerance for 154880-dim output logit
ARGMAX_AGREEMENT   = 100%    # Greedy token must match exactly

# Validation script (to be written when GPU path exists)
# tests/glm47_gpu/validate_gpu_vs_cpu.py
```

**Per-layer validation:**
1. Run CPU with `ModelTrace` enabled → reference activations.
2. Run GPU with layer trace output → GPU activations.
3. Compare per-layer max abs error, RMS, relative L2.
4. Verify argmax of logits matches.
5. Verify no NaN/Inf in any GPU tensor.

**Precision note:**
GPU inference will use FP16 or BF16 for most operations (quantized weights decoded
to BF16 intermediates). CPU uses FP32 throughout. A per-layer max abs error up to
0.005 is acceptable given 47 layers of BF16 accumulation; this is consistent with
the existing Qwen35 GPU validation approach.

---

## Status Summary

| Requirement | Status |
|---|---|
| Max absolute error measured | BLOCKED |
| RMS error measured | BLOCKED |
| Relative error measured | BLOCKED |
| Logits consistency | BLOCKED |
| Greedy token agreement | BLOCKED |
| NaN/Inf detection | BLOCKED |
| CPU reference available | PASS (P0.4 artifacts) |
| Tolerance specification documented | PASS |
