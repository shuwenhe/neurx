#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
out=$(mktemp -d "${TMPDIR:-/tmp}/neurx-next-legacy.XXXXXXXX")
for method in begin_use begin_use_checked add_consumer record_consumer_event seal_consumers consumer_completed completion_pending completed; do
  printf '#include "src/serving/native/resource_ledger.h"\nint main(){ auto p=&CudaAllocationLedger::%s; (void)p; }\n' "$method" > "$out/test.cpp"
  if g++ -std=c++17 -I. -c "$out/test.cpp" -o "$out/test.o" > "$out/compiler.log" 2>&1; then
    printf 'FAIL default build exposes %s\n' "$method"; exit 1
  fi
  if ! rg -q 'is not a member of|has no member named' "$out/compiler.log"; then cat "$out/compiler.log"; exit 1; fi
  printf 'PASS default build excludes %s\n' "$method"
done
printf '#include "src/serving/native/resource_ledger.h"\n' > "$out/conflict.cpp"
if g++ -std=c++17 -I. -DNEURX_TEST_LEGACY_LEDGER_APIS -DNEURX_PRODUCTION_LEDGER_ENFORCEMENT -c "$out/conflict.cpp" -o "$out/conflict.o" > "$out/conflict.log" 2>&1; then
  printf 'FAIL test compatibility enabled in production mode\n'; exit 1
fi
rg -q 'Legacy ledger APIs cannot be enabled in production mode' "$out/conflict.log"
printf 'PASS production and test compatibility flags conflict\n'
cat > "$out/raw.cu" <<'SRC'
#include "backend/platform/cuda/cuda_resource_use.cuh"
struct F { void operator()(void*, cudaStream_t) const {} };
void f(CudaResourceUse& use) { use.submit(F{}); }
SRC
if nvcc -std=c++17 -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 -I. -c "$out/raw.cu" -o "$out/raw.o" > "$out/raw.log" 2>&1; then
  printf 'FAIL default build exposes raw submit\n'; exit 1
fi
if ! rg -q 'has no member|no member named' "$out/raw.log"; then cat "$out/raw.log"; exit 1; fi
printf 'PASS default build excludes raw submit\n'
