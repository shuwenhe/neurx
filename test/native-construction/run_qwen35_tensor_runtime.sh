#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
compiler=${S_COMPILER:-/app/shuwen/s/bin/s}
tmp=$(mktemp -d "${TMPDIR:-/tmp}/neurx-qwen35-tensor.XXXXXX")
trap 'rm -f "$tmp/main.s" "$tmp/test"; rmdir "$tmp"' EXIT HUP INT TERM
cat "$root/test/native-construction/qwen35_tensor_runtime_test.s" > "$tmp/main.s"
tail -n +2 "$root/src/inference/runtime/qwen35/qwen35_tensor.s" >> "$tmp/main.s"
cd "$tmp"
"$compiler" build main.s -o "$tmp/test"
"$tmp/test"
printf '%s\n' 'PASS qwen35 S tensor layout and finite BF16 decode'
