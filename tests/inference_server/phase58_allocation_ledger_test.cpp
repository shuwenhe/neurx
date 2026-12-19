#define NEURX_TEST_LEGACY_LEDGER_APIS 1
#include "../../src/serving/native/resource_ledger.h"
#include <cassert>
#include <iostream>
int main() {
  CudaAllocationLedger ledger;
  using State = CudaAllocationLedger::State;
  auto id = ledger.register_allocation(0x1234, 11, 0, 64);
  assert(id != 0);
  assert(ledger.state(id) == State::REGISTERED);
  assert(!ledger.register_allocation(0x1234, 11, 0, 64));
  assert(!ledger.transfer(id, 12, 13));
  assert(ledger.transfer(id, 11, 13));
  assert(!ledger.begin_use(id, 11, 0));
  assert(ledger.begin_use(id, 13, 0));
  int frees=0;
  assert(!ledger.release(id, 13, [&]{ ++frees; return true; }));
  assert(frees == 0);
  assert(ledger.completion_pending(id, 13, 0x8888));
  assert(!ledger.transfer(id, 13, 14));
  assert(ledger.completed(id, 13));
  assert(ledger.release(id, 13, [&]{ ++frees; return true; }));
  assert(frees == 1 && !ledger.release(id, 13, [&]{ ++frees; return true; }));
  assert(!ledger.release(999, 13, [&]{ ++frees; return true; }));
  assert(ledger.outstanding(13) == 0);
  auto pending = ledger.register_allocation(0x2234, 13, 0, 8);
  assert(ledger.begin_use(pending, 13, 0));
  assert(ledger.completion_pending(pending, 13, 0x9999));
  assert(ledger.quarantine(pending, 13, "uncertain"));
  assert(!ledger.completed(pending, 13));
  assert(!ledger.release(pending, 13, [&]{ ++frees; return true; }));
  assert(ledger.outstanding(13) == 1 && frees == 1);
  std::cout << "PASS lifecycle ownership and fail-closed release\n";
}
