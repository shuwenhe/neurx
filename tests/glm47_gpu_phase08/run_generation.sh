#!/usr/bin/env bash
set -euo pipefail
if [[ $# -lt 1 || $# -gt 2 ]]; then echo "usage: $0 MODEL.gguf [32|64]" >&2; exit 2; fi
root="$(cd "$(dirname "$0")/../.." && pwd)"; tmpdir="$(mktemp -d)"; trap 'rm -rf "$tmpdir"' EXIT; cd "$root"
base=src/runtime/model/glm47
nvcc -std=c++17 -O2 -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 -arch=sm_89 --fmad=false tests/glm47_gpu_phase08/generation_real_test.cu "$base"/{generation_gpu.cu,output_head_gpu.cu,decoder_gpu.cu,expert_cuda_cache.cu,layer_cuda_component.cu,moe_cuda_component.cu,mla_attention_cuda.cu,quant_cuda.cu,gguf_reader.cpp,model_cpu.cpp,layer_mla.cpp,mla_cpu.cpp,moe_cpu.cpp,cpu_backend.cpp,q4k.cpp,tokenizer.cpp,chat_template.cpp,sampling.cpp} -licui18n -licuuc -licudata -o "$tmpdir/generation"
sha256sum "$tmpdir/generation"
/usr/bin/time -f 'elapsed_s=%e peak_rss_kib=%M exit=%x' "$tmpdir/generation" "$1" "${2:-64}"
