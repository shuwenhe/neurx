#!/usr/bin/env bash
set -euo pipefail
if [[ $# -ne 1 ]]; then printf 'usage: %s CHECKPOINT.gguf\n' "$0" >&2; exit 2; fi
root="$(cd "$(dirname "$0")/../.." && pwd)"
model="$1"
tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT
cd "$root"
flags=(-std=c++17 -O2 -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 -arch=sm_89 --fmad=false)
quant=(src/runtime/model/glm47/quant_cuda.cu src/runtime/model/glm47/gguf_reader.cpp src/runtime/model/glm47/cpu_backend.cpp src/runtime/model/glm47/q4k.cpp)
nvcc "${flags[@]}" tests/glm47_gpu_phase02/quant_cuda_test.cu "${quant[@]}" -o "$tmpdir/quant"
nvcc "${flags[@]}" tests/glm47_gpu_phase02/real_chain_test.cu "${quant[@]}" -o "$tmpdir/chain"
nvcc "${flags[@]}" tests/glm47_gpu_phase02/mla_cache_test.cu src/runtime/model/glm47/{mla_gpu_cache.cu,mla_cpu.cpp,moe_cpu.cpp,cpu_backend.cpp,q4k.cpp} -o "$tmpdir/cache"
nvcc "${flags[@]}" tests/glm47_gpu_phase02/mla_stream_test.cu src/runtime/model/glm47/mla_gpu_cache.cu -o "$tmpdir/stream"
nvcc "${flags[@]}" -DNEURX_TEST_FAILURE_INJECTION tests/glm47_gpu_phase02/mla_failure_test.cu src/runtime/model/glm47/mla_gpu_cache.cu -o "$tmpdir/failure"
"$tmpdir/quant" "$model"
"$tmpdir/chain" "$model"
"$tmpdir/cache"
"$tmpdir/stream"
"$tmpdir/failure"
