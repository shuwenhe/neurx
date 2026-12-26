#!/usr/bin/env bash
set -euo pipefail
if [[ $# -lt 1 || $# -gt 2 ]]; then echo "usage: $0 MODEL.gguf [LAYERS]" >&2; exit 2; fi
root="$(cd "$(dirname "$0")/../.." && pwd)"
tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT
cd "$root"
base=src/runtime/model/glm47
flags=(-std=c++17 -O2 -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 -arch=sm_89 --fmad=false)
nvcc "${flags[@]}" tests/glm47_gpu_phase07/dense_contract.cu "$base"/{layer_cuda_component.cu,quant_cuda.cu} -o "$tmpdir/contract"
nvcc "${flags[@]}" -c tests/glm47_gpu_phase07/decoder_api_contract.cu -o "$tmpdir/api_contract.o"
nvcc "${flags[@]}" tests/glm47_gpu_phase07/decoder_gpu_test.cu "$base"/{decoder_gpu.cu,expert_cuda_cache.cu,layer_cuda_component.cu,moe_cuda_component.cu,mla_attention_cuda.cu,quant_cuda.cu,gguf_reader.cpp,model_cpu.cpp,layer_mla.cpp,mla_cpu.cpp,moe_cpu.cpp,cpu_backend.cpp,q4k.cpp} -o "$tmpdir/decoder"
sha256sum "$tmpdir/contract" "$tmpdir/decoder"
"$tmpdir/contract"
"$tmpdir/decoder" "$1" "${2:-4}"
if [[ "${NEURX_COMPUTE_SANITIZER:-0}" == 1 ]]; then
 mkdir "$tmpdir/sanitizer"
 cp "$(command -v compute-sanitizer)" "$tmpdir/sanitizer/compute-sanitizer"
 ln -s /usr/lib/nvidia-cuda-toolkit/compute-sanitizer "$tmpdir/sanitizer/target"
 for library in /usr/lib/nvidia-cuda-toolkit/compute-sanitizer/*.so; do ln -s "$library" "$tmpdir/sanitizer/"; done
 ln -s "$(command -v TreeLauncherSubreaper)" "$tmpdir/sanitizer/TreeLauncherSubreaper"
 "$tmpdir/sanitizer/compute-sanitizer" --tool memcheck --error-exitcode=99 "$tmpdir/decoder" "$1" "${2:-4}"
fi
