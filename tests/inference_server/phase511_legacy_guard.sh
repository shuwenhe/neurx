#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
out=$(mktemp -d "${TMPDIR:-/tmp}/neurx-phase511-legacy.XXXXXXXX")
for method in begin_use begin_use_checked add_consumer record_consumer_event seal_consumers consumer_completed completion_pending completed; do
  printf '#include "src/serving/native/resource_ledger.h"\nint main(){ auto p=&CudaAllocationLedger::%s; (void)p; }\n' "$method" > "$out/$method.cpp"
  if g++ -std=c++17 -DNEURX_PRODUCTION_LEDGER_ENFORCEMENT -I. -c "$out/$method.cpp" -o "$out/$method.o" > "$out/$method.log" 2>&1; then
    printf 'FAIL production legacy API %s compiled\n' "$method"; exit 1
  fi
  if ! rg -q 'is not a member of|has no member named' "$out/$method.log"; then
    printf 'FAIL unexpected compiler error for %s\n' "$method"; cat "$out/$method.log"; exit 1
  fi
  printf 'PASS production legacy API %s unavailable\n' "$method"
done
for method in acquire_lease attach_lease_event finish_lease; do
  printf '#include "src/serving/native/resource_ledger.h"\nint main(){ auto p=&CudaAllocationLedger::%s; (void)p; }\n' "$method" > "$out/$method.cpp"
  if g++ -std=c++17 -DNEURX_PRODUCTION_LEDGER_ENFORCEMENT -I. -c "$out/$method.cpp" -o "$out/$method.o" > "$out/$method.log" 2>&1; then
    printf 'FAIL private lease API %s compiled\n' "$method"; exit 1
  fi
  if ! rg -q 'private within this context' "$out/$method.log"; then
    printf 'FAIL unexpected compiler error for %s\n' "$method"; cat "$out/$method.log"; exit 1
  fi
  printf 'PASS internal lease API %s is private\n' "$method"
done
