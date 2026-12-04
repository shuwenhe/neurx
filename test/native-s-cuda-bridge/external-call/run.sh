#!/usr/bin/env bash
set -uo pipefail
root=$(CDPATH= cd -- "$(dirname -- "$0")/../../.." && pwd)
src="$root/test/native-s-cuda-bridge/external-call"
out="$root/artifact/build/native_s_cuda_bridge/external_call"
mkdir -p "$out"
for case_name in a_declaration b_zero c_integer d_pointer e_multiple f_units; do
  mkdir -p "$out/$case_name"
  cp "$src/$case_name/main.s" "$out/$case_name/main.s"
  for mode in mir object; do
    if [ "$mode" = mir ]; then args=(--emit-mir main.s output.mir); else args=(--emit-native-object main.s output.o); fi
    ( cd "$out/$case_name" && /app/shuwen/s/bin/s "${args[@]}" ) > "$out/$case_name/$mode.log" 2>&1
    result=$?
    printf '%s %s exit=%s\n' "$case_name" "$mode" "$result"
    [ "$result" -eq 0 ] || cat "$out/$case_name/$mode.log"
  done
done
cc -O0 -fPIC -c "$src/f_units/external.c" -o "$out/f_units/external.o"
cc -O0 -fPIC -c "$src/reference.c" -o "$out/reference.o"
cc -O0 -fPIC -S "$src/reference.c" -o "$out/reference.s"
readelf -h "$out/reference.o" > "$out/c-elf-header.txt"
readelf -Ws "$out/reference.o" > "$out/c-symbols.txt"
readelf -r "$out/reference.o" > "$out/c-relocations.txt"
objdump -dr "$out/reference.o" > "$out/c-disassembly.txt"
