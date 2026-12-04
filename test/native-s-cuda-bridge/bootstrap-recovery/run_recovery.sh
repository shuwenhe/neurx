#!/usr/bin/env bash
set -euo pipefail
root=$(CDPATH= cd -- "$(dirname -- "$0")/../../.." && pwd)
sroot=/app/shuwen/s
out="$root/artifact/build/native_s_cuda_bridge/bootstrap_recovery/reproduce"
mkdir -p "$out"
cd "$root"
uname -m > "$out/environment.log"
sha256sum "$sroot/bin/s_seed" "$sroot/bin/s_compiler" > "$out/tool_hashes.log"
for name in nested hoisted; do
 S_SOURCE_ROOT="$sroot" /usr/bin/time -f 'elapsed=%e rss_kib=%M exit=%x' -o "$out/$name.compile.time" \
  timeout 60s "$sroot/bin/s_seed" --compile-native-unit "$out/$name.ir" "$root/test/native-s-cuda-bridge/bootstrap-recovery/$name.s" > "$out/$name.compile.log" 2>&1
done
if S_SOURCE_ROOT="$sroot" timeout 60s "$sroot/bin/s_seed" --emit-standalone-amd64 "$out/nested.ir" "$out/nested" > "$out/nested.emit.log" 2>&1; then
 echo 'nested pending-borrow case unexpectedly accepted' >&2; exit 1
fi
grep -q 'unproven native borrow control flow' "$out/nested.emit.log"
S_SOURCE_ROOT="$sroot" timeout 60s "$sroot/bin/s_seed" --emit-standalone-amd64 "$out/hoisted.ir" "$out/hoisted" > "$out/hoisted.emit.log" 2>&1
status=0; "$out/hoisted" || status=$?
[ "$status" -eq 3 ]
S_SOURCE_ROOT="$sroot" "$sroot/src/cmd/dist/source_closure.sh" src/cmd/compile/main.s "$out/sources"
mapfile -t sources < "$out/sources"
for i in "${!sources[@]}"; do sources[$i]="$sroot/${sources[$i]}"; done
S_SOURCE_ROOT="$sroot" /usr/bin/time -f 'elapsed=%e rss_kib=%M exit=%x' -o "$out/compiler_compile.time" timeout 300s "$sroot/bin/s_seed" --compile-native-unit "$out/stage1.ir" "${sources[@]}" > "$out/compiler_compile.log" 2>&1
S_SOURCE_ROOT="$sroot" /usr/bin/time -f 'elapsed=%e rss_kib=%M exit=%x' -o "$out/compiler_emit.time" timeout 300s "$sroot/bin/s_seed" --emit-standalone-amd64 "$out/stage1.ir" "$out/stage1" > "$out/compiler_emit.log" 2>&1
sh "$sroot/misc/scripts/verify_true_selfhost.sh" "$out/stage1" > "$out/verify.log" 2>&1
sha256sum "$out/stage1" > "$out/stage1.sha256"
S_COMPILER="$out/stage1" "$root/test/native-s-cuda-bridge/external-call/phase_a/run.sh" > "$out/phase_a.log" 2>&1
S_COMPILER="$out/stage1" "$root/test/native-s-cuda-bridge/bootstrap-recovery/phase_a_extended/run.sh" > "$out/extended.log" 2>&1
printf '%s\n' 'PASS: pending borrow rejected, safe reordered case executed, native stage1 built, integer C ABI tests passed'
cat "$out/compiler_compile.time" "$out/compiler_emit.time" "$out/phase_a.log" "$out/extended.log"
