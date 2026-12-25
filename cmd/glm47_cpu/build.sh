#!/usr/bin/env bash
set -euo pipefail
if [[ $# -ne 1 ]]; then printf 'usage: %s NEW_OUTPUT_PATH\n' "$0" >&2; exit 2; fi
if [[ -e "$1" ]]; then printf 'output already exists: %s\n' "$1" >&2; exit 1; fi
root="$(cd "$(dirname "$0")/../.." && pwd)"
g++ -std=c++17 -O2 -Wall -Wextra -Werror "$root/cmd/glm47_cpu/main.cpp" \
 "$root/src/runtime/model/glm47/generation.cpp" "$root/src/runtime/model/glm47/sampling.cpp" \
 "$root/src/runtime/model/glm47/chat_template.cpp" "$root/src/runtime/model/glm47/tokenizer.cpp" \
 "$root/src/runtime/model/glm47/model_cpu.cpp" "$root/src/runtime/model/glm47/gguf_reader.cpp" \
 "$root/src/runtime/model/glm47/layer_mla.cpp" "$root/src/runtime/model/glm47/mla_cpu.cpp" \
 "$root/src/runtime/model/glm47/moe_cpu.cpp" "$root/src/runtime/model/glm47/cpu_backend.cpp" \
 "$root/src/runtime/model/glm47/q4k.cpp" -licui18n -licuuc -lcrypto -o "$1"
