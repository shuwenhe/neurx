#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
compiler=${S_COMPILER:-/app/shuwen/s/bin/s}
tmp=$(mktemp -d "${TMPDIR:-/tmp}/neurx-qwen35-weight.XXXXXX")
trap 'rm -f "$tmp/neurx/inference/runtime/qwen35" "$tmp/neurx/inference/runtime/model_manifest.s" "$tmp/main.s" "$tmp/test"; rmdir "$tmp/neurx/inference/runtime" "$tmp/neurx/inference" "$tmp/neurx" "$tmp"' EXIT HUP INT TERM
mkdir -p "$tmp/neurx/inference/runtime"
ln -s "$root/src/inference/runtime/qwen35" "$tmp/neurx/inference/runtime/qwen35"
ln -s "$root/src/inference/runtime/model_manifest.s" "$tmp/neurx/inference/runtime/model_manifest.s"
cp "$root/test/native-construction/qwen35_weight_session_test.s" "$tmp/main.s"
cd "$tmp"
"$compiler" build main.s -o "$tmp/test"
"$tmp/test"
printf '%s\n' 'PASS S checkpoint bounded weight view'
