// Phase 5.14.4.10 — DeltaNet allocation ownership test
// Verifies: all 24 allocations registered, initialization leases, forward consumer leases,
// quarantine on failure-injection, and clean release on destructor.
#include "../../backend/platform/cuda/hybrid_deltanet_cuda.h"
#include "../../backend/platform/cuda/attention_cancellation.h"
#include "../../src/serving/native/resource_ledger.h"
#include <iostream>
#include <memory>
#include <vector>
using namespace neurx::cuda::hybrid;
namespace neurx::cuda::hybrid {
uintptr_t neurx_test_last_deltanet_ledger_owner();
void* neurx_test_last_deltanet_allocation(int);
int neurx_test_deltanet_allocation_count();
}
static DeltaConfig small_config() {
  DeltaConfig c{};
  c.hidden=4;c.key_heads=1;c.value_heads=1;c.key_dim=4;c.value_dim=4;
  c.conv_kernel=2;c.context=16;c.max_chunk=4;c.epsilon=1e-5;
  return c;
}
static DeltaWeights small_weights(const DeltaConfig& c) {
  DeltaWeights w;
  uint64_t kw=c.key_heads*c.key_dim,vw=c.value_heads*c.value_dim,raw=2*kw+vw;
  w.qkv.assign(raw*c.hidden,.1f);w.z.assign(vw*c.hidden,.1f);
  w.a.assign(c.value_heads*c.hidden,.1f);w.b.assign(c.value_heads*c.hidden,.1f);
  w.conv.assign(raw*c.conv_kernel,.1f);w.alog.assign(c.value_heads,0.f);
  w.dt.assign(c.value_heads,.1f);w.norm.assign(c.value_dim,1.f);
  w.out.assign(c.hidden*vw,.1f);
  return w;
}
int main() {
  const auto c=small_config();
  const auto w=small_weights(c);
  auto session=std::make_unique<DeltaNetSession>(c,w,512ULL<<20,32ULL<<20);
  auto owner=neurx_test_last_deltanet_ledger_owner();
  int alloc_count=neurx_test_deltanet_allocation_count();
  if(alloc_count<24){std::cerr<<"FAIL expected >=24 allocations, got "<<alloc_count<<'\n';return 1;}
  auto& ledger=cuda_allocation_ledger();
  if(ledger.outstanding(owner)<24){std::cerr<<"FAIL outstanding<24\n";return 2;}
  for(int i=0;i<alloc_count;++i){
    auto p=neurx_test_last_deltanet_allocation(i);
    if(!p){std::cerr<<"FAIL null allocation "<<i<<'\n';return 3;}
    auto id=ledger.last_for_address(reinterpret_cast<uintptr_t>(p));
    if(!id||ledger.state(id)!=CudaAllocationLedger::State::COMPLETED){
      std::cerr<<"FAIL allocation "<<i<<" not in COMPLETED state\n";return 4;
    }
  }
  // Missing-scope rejection must not quarantine allocations.
  bool denied=false;
  try{session->forward({.1f,.1f,.1f,.1f},0);}
  catch(const std::logic_error&){denied=true;}
  if(!denied){std::cerr<<"FAIL missing scope not rejected\n";return 5;}
  for(int i=0;i<alloc_count;++i){
    auto p=neurx_test_last_deltanet_allocation(i);
    auto id=ledger.last_for_address(reinterpret_cast<uintptr_t>(p));
    if(ledger.state(id)!=CudaAllocationLedger::State::COMPLETED){
      std::cerr<<"FAIL allocation "<<i<<" quarantined after scope rejection\n";return 6;
    }
  }
  // Reset after rejection succeeds (no quarantine).
  session->reset();
  // Authorized forward creates consumer leases.
  auto check_fn=[]{};auto auth_fn=[]{};
  {ScopedAttentionCancellation scope(check_fn,auth_fn);
    auto result=session->forward({.1f,.1f,.1f,.1f},0);
    if(result.output.size()!=4){std::cerr<<"FAIL forward output size\n";return 7;}
  }
  for(int i=0;i<alloc_count;++i){
    auto p=neurx_test_last_deltanet_allocation(i);
    auto id=ledger.last_for_address(reinterpret_cast<uintptr_t>(p));
    if(ledger.state(id)!=CudaAllocationLedger::State::COMPLETED||ledger.lease_count(id)<2){
      std::cerr<<"FAIL allocation "<<i<<" missing post-forward consumer lease\n";return 8;
    }
  }
  // Failure-injection: event-record failure quarantines all forward allocations.
  setenv("NEURX_TEST_GROUP_RECORD_FAILURE","1",1);
  bool caught=false;
  {ScopedAttentionCancellation scope(check_fn,auth_fn);
    try{session->forward({.1f,.1f,.1f,.1f},1);}catch(...){caught=true;}
  }
  unsetenv("NEURX_TEST_GROUP_RECORD_FAILURE");
  if(!caught){std::cerr<<"FAIL injection did not throw\n";return 9;}
  // After injection failure, reset must be rejected (quarantined allocations).
  bool reset_denied=false;
  try{session->reset();}catch(...){reset_denied=true;}
  if(!reset_denied){std::cerr<<"FAIL reset accepted quarantined deltanet\n";return 10;}
  // Destructor must quarantine (not raw cudaFree) since allocations are quarantined.
  session.reset();
  for(int i=0;i<alloc_count;++i){
    auto p=neurx_test_last_deltanet_allocation(i);
    auto id=ledger.last_for_address(reinterpret_cast<uintptr_t>(p));
    if(ledger.state(id)!=CudaAllocationLedger::State::QUARANTINED){
      std::cerr<<"FAIL allocation "<<i<<" not QUARANTINED after quarantined destruction\n";return 11;
    }
  }
  std::cout<<"PASS deltanet session allocations registered, consumers tracked, quarantine retained\n";
  // Clean session: forward then release.
  auto s2=std::make_unique<DeltaNetSession>(c,w,512ULL<<20,32ULL<<20);
  int s2_count=neurx_test_deltanet_allocation_count();
  // Capture s2's allocation IDs before destroying.
  std::vector<CudaAllocationLedger::Id> s2_ids;
  for(int i=0;i<s2_count;++i){
    auto p=neurx_test_last_deltanet_allocation(i);
    if(p) s2_ids.push_back(ledger.last_for_address(reinterpret_cast<uintptr_t>(p)));
  }
  {ScopedAttentionCancellation scope(check_fn,auth_fn);
    auto r=s2->forward({.1f,.1f,.1f,.1f},0);
    if(r.output.size()!=4){std::cerr<<"FAIL s2 forward\n";return 12;}
  }
  s2.reset();
  int not_released=0;
  for(auto id:s2_ids) if(id && ledger.state(id)!=CudaAllocationLedger::State::RELEASED) ++not_released;
  if(not_released){std::cerr<<"FAIL "<<not_released<<" s2 allocations not released after destruction\n";return 13;}
  std::cout<<"PASS deltanet clean session released all allocations on destruction\n";
}
