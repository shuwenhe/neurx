#!/usr/bin/env bash
set -euo pipefail
if [[ $# != 2 ]]; then echo "usage: $0 CLI MODEL" >&2; exit 2; fi
out=$(mktemp); err=$(mktemp); trap 'rm -f "$out" "$err"' EXIT
"$1" "$2" '你好' 1 >"$out" 2>"$err"
test -s "$out"
for field in tokenize_ms prefill_ms ttft_ms decode_ms total_ms; do
  grep -Eq "(^| )${field}=[0-9]+(\.[0-9]+)?" "$err" || { echo "missing timing $field" >&2; exit 1; }
done
printf 'PASS CLI timing fields\n'
