# P0.6 Baseline vs Optimized

## Result: PASS

## Identical run configuration

- Same 17 GiB Q4_K_M checkpoint
- Same native CPU runtime and greedy sampling
- Same exact 21-token rendered prompt
- Same generation limit 64
- Same host, compiler and build flags
- No checkpoint, tokenizer, template or sampling changes

Binary fingerprints:

- Baseline: `40f99e0adc2084e12f85137f7b9b64ada1951d6910f237bde17946c1f3e3864d`
- Optimized: `6f1b5525672b9da78e485575449cbf0980de751b8a93ac615d49d0b07906759a`

## Performance

| Metric | Baseline mean | Optimized | Improvement |
| --- | ---: | ---: | ---: |
| Prefill | 108.241 s | 70.646 s | 1.53x / 34.7% less |
| TTFT from process start | 108.371 s | 70.721 s | 1.53x / 34.7% less |
| Decode forward | 324.398 s | 208.518 s | 1.56x / 35.7% less |
| Decode TPS | 0.1973 | 0.3069 | 1.56x |
| Total wall | 433.74 s | 280.24 s | 1.55x / 35.4% less |
| Peak RSS | 12.12 GiB mean | 12.168 GiB | 0.4% increase; no reduction claimed |

Three isolated real full forwards were 3.47, 3.53 and 3.66 seconds after the
change. Baseline full-forward observations were 5.90–6.08 seconds.

## Numerical and output equivalence

- All 64 token IDs match exactly.
- The decoded output and `max_tokens` stop reason match exactly.
- First-token argmax remains ID 3422.
- 253,184 optimized-vs-baseline activation/logit values:
  - maximum absolute difference `0.0004692`
  - RMS difference `0.0000186177`
- Independent full-model reference tolerances remained 0.003 max absolute and
  0.0002 relative L2; they were not weakened.

## Regression

PASS:

- tokenizer and chat-template parity
- prompt and generated token checks
- model/context validation
- KV capacity, reset and bit-exact reset repeat
- independent numerical reference
- Q4_K, Q5_0, Q6_K, RMSNorm, softmax and matmul tests
- ASan/UBSan kernel checks

NOT TESTED:

- sustained multi-hour RSS stability
- active concurrent requests
- multicore/NUMA execution

