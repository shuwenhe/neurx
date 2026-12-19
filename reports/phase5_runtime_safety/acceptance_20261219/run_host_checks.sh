#!/usr/bin/env bash
set -u
cd "$(dirname "$0")/../../.."
out=$(mktemp -d "${TMPDIR:-/tmp}/neurx-host-checks.XXXXXXXX")
printf 'Evidence: %s\n' "$out"
git rev-parse HEAD > "$out/git-head.txt"
git status --short > "$out/git-status.txt"
sha256sum artifact/build/serving_native/neurx_serve > "$out/binary.sha256"
failed=0
for name in request_lifecycle resource_ledger request_scheduler session_health phase53_scheduler_health phase54_scheduler_shutdown phase52_isolation; do
  src="tests/inference_server/${name}_test.cpp"
  if g++ -std=c++17 -O1 -g -pthread "$src" -o "$out/$name" > "$out/$name.build.log" 2>&1 && "$out/$name" > "$out/$name.log" 2>&1; then
    printf '%s PASS\n' "$name"
  else
    printf '%s FAIL (see %s)\n' "$name" "$out"
    failed=1
  fi
done
if g++ -std=c++17 -g -fsanitize=address -fno-omit-frame-pointer -pthread tests/inference_server/phase54_scheduler_shutdown_test.cpp -o "$out/scheduler_asan" > "$out/asan-build.log" 2>&1 && "$out/scheduler_asan" > "$out/asan.log" 2>&1; then
  printf 'scheduler ASan PASS (host only)\n'
else
  printf 'scheduler ASan FAIL (see %s)\n' "$out"
  failed=1
fi
exit "$failed"
