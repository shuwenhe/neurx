#!/usr/bin/env bash
set -euo pipefail
if [[ $# -ne 1 ]]; then printf 'usage: %s MODEL.gguf\n' "$0" >&2; exit 2; fi
root="$(cd "$(dirname "$0")/../.." && pwd)"
tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT
cd "$root"
flags=(-std=c++17 -O2 -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 -arch=sm_89 --fmad=false)
base=src/runtime/model/glm47
nvcc "${flags[@]}" tests/glm47_gpu_phase04/mla_gpu_real_test.cu "$base"/{mla_attention_cuda.cu,quant_cuda.cu,gguf_reader.cpp,mla_cpu.cpp,moe_cpu.cpp,cpu_backend.cpp,q4k.cpp} -o "$tmpdir/mla"
nvcc "${flags[@]}" tests/glm47_gpu_phase04/moe_gpu_real_test.cu "$base"/{moe_cuda_component.cu,quant_cuda.cu,gguf_reader.cpp,moe_cpu.cpp,cpu_backend.cpp,q4k.cpp} -o "$tmpdir/moe"
nvcc "${flags[@]}" tests/glm47_gpu_phase04/layer_gpu_real_test.cu "$base"/{layer_cuda_component.cu,moe_cuda_component.cu,mla_attention_cuda.cu,quant_cuda.cu,gguf_reader.cpp,layer_mla.cpp,mla_cpu.cpp,moe_cpu.cpp,cpu_backend.cpp,q4k.cpp} -o "$tmpdir/layer"
nvcc "${flags[@]}" tests/glm47_gpu_phase04/layer2_gpu_real_test.cu "$base"/{layer_cuda_component.cu,moe_cuda_component.cu,mla_attention_cuda.cu,quant_cuda.cu,gguf_reader.cpp,layer_mla.cpp,mla_cpu.cpp,moe_cpu.cpp,cpu_backend.cpp,q4k.cpp} -o "$tmpdir/layer2"
nvcc "${flags[@]}" tests/glm47_gpu_phase04/expert_cache_test.cu "$base"/{expert_cuda_cache.cu,gguf_reader.cpp} -o "$tmpdir/cache"
nvcc "${flags[@]}" tests/glm47_gpu_phase04/expert_cache_failure_test.cu "$base"/{expert_cuda_cache.cu,gguf_reader.cpp} -o "$tmpdir/cache_failure"
sha256sum "$tmpdir/mla" "$tmpdir/moe" "$tmpdir/layer" "$tmpdir/layer2" "$tmpdir/cache" "$tmpdir/cache_failure"
"$tmpdir/mla" "$1"
"$tmpdir/moe" "$1"
"$tmpdir/layer" "$1" "$tmpdir/a.bin" "$tmpdir/cpu.bin"
"$tmpdir/layer" "$1" "$tmpdir/b.bin"
cmp "$tmpdir/a.bin" "$tmpdir/b.bin"
"$tmpdir/layer2" "$1" "$tmpdir/cpu.bin" "$tmpdir/a.bin" "$tmpdir/layer2.bin"
"$tmpdir/cache" "$1"
"$tmpdir/cache_failure" "$1"
