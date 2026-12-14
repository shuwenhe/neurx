#!/bin/bash
set -u
root=/app/shuwen/neurx
out="$root/artifact/acceptance/phase5_6"
cd "$root" || exit 1
for tool in memcheck initcheck; do
  mkdir -p "$out/final_$tool"
  printf 'Read the text exactly as shown in the image.\n' | python3 scripts/run_cuda_sanitizer.py --tool "$tool" -- artifact/build/qwen35_native/qwen35_vision_chat --native-image /app/shuwen/model/Qwen3.6-35B-A3B artifact/acceptance/qwen35_vision/text_card.jpg 4 65536 > "$out/final_$tool/stdout.txt" 2> "$out/final_$tool/stderr.txt"
  rc=$?
  printf '%s\n' "$rc" > "$out/final_$tool/exit.txt"
  printf '%s exit=%s\n' "$tool" "$rc"
done
