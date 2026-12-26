#!/usr/bin/env bash
set -euo pipefail
if [[ $# -ne 1 ]]; then echo "usage: $0 MODEL.gguf" >&2; exit 2; fi
root="$(cd "$(dirname "$0")/../.." && pwd)"
tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT
cd "$root"
base=src/runtime/model/glm47
nvcc -std=c++17 -O2 -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 -arch=sm_89 --fmad=false tests/glm47_gpu_phase05/two_layer_real_test.cu "$base"/{layer_cuda_component.cu,moe_cuda_component.cu,mla_attention_cuda.cu,quant_cuda.cu,gguf_reader.cpp,layer_mla.cpp,mla_cpu.cpp,moe_cpu.cpp,cpu_backend.cpp,q4k.cpp} -o "$tmpdir/two_layer"
nvcc -std=c++17 -O2 -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 -arch=sm_89 --fmad=false tests/glm47_gpu_phase05/cache_layer_real_test.cu "$base"/{expert_cuda_cache.cu,layer_cuda_component.cu,moe_cuda_component.cu,mla_attention_cuda.cu,quant_cuda.cu,gguf_reader.cpp,layer_mla.cpp,mla_cpu.cpp,moe_cpu.cpp,cpu_backend.cpp,q4k.cpp} -o "$tmpdir/cache_layer"
nvcc -std=c++17 -O2 -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 -arch=sm_89 --fmad=false tests/glm47_gpu_phase05/cache_group_failure_test.cu "$base"/{expert_cuda_cache.cu,gguf_reader.cpp} -o "$tmpdir/cache_failure"
nvcc -std=c++17 -O2 -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 -arch=sm_89 --fmad=false tests/glm47_gpu_phase05/cache_concurrent_test.cu "$base"/{expert_cuda_cache.cu,gguf_reader.cpp} -o "$tmpdir/cache_concurrent"
sha256sum "$tmpdir/two_layer" "$tmpdir/cache_layer" "$tmpdir/cache_failure" "$tmpdir/cache_concurrent"
"$tmpdir/two_layer" "$1"
"$tmpdir/cache_layer" "$1"
"$tmpdir/cache_failure" "$1"
"$tmpdir/cache_concurrent" "$1"
if [[ "${NEURX_COMPUTE_SANITIZER:-0}" == 1 ]]; then
  mkdir "$tmpdir/sanitizer"
  cp "$(command -v compute-sanitizer)" "$tmpdir/sanitizer/compute-sanitizer"
  ln -s /usr/lib/nvidia-cuda-toolkit/compute-sanitizer "$tmpdir/sanitizer/target"
  for library in /usr/lib/nvidia-cuda-toolkit/compute-sanitizer/*.so; do ln -s "$library" "$tmpdir/sanitizer/"; done
  ln -s "$(command -v TreeLauncherSubreaper)" "$tmpdir/sanitizer/TreeLauncherSubreaper"
  "$tmpdir/sanitizer/compute-sanitizer" --tool memcheck --error-exitcode=99 "$tmpdir/two_layer" "$1"
  "$tmpdir/sanitizer/compute-sanitizer" --tool memcheck --error-exitcode=99 "$tmpdir/cache_layer" "$1"
fi
