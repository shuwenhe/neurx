#!/usr/bin/env bash
set -euo pipefail
if [[ $# -ne 1 ]]; then printf 'usage: %s NEW_OUTPUT_PATH\n' "$0" >&2; exit 2; fi
if [[ -e "$1" ]]; then printf 'output already exists: %s\n' "$1" >&2; exit 1; fi
root="$(cd "$(dirname "$0")/../.." && pwd)"
tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT
cc -O2 -std=c11 -D_POSIX_C_SOURCE=200809L -Wall -Wextra -Werror -c "$root/src/serving/native/serving_socket.c" -o "$tmpdir/socket.o"
g++ -std=c++17 -O2 -Wall -Wextra -Werror -Wno-unused-parameter -Wno-unused-function -DNEURX_GLM47_CPU \
 "$root/src/serving/native/openai_gateway.cpp" \
 "$root/src/runtime/model/glm47/"{generation,sampling,chat_template,tokenizer,model_cpu,gguf_reader,layer_mla,mla_cpu,moe_cpu,cpu_backend,q4k}.cpp \
 "$tmpdir/socket.o" -licui18n -licuuc -lcrypto -pthread -o "$1"
