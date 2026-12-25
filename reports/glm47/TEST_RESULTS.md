# Test results

| Check | Status | Command, exit and relevant output |
|---|---|---|
| Baseline inventory | PARTIAL | `python3 reports/glm47/inspect_gguf_baseline.py /app/shuwen/model/GLM-4.7-Flash-GGUF/GLM-4.7-Flash-Q4_K_M.gguf` exit 0: GGUF v3, 844 tensors, 44 metadata entries. Inventory is not an independent parser test or integrity check. |
| Existing asset preflight | PASS for expected rejection | `python3 scripts/check_inference_model.py /app/shuwen/model/GLM-4.7-Flash-GGUF --json` exit 1: missing config.json, tokenizer.json and safetensors. |
| A–M mission acceptance | NOT TESTED | No production GLM implementation exists; ordered tests A–M were not executed. No compile or Qwen regression was run, and no inference success is claimed. |
| CUDA lifecycle safety | BLOCKED | Existing scoped report identifies unresolved production integration and test gaps; no fresh validation run. |
