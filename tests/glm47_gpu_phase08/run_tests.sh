#!/usr/bin/env bash
set -euo pipefail
if [[ $# -ne 1 ]]; then echo "usage: $0 MODEL.gguf" >&2; exit 2; fi
root="$(cd "$(dirname "$0")/../.." && pwd)"; tmpdir="$(mktemp -d)"; trap 'rm -rf "$tmpdir"' EXIT; cd "$root"
base=src/runtime/model/glm47
flags=(-std=c++17 -O2 -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 -arch=sm_89 --fmad=false)
nvcc "${flags[@]}" -c tests/glm47_gpu_phase08/output_contract.cu -o "$tmpdir/contract.o"
nvcc "${flags[@]}" tests/glm47_gpu_phase08/output_head_real_test.cu "$base"/{output_head_gpu.cu,decoder_gpu.cu,expert_cuda_cache.cu,layer_cuda_component.cu,moe_cuda_component.cu,mla_attention_cuda.cu,quant_cuda.cu,gguf_reader.cpp,model_cpu.cpp,layer_mla.cpp,mla_cpu.cpp,moe_cpu.cpp,cpu_backend.cpp,q4k.cpp,tokenizer.cpp,sampling.cpp} -licui18n -licuuc -licudata -o "$tmpdir/output"
nvcc "${flags[@]}" -c tests/glm47_gpu_phase08/cache_contract.cu -o "$tmpdir/cache_contract.o"
nvcc "${flags[@]}" tests/glm47_gpu_phase08/cached_decode_real_test.cu "$base"/{output_head_gpu.cu,decoder_gpu.cu,expert_cuda_cache.cu,layer_cuda_component.cu,moe_cuda_component.cu,mla_attention_cuda.cu,quant_cuda.cu,gguf_reader.cpp,model_cpu.cpp,layer_mla.cpp,mla_cpu.cpp,moe_cpu.cpp,cpu_backend.cpp,q4k.cpp,tokenizer.cpp,sampling.cpp} -licui18n -licuuc -licudata -o "$tmpdir/cached"
nvcc "${flags[@]}" -DNEURX_TEST_FAILURE_INJECTION tests/glm47_gpu_phase08/cached_failure_test.cu "$base"/{decoder_gpu.cu,expert_cuda_cache.cu,layer_cuda_component.cu,moe_cuda_component.cu,mla_attention_cuda.cu,quant_cuda.cu,gguf_reader.cpp,model_cpu.cpp,layer_mla.cpp,mla_cpu.cpp,moe_cpu.cpp,cpu_backend.cpp,q4k.cpp} -o "$tmpdir/failure"
sha256sum "$tmpdir/output" "$tmpdir/cached" "$tmpdir/failure"
"$tmpdir/output" "$1"
"$tmpdir/cached" "$1"
"$tmpdir/failure" "$1"
if [[ "${NEURX_COMPUTE_SANITIZER:-0}" == 1 ]]; then
 mkdir "$tmpdir/sanitizer"; cp "$(command -v compute-sanitizer)" "$tmpdir/sanitizer/compute-sanitizer"
 ln -s /usr/lib/nvidia-cuda-toolkit/compute-sanitizer "$tmpdir/sanitizer/target"
 for library in /usr/lib/nvidia-cuda-toolkit/compute-sanitizer/*.so; do ln -s "$library" "$tmpdir/sanitizer/"; done
 ln -s "$(command -v TreeLauncherSubreaper)" "$tmpdir/sanitizer/TreeLauncherSubreaper"
 "$tmpdir/sanitizer/compute-sanitizer" --tool memcheck --error-exitcode=99 "$tmpdir/output" "$1"
 "$tmpdir/sanitizer/compute-sanitizer" --tool memcheck --error-exitcode=99 "$tmpdir/cached" "$1"
fi
