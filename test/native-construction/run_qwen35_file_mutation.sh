#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
compiler=${S_COMPILER:-/app/shuwen/s/bin/s}
tmp=$(mktemp -d "${TMPDIR:-/tmp}/neurx-qwen35-change.XXXXXX")
trap 'rm -f "$tmp/neurx/inference/runtime/qwen35" "$tmp/neurx/inference/runtime/model_manifest.s" "$tmp/main.s" "$tmp/test" "$tmp/weights.safetensors" "$tmp/weights.safetensors.new" "$tmp/weights.safetensors.gone"; rmdir "$tmp/neurx/inference/runtime" "$tmp/neurx/inference" "$tmp/neurx" "$tmp"' EXIT HUP INT TERM
mkdir -p "$tmp/neurx/inference/runtime"
ln -s "$root/src/inference/runtime/qwen35" "$tmp/neurx/inference/runtime/qwen35"
ln -s "$root/src/inference/runtime/model_manifest.s" "$tmp/neurx/inference/runtime/model_manifest.s"
header='{"weight":{"dtype":"BF16","shape":[2],"data_offsets":[0,4]}}'
length=${#header}
printf '%b' "\\$(printf '%03o' "$length")\\000\\000\\000\\000\\000\\000\\000" > "$tmp/weights.safetensors"
printf '%s' "$header" >> "$tmp/weights.safetensors"
printf '\200\077\200\077' >> "$tmp/weights.safetensors"
sed "s|__FIXTURE__|$tmp/weights.safetensors|" "$root/test/native-construction/qwen35_file_mutation_test.s" > "$tmp/main.s"
cd "$tmp"
"$compiler" build main.s -o "$tmp/test"
"$tmp/test"
printf '%s\n' 'PASS S checkpoint mutation rejection'
