#!/usr/bin/env bash
set -euo pipefail
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
out="$root/artifact/build/native_s_cuda_bridge"
mkdir -p "$out/control" "$out/call"
cp "$root/test/native-s-cuda-bridge/native_control.s" "$out/control/main.s"
cp "$root/test/native-s-cuda-bridge/native_call.s" "$out/call/main.s"
(cd "$out/control" && /app/shuwen/s/bin/s build main.s -o program && ./program)
file "$out/control/program"
set +e
(cd "$out/call" && /app/shuwen/s/bin/s --emit-native-object main.s native_call.o) > "$out/native_call.log" 2>&1
result=$?
set -e
cat "$out/native_call.log"
printf 'native_call_exit=%s\n' "$result"
if [ "$result" -eq 0 ]; then
  echo 'External object generation now succeeds; link and run must be independently verified.'
  exit 2
fi
if ! grep -q 'unresolved external function: main.neurx_cuda_init' "$out/native_call.log"; then exit 3; fi
exit 1
