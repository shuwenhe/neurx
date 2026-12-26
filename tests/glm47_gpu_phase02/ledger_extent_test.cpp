#include "../../src/serving/native/resource_ledger.h"
#include <cassert>
#include <iostream>
int main(){CudaAllocationLedger ledger;auto id=ledger.register_allocation(0x1000,0x2000,1,2304,true);assert(id);assert(ledger.allocation_covers(id,0x2000,0x1000,1,2304));assert(!ledger.allocation_covers(id,0x2000,0x1000,1,2305));assert(!ledger.allocation_covers(id,0x2001,0x1000,1,1));assert(!ledger.allocation_covers(id,0x2000,0x1001,1,1));assert(!ledger.allocation_covers(id,0x2000,0x1000,0,1));assert(!ledger.allocation_covers(id,0x2000,0x1000,1,0));assert(ledger.quarantine(id,0x2000,"test"));assert(!ledger.allocation_covers(id,0x2000,0x1000,1,1));std::cout<<"PASS ledger extent, identity, device and quarantine checks\n";}
