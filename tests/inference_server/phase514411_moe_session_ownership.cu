// Phase 5.14.4.11 — MoESession allocation ownership test.
// Verifies: static + conditional + cache allocations registered; initialization leases;
// forward consumer leases; authorization enforcement; quarantine on failure; clean release.
#include "../../backend/platform/cuda/hybrid_moe_bf16.h"
#include "../../backend/platform/cuda/attention_cancellation.h"
#include "../../src/serving/native/resource_ledger.h"
#include <cstdlib>
#include <iostream>
#include <memory>
#include <vector>
using namespace neurx::cuda::hybrid;
namespace neurx::cuda::hybrid {
uintptr_t neurx_test_last_moe_session_ledger_owner();
void* neurx_test_last_moe_session_allocation(int);
int neurx_test_moe_session_allocation_count();
}
static MoEConfig moe_config() {
  MoEConfig c{};
  c.hidden=4;c.experts=4;c.top_k=2;c.intermediate=4;c.shared_intermediate=4;
  c.round_intermediates=true;c.max_tokens=2;c.immutable_experts=true;
  return c;
}
static MoEWeights moe_weights(const MoEConfig& c) {
  MoEWeights w;
  w.router.assign(size_t(c.experts)*c.hidden,.1f);
  w.shared_gate.assign(c.hidden,.1f);
  w.shared_gate_proj.assign(size_t(c.shared_intermediate)*c.hidden,.1f);
  w.shared_up_proj.assign(size_t(c.shared_intermediate)*c.hidden,.1f);
  w.shared_down_proj.assign(size_t(c.hidden)*c.shared_intermediate,.1f);
  return w;
}
static ExpertWeights expert(const MoEConfig& c) {
  ExpertWeights w;
  w.gate_up_bits.assign(size_t(2*c.intermediate)*c.hidden,0x3f80);
  w.down_bits.assign(size_t(c.hidden)*c.intermediate,0x3f80);
  return w;
}
int main() {
  const auto c=moe_config();
  const auto w=moe_weights(c);
  auto session=std::make_unique<MoESession>(c,w,512ULL<<20,32ULL<<20);
  auto owner=neurx_test_last_moe_session_ledger_owner();
  int alloc_count=neurx_test_moe_session_allocation_count();
  // Expected: 10 always + 8 (max_tokens>0) = 18 static allocations (no cache)
  if(alloc_count<18){std::cerr<<"FAIL expected >=18 static allocations, got "<<alloc_count<<'\n';return 1;}
  auto& ledger=cuda_allocation_ledger();
  if(ledger.outstanding(owner)<18){std::cerr<<"FAIL outstanding<18\n";return 2;}
  for(int i=0;i<alloc_count;++i){
    auto p=neurx_test_last_moe_session_allocation(i);
    if(!p){std::cerr<<"FAIL null MoE allocation "<<i<<'\n';return 3;}
    auto id=ledger.last_for_address(reinterpret_cast<uintptr_t>(p));
    if(!id||ledger.state(id)!=CudaAllocationLedger::State::COMPLETED){
      std::cerr<<"FAIL MoE allocation "<<i<<" not in COMPLETED state\n";return 4;
    }
  }
  // Missing-scope rejection must not quarantine allocations.
  bool denied=false;
  try{
    std::function<ExpertWeights(int32_t)> loader=[&](int32_t){return expert(c);};
    session->forward({.1f,.1f,.1f,.1f},loader);
  }catch(const std::logic_error&){denied=true;}
  if(!denied){std::cerr<<"FAIL missing scope not rejected\n";return 5;}
  for(int i=0;i<alloc_count;++i){
    auto p=neurx_test_last_moe_session_allocation(i);
    auto id=ledger.last_for_address(reinterpret_cast<uintptr_t>(p));
    if(ledger.state(id)!=CudaAllocationLedger::State::COMPLETED){
      std::cerr<<"FAIL allocation "<<i<<" quarantined after scope rejection\n";return 6;
    }
  }
  // Authorized forward creates consumer leases.
  auto check_fn=[]{};auto auth_fn=[]{};
  {ScopedAttentionCancellation scope(check_fn,auth_fn);
    std::function<ExpertWeights(int32_t)> loader=[&](int32_t){return expert(c);};
    auto result=session->forward({.1f,.1f,.1f,.1f},loader);
    if(result.output.size()!=4){std::cerr<<"FAIL forward output size\n";return 7;}
  }
  for(int i=0;i<alloc_count;++i){
    auto p=neurx_test_last_moe_session_allocation(i);
    auto id=ledger.last_for_address(reinterpret_cast<uintptr_t>(p));
    if(ledger.state(id)!=CudaAllocationLedger::State::COMPLETED||ledger.lease_count(id)<2){
      std::cerr<<"FAIL MoE allocation "<<i<<" missing post-forward consumer lease\n";return 8;
    }
  }
  // Failure injection: event-record failure quarantines all forward allocations.
  setenv("NEURX_TEST_GROUP_RECORD_FAILURE","1",1);
  bool caught=false;
  {ScopedAttentionCancellation scope(check_fn,auth_fn);
    std::function<ExpertWeights(int32_t)> loader=[&](int32_t){return expert(c);};
    try{session->forward({.1f,.1f,.1f,.1f},loader);}catch(...){caught=true;}
  }
  unsetenv("NEURX_TEST_GROUP_RECORD_FAILURE");
  if(!caught){std::cerr<<"FAIL injection did not throw\n";return 9;}
  int quarantined=0;
  std::vector<bool> was_quarantined(alloc_count,false);
  for(int i=0;i<alloc_count;++i){
    auto p=neurx_test_last_moe_session_allocation(i);
    auto id=ledger.last_for_address(reinterpret_cast<uintptr_t>(p));
    was_quarantined[i]=(ledger.state(id)==CudaAllocationLedger::State::QUARANTINED);
    if(was_quarantined[i]) ++quarantined;
  }
  if(!quarantined){std::cerr<<"FAIL no allocations quarantined after injection\n";return 10;}
  // Quarantine rejects subsequent forward.
  bool forward_denied=false;
  try{
    ScopedAttentionCancellation scope(check_fn,auth_fn);
    std::function<ExpertWeights(int32_t)> loader=[&](int32_t){return expert(c);};
    session->forward({.1f,.1f,.1f,.1f},loader);
  }catch(...){forward_denied=true;}
  if(!forward_denied){std::cerr<<"FAIL quarantined session accepted forward\n";return 11;}
  // Destruction must retain quarantined allocations (not release them).
  std::vector<CudaAllocationLedger::Id> ids(alloc_count);
  for(int i=0;i<alloc_count;++i){
    auto p=neurx_test_last_moe_session_allocation(i);
    ids[i]=ledger.last_for_address(reinterpret_cast<uintptr_t>(p));
  }
  session.reset();
  for(int i=0;i<alloc_count;++i){
    if(was_quarantined[i]&&ledger.state(ids[i])!=CudaAllocationLedger::State::QUARANTINED){
      std::cerr<<"FAIL quarantined allocation "<<i<<" not retained after destruction\n";return 12;
    }
  }
  std::cout<<"PASS MoE session allocations registered, consumers tracked, quarantine retained\n";
  // Expert cache: verify cache allocation is registered.
  MoEConfig cc=moe_config();
  cc.decode_cache_entries=2;
  auto s2=std::make_unique<MoESession>(cc,w,512ULL<<20,32ULL<<20);
  int s2_count=neurx_test_moe_session_allocation_count();
  if(s2_count<=alloc_count){std::cerr<<"FAIL cache allocation not added to alloc_list\n";return 13;}
  for(int i=0;i<s2_count;++i){
    auto p=neurx_test_last_moe_session_allocation(i);
    if(!p)continue;
    auto id=ledger.last_for_address(reinterpret_cast<uintptr_t>(p));
    if(!id||ledger.state(id)!=CudaAllocationLedger::State::COMPLETED){
      std::cerr<<"FAIL s2 allocation "<<i<<" not COMPLETED\n";return 14;
    }
  }
  // Run a forward with cache.
  {ScopedAttentionCancellation scope(check_fn,auth_fn);
    std::function<ExpertWeights(int32_t)> loader=[&](int32_t){return expert(cc);};
    auto result=s2->forward({.1f,.1f,.1f,.1f},loader);
    if(result.output.size()!=4){std::cerr<<"FAIL s2 forward\n";return 15;}
  }
  // Capture IDs before s2 destruction.
  std::vector<CudaAllocationLedger::Id> s2_ids;
  for(int i=0;i<s2_count;++i){
    auto p=neurx_test_last_moe_session_allocation(i);
    if(p) s2_ids.push_back(ledger.last_for_address(reinterpret_cast<uintptr_t>(p)));
  }
  s2.reset();
  int not_released=0;
  for(auto id:s2_ids) if(id&&ledger.state(id)!=CudaAllocationLedger::State::RELEASED) ++not_released;
  if(not_released){std::cerr<<"FAIL "<<not_released<<" s2 allocations not released\n";return 16;}
  std::cout<<"PASS MoE session clean release including expert cache allocation\n";
  // Sync-failure injection: post-sync injected failure quarantines.
  auto s3=std::make_unique<MoESession>(c,w,512ULL<<20,32ULL<<20);
  int s3_count=neurx_test_moe_session_allocation_count();
  std::vector<CudaAllocationLedger::Id> s3_ids;
  for(int i=0;i<s3_count;++i){
    auto p=neurx_test_last_moe_session_allocation(i);
    if(p) s3_ids.push_back(ledger.last_for_address(reinterpret_cast<uintptr_t>(p)));
  }
  setenv("NEURX_TEST_MOE_SYNC_FAILURE","1",1);
  bool sync_caught=false;
  {ScopedAttentionCancellation scope(check_fn,auth_fn);
    std::function<ExpertWeights(int32_t)> loader=[&](int32_t){return expert(c);};
    try{s3->forward({.1f,.1f,.1f,.1f},loader);}catch(...){sync_caught=true;}
  }
  unsetenv("NEURX_TEST_MOE_SYNC_FAILURE");
  if(!sync_caught){std::cerr<<"FAIL sync injection did not throw\n";return 17;}
  int s3_quarantined=0;
  for(auto id:s3_ids) if(id&&ledger.state(id)==CudaAllocationLedger::State::QUARANTINED) ++s3_quarantined;
  if(!s3_quarantined){std::cerr<<"FAIL no allocations quarantined after sync failure\n";return 18;}
  s3.reset();
  std::cout<<"PASS MoE session sync-failure quarantine retained after destruction\n";
}
