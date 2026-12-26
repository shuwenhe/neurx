#!/usr/bin/env bash
set -euo pipefail
binary=${1:?usage: cli_test.sh BINARY}
check_invalid() {
  local output status
  set +e
  output=$("$binary" "$@" 2>&1)
  status=$?
  set -e
  if [[ $status -ne 2 ]]; then printf 'expected exit 2, got %s: %s\n' "$status" "$output" >&2; exit 1; fi
}
check_invalid
check_invalid model prompt 0
check_invalid model prompt -1
check_invalid model prompt 12x
check_invalid model prompt 2049
check_invalid model prompt 1 extra extra
printf 'PASS GPU CLI argument validation\n'
