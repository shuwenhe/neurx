#!/usr/bin/env bash
set -euo pipefail
root=$(CDPATH= cd -- "$(dirname -- "$0")/../../.." && pwd)
sroot=/app/shuwen/s
compiler=${S_COMPILER:?Set S_COMPILER to the native compiler under test}
[ -x "$compiler" ] || { echo 'Compiler not executable' >&2; exit 2; }
[ "$(git -C "$root" branch --show-current)" = main ] || { echo 'NeurX branch is not main' >&2; exit 2; }
[ "$(git -C "$sroot" branch --show-current)" = main ] || { echo 'S branch is not main' >&2; exit 2; }
out=$(mktemp -d "$root/artifact/build/native_s_cuda_bridge/phase_a2_accept_XXXXXX")
exec python3 "$root/test/native-s-cuda-bridge/bootstrap-recovery/accept_phase_a.py" "$compiler" "$out"
