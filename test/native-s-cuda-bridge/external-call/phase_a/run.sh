#!/usr/bin/env bash
set -euo pipefail
root=$(CDPATH= cd -- "$(dirname -- "$0")/../../../.." && pwd)
out="$root/artifact/build/native_s_cuda_bridge/phase_a"
mkdir -p "$out/src"
cp "$root/test/native-s-cuda-bridge/external-call/phase_a/main.s" "$out/src/main.s"
compiler=${S_COMPILER:-/app/shuwen/s/bin/s}
(cd "$out/src" && "$compiler" --emit-native-object main.s "$out/test.o")
readelf -Ws "$out/test.o" > "$out/symbols.log"
readelf -r "$out/test.o" > "$out/relocations.log"
for symbol in bridge_zero bridge_negative bridge_sum7; do
  grep -E "UND +$symbol$" "$out/symbols.log" >/dev/null
  grep -E "R_X86_64_PLT32.*$symbol" "$out/relocations.log" >/dev/null
done
cc -no-pie "$root/test/native-s-cuda-bridge/external-call/phase_a/host.c" "$out/test.o" -o "$out/test"
"$out/test"
echo 'PASS native S external integer calls and relocations'
