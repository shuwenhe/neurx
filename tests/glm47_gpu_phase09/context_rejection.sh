#!/usr/bin/env bash
set -euo pipefail
if [[ $# != 2 ]]; then echo "usage: $0 CLI MODEL" >&2; exit 2; fi
set +e
output=$("$1" "$2" Hi 2048 2>&1)
status=$?
set -e
if [[ $status -ne 1 || $output != *'GPU context capacity exceeded'* ]]; then printf 'unexpected result (exit %s): %s\n' "$status" "$output" >&2; exit 1; fi
printf 'PASS combined context overflow rejected\n'
