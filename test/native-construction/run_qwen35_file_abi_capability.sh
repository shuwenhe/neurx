#!/bin/sh
set -u
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
compiler=${S_COMPILER:-/app/shuwen/s/bin/s}
tmp=$(mktemp -d "${TMPDIR:-/tmp}/neurx-qwen35-fileabi.XXXXXX") || exit 1
trap 'rm -f "$tmp/main.s" "$tmp/test"; rmdir "$tmp"' EXIT HUP INT TERM
status=0
for probe in file_abi syscall; do
    cp "$root/test/native-construction/qwen35_${probe}_capability_test.s" "$tmp/main.s" || exit 1
    printf '%s\n' "Checking $probe (compiler error indicates BLOCKED):"
    (cd "$tmp" && "$compiler" build main.s -o test) || status=1
done
exit "$status"
