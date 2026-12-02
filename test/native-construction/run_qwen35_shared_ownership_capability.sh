#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
compiler=${S_COMPILER:-/app/shuwen/s/bin/s}
tmp=$(mktemp -d "${TMPDIR:-/tmp}/neurx-qwen35-owner.XXXXXX")
trap 'rm -f "$tmp/main.s" "$tmp/test"; rmdir "$tmp"' EXIT HUP INT TERM
cp "$root/test/native-construction/qwen35_shared_ownership_capability_test.s" "$tmp/main.s"
cd "$tmp"
"$compiler" build main.s -o "$tmp/test"
"$tmp/test"
printf '%s\n' 'PASS shared ownership capability'
