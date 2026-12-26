#!/usr/bin/env bash
set -euo pipefail
if [[ $# != 1 ]]; then echo "usage: $0 CLI" >&2; exit 2; fi
cli=$1
test_error() {
 local expected=$1 status output; shift
 set +e; output=$("$cli" "$@" 2>&1); status=$?; set -e
 if [[ $status -ne $expected || -z $output ]]; then printf 'unexpected error status %s: %s\n' "$status" "$output" >&2; exit 1; fi
}
test_error 2
test_error 2 x y 0
test_error 2 x y -1
test_error 2 x y 2049
test_error 2 x y 1x
test_error 2 x y 1 a b
test_error 1 /nonexistent/neurx_model.gguf hello 1
printf 'PASS CLI rejects invalid arguments and missing model\n'
