#!/usr/bin/env bash
set -u
cd /app/shuwen/neurx
e=reports/phase5_runtime_safety/phase51447_evidence
b=/tmp/neurx-phase51447-gateway/neurx_serve
m=/app/shuwen/model/Qwen3.6-35B-A3B
i=artifact/acceptance/qwen35_vision/red_card.jpg
python3 tests/inference_server/phase59_multimodal_probe.py "$b" "$m" "$i" "$e/image-server.log" > "$e/image.log" 2>&1
printf '%s\n' "$?" > "$e/image.exit"
python3 reports/phase5_runtime_safety/phase51444_evidence/text-multitoken-sse.py "$b" "$m" "$i" "$e/text-server.log" > "$e/text.log" 2>&1
printf '%s\n' "$?" > "$e/text.exit"
python3 tests/inference_server/phase53_decode_cancel.py "$b" "$m" "$e/decode-server.log" > "$e/decode.log" 2>&1
printf '%s\n' "$?" > "$e/decode.exit"
python3 tests/inference_server/phase52_model_cancellation.py "$b" "$m" "$e/model-cancel-server.log" > "$e/model-cancel.log" 2>&1
printf '%s\n' "$?" > "$e/model-cancel.exit"
python3 tests/inference_server/phase51446_sse_disconnect.py "$b" "$m" "$e/disconnect-server.log" > "$e/disconnect.log" 2>&1
printf '%s\n' "$?" > "$e/disconnect.exit"
