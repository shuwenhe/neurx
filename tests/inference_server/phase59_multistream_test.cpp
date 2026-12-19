#define NEURX_TEST_LEGACY_LEDGER_APIS 1
#include "../../src/serving/native/resource_ledger.h"
#include <cassert>
#include <iostream>
#include <thread>
int main() {
  CudaAllocationLedger l;
  auto id=l.register_allocation(0x1000,77,0,64);
  assert(id && l.begin_use(id,77,11));
  assert(l.add_consumer(id,77,22));
  assert(!l.add_consumer(id,77,22));
  assert(l.record_consumer_event(id,77,11,101));
  assert(!l.seal_consumers(id,77));
  assert(l.record_consumer_event(id,77,22,102));
  assert(l.seal_consumers(id,77));
  assert(!l.add_consumer(id,77,33));
  assert(!l.completed(id,77));
  assert(l.consumer_completed(id,77,11,101));
  int freed=0;
  assert(!l.release(id,77,[&]{++freed;return true;}));
  assert(l.consumer_completed(id,77,22,102));
  assert(l.release(id,77,[&]{++freed;return true;}));
  assert(freed==1);
  auto failed=l.register_allocation(0x2000,77,0,64);
  assert(l.begin_use(failed,77,11) && l.add_consumer(failed,77,22));
  assert(l.record_consumer_event(failed,77,11,201));
  assert(l.record_consumer_event(failed,77,22,202) && l.seal_consumers(failed,77));
  assert(l.quarantine(failed,77,"one dependency failed"));
  assert(!l.consumer_completed(failed,77,11,201));
  assert(!l.release(failed,77,[&]{++freed;return true;}));
  assert(freed==1 && l.outstanding(77)==1);
  auto concurrent=l.register_allocation(0x3000,77,0,64);
  assert(l.begin_use(concurrent,77,11) && l.add_consumer(concurrent,77,22));
  assert(l.record_consumer_event(concurrent,77,11,301) && l.record_consumer_event(concurrent,77,22,302));
  assert(l.seal_consumers(concurrent,77));
  bool a=false,b=false;
  std::thread t1([&]{a=l.consumer_completed(concurrent,77,11,301);});
  std::thread t2([&]{b=l.consumer_completed(concurrent,77,22,302);});
  t1.join();t2.join();
  assert(a && b && l.release(concurrent,77,[&]{++freed;return true;}));
  std::cout << "PASS all consumer events gate release; quarantine blocks reclamation\n";
}
