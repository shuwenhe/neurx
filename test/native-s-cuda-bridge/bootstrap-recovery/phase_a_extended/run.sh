#!/usr/bin/env bash
set -euo pipefail
root=$(CDPATH= cd -- "$(dirname -- "$0")/../../../.." && pwd)
out="$root/artifact/build/native_s_cuda_bridge/bootstrap_recovery/extended"
compiler=${S_COMPILER:?set S_COMPILER to the recovered native compiler}
mkdir -p "$out/src" "$out/float" "$out/badname"
cp "$root/test/native-s-cuda-bridge/bootstrap-recovery/phase_a_extended/main.s" "$out/src/main.s"
(cd "$out/src" && "$compiler" --emit-native-object main.s "$out/test.o")
readelf -Ws "$out/test.o" > "$out/symbols.log"
readelf -r "$out/test.o" > "$out/relocations.log"
for name in bridge_min bridge_max bridge_sum6 bridge_sum8; do
 grep -E "UND +$name$" "$out/symbols.log" >/dev/null
 grep -E "R_X86_64_PLT32.*$name" "$out/relocations.log" >/dev/null
done
cc -no-pie "$root/test/native-s-cuda-bridge/bootstrap-recovery/phase_a_extended/host.c" "$out/test.o" -o "$out/test"
"$out/test"
cat > "$out/float/main.s" <<'S'
package main
extern "libc:bridge_float" func bridge_float(float x) float
func main() int { float x = bridge_float(1.0); return 0 }
S
cat > "$out/badname/main.s" <<'S'
package main
extern "libc:bad;symbol" func invalid_name() int
func main() int { return invalid_name() }
S
for name in float badname; do
 if (cd "$out/$name" && "$compiler" --emit-native-object main.s "$out/$name.o") > "$out/$name.log" 2>&1; then
   echo "unexpected success: $name" >&2; exit 1
 fi
done
grep -q 'unsupported external parameter' "$out/float.log"
grep -q 'invalid external symbol' "$out/badname.log"
echo 'PASS native external integer boundaries, 6/8 arguments, internal call, and fail-closed signatures'
