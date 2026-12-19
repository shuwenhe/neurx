#!/usr/bin/env bash
# This entry point runs the available scoped probes, not the complete gate.
set -euo pipefail
cd "$(dirname "$0")/.."
model=${NEURX_PHASE52_MODEL:-/app/shuwen/model/Qwen3.6-35B-A3B}
out=$(mktemp -d "${NEURX_PHASE52_LOG_ROOT:-reports/phase5_2_production_runtime}/run.XXXXXXXX")
printf 'Evidence directory: %s\n' "$out"
make build-openai-gateway >"$out/build.log" 2>&1
sha256sum artifact/build/serving_native/neurx_serve >"$out/binary.sha256"
git rev-parse HEAD >"$out/git-head.txt"
git status --short >"$out/git-status.txt"
python3 tests/inference_server/phase5_lifecycle_http.py artifact/build/serving_native/neurx_serve >"$out/http.log" 2>&1
python3 tests/inference_server/phase52_model_cancellation.py artifact/build/serving_native/neurx_serve "$model" "$out/cancellation-server.log" >"$out/cancellation.log" 2>&1
python3 tests/inference_server/phase52_tcp_model.py artifact/build/serving_native/neurx_serve "$model" "$out/tcp-server.log" >"$out/tcp.log" 2>&1
printf '%s\n' 'PENDING: scoped probes completed; full Phase 5.2 acceptance is not implemented or proven.' 'See reports/phase5_2_production_runtime/FINAL_PHASE5_2_REPORT.md.' | tee "$out/status.txt"
exit 1
