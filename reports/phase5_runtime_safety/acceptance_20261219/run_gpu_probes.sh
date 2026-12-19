#!/usr/bin/env bash
# These are scoped historical probes, not full acceptance. Each checks GPU
# admission itself; do not run concurrently with any other GPU workload.
set -euo pipefail
cd "$(dirname "$0")/../../.."
model=${NEURX_MODEL:-/app/shuwen/model/Qwen3.6-35B-A3B}
out=$(mktemp -d "${TMPDIR:-/tmp}/neurx-gpu-probes.XXXXXXXX")
printf 'Evidence: %s\n' "$out"
git rev-parse HEAD > "$out/git-head.txt"
git status --short > "$out/git-status.txt"
sha256sum artifact/build/serving_native/neurx_serve artifact/build/serving_native/neurx_serve_phase53_injection > "$out/binary.sha256"
python3 tests/inference_server/phase52_model_cancellation.py artifact/build/serving_native/neurx_serve "$model" "$out/model-server.log" > "$out/model-probe.log" 2>&1
python3 tests/inference_server/phase541_sync_failure.py artifact/build/serving_native/neurx_serve_phase53_injection "$model" "$out/sync-server.log" > "$out/sync-probe.log" 2>&1
python3 tests/inference_server/phase5_real_model_probe.py artifact/build/serving_native/neurx_serve "$model" "$out/recovery-server.log" > "$out/recovery-probe.log" 2>&1
printf '%s\n' 'Scoped probes passed; full lifecycle acceptance remains unproven.'
