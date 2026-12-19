#define NEURX_TEST_LEGACY_LEDGER_APIS 1
#include "../../src/serving/native/resource_ledger.h"
#include <atomic>
#include <cassert>
#include <iostream>
#include <thread>
int main(){
  for(int i=0;i<1000;++i){
    CudaAllocationLedger l;
    auto id=l.register_allocation(0x1000,7,0,4);
    assert(id && l.begin_use_checked(id,7,0,0x1000,0));
    assert(l.completion_pending(id,7,9) && l.completed(id,7));
    std::atomic<bool> go{false}; bool acquired=false,freed=false; int calls=0;
    std::thread a([&]{while(!go.load()){} acquired=l.begin_use_checked(id,7,0,0x1000,0);});
    std::thread b([&]{while(!go.load()){} freed=l.release(id,7,[&]{++calls;return true;});});
    go=true; a.join();b.join();
    assert(acquired!=freed && calls==(freed?1:0));
  }
  std::cout<<"PASS 1000 ledger acquire-versus-release races\n";
}
