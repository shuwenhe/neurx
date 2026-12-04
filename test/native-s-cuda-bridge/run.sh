#!/usr/bin/env bash
set -euo pipefail
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
cd "$root"
out="$root/artifact/build/native_s_cuda_bridge"
mkdir -p "$out"
nvcc -std=c++17 -O2 -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 -Xcompiler -fPIC -shared test/native-s-cuda-bridge/bridge.cu -o "$out/libneurx_cuda_bridge.so"
g++ -std=c++17 -O2 test/native-s-cuda-bridge/bridge_test.cpp -L"$out" -lneurx_cuda_bridge -Wl,-rpath,'$ORIGIN' -o "$out/bridge_test"
"$out/bridge_test"
CUDA_VISIBLE_DEVICES=-1 "$out/bridge_test" unavailable
g++ -std=c++17 -O2 test/native-s-cuda-bridge/dlopen_test.cpp -ldl -o "$out/dlopen_test"
"$out/dlopen_test" "$out/libneurx_cuda_bridge.so"
