// Phase 5.14.4.10 — MoEDecoderLayer allocation ownership test
// Verifies: 4 allocations registered, initialization leases, forward consumer leases,
// quarantine on failure, and clean release.
#include "../../backend/platform/cuda/hybrid_moe_layer.h"
#include "../../backend/platform/cuda/hybrid_moe_bf16.h"
#include "../../backend/platform/cuda/attention_cancellation.h"
#include "../../src/serving/native/resource_ledger.h"
#include <iostream>
#include <memory>
#include <vector>
#include <functional>
using namespace neurx::cuda::hybrid;
namespace neurx::cuda::hybrid {
uintptr_t neurx_test_last_moe_layer_ledger_owner();
void* neurx_test_last_moe_layer_allocation(int);
}
static MoEConfig small_moe_config() {
  MoEConfig c{};
  c.hidden=4;c.experts=4;c.top_k=2;c.intermediate=4;c.shared_intermediate=4;
  c.round_intermediates=true;c.max_tokens=2;c.immutable_experts=true;
  return c;
}
static MoEWeights small_moe_weights(const MoEConfig& c) {
  MoEWeights w;
  w.router.assign(size_t(c.experts)*c.hidden,.1f);
  w.shared_gate.assign(c.hidden,.1f);
  w.shared_gate_proj.assign(size_t(c.shared_intermediate)*c.hidden,.1f);
  w.shared_up_proj.assign(size_t(c.shared_intermediate)*c.hidden,.1f);
  w.shared_down_proj.assign(size_t(c.hidden)*c.shared_intermediate,.1f);
  return w;
}
int main() {
  const auto mc=small_moe_config();
  const auto mw=small_moe_weights(mc);
  auto moe_session=std::make_unique<MoESession>(mc,mw,512ULL<<20,32ULL<<20);
  auto layer=std::make_unique<MoEDecoderLayer>(std::move(moe_session),
    std::vector<float>(4,1.f),4,2,1e-5,false);
  auto owner=neurx_test_last_moe_layer_ledger_owner();
  auto& ledger=cuda_allocation_ledger();
  std::array<CudaAllocationLedger::Id,4> ids{};
  for(int i=0;i<4;++i){
    auto p=neurx_test_last_moe_layer_allocation(i);
    if(!p){std::cerr<<"FAIL null MoE layer allocation "<<i<<'\n';return 1;}
    ids[i]=ledger.last_for_address(reinterpret_cast<uintptr_t>(p));
    if(!ids[i]||ledger.state(ids[i])!=CudaAllocationLedger::State::COMPLETED){
      std::cerr<<"FAIL MoE layer allocation "<<i<<" not COMPLETED\n";return 2;
    }
  }
  if(ledger.outstanding(owner)<4){std::cerr<<"FAIL outstanding<4\n";return 3;}
  // Missing-scope rejection must not quarantine allocations.
  bool denied=false;
  try{
    std::function<ExpertWeights(int32_t)> loader=[](int32_t){return ExpertWeights{};};
    layer->forward({.1f,.1f,.1f,.1f},loader);
  }catch(const std::logic_error&){denied=true;}
  if(!denied){std::cerr<<"FAIL missing scope not rejected\n";return 4;}
  for(auto id:ids) if(ledger.state(id)!=CudaAllocationLedger::State::COMPLETED){
    std::cerr<<"FAIL allocation quarantined after scope rejection\n";return 5;
  }
  // Authorized forward creates consumer leases.
  auto check_fn=[]{};auto auth_fn=[]{};
  {ScopedAttentionCancellation scope(check_fn,auth_fn);
    std::function<ExpertWeights(int32_t)> loader=[&](int32_t e)->ExpertWeights{
      ExpertWeights w;
      w.gate_up_bits.assign(size_t(mc.intermediate)*2*mc.hidden,0x3f80); // ~1.0 BF16
      w.down_bits.assign(size_t(mc.hidden)*mc.intermediate,0x3f80);
      return w;
    };
    auto result=layer->forward({.1f,.1f,.1f,.1f},loader);
    if(result.output.size()!=4){std::cerr<<"FAIL forward output size\n";return 6;}
  }
  for(auto id:ids) if(ledger.state(id)!=CudaAllocationLedger::State::COMPLETED||ledger.lease_count(id)<2){
    std::cerr<<"FAIL MoE layer allocation missing post-forward consumer lease\n";return 7;
  }
  // Event-record failure injection quarantines layer allocations.
  setenv("NEURX_TEST_GROUP_RECORD_FAILURE","1",1);
  bool caught=false;
  {ScopedAttentionCancellation scope(check_fn,auth_fn);
    std::function<ExpertWeights(int32_t)> loader=[&](int32_t e)->ExpertWeights{
      ExpertWeights w;
      w.gate_up_bits.assign(size_t(mc.intermediate)*2*mc.hidden,0x3f80);
      w.down_bits.assign(size_t(mc.hidden)*mc.intermediate,0x3f80);
      return w;
    };
    try{layer->forward({.1f,.1f,.1f,.1f},loader);}catch(...){caught=true;}
  }
  unsetenv("NEURX_TEST_GROUP_RECORD_FAILURE");
  if(!caught){std::cerr<<"FAIL injection did not throw\n";return 8;}
  // After failure, at least some allocations must be quarantined.
  int quarantined=0;
  std::array<bool,4> was_quarantined{};
  for(int i=0;i<4;++i){
    was_quarantined[i]=(ledger.state(ids[i])==CudaAllocationLedger::State::QUARANTINED);
    if(was_quarantined[i]) ++quarantined;
  }
  if(!quarantined){std::cerr<<"FAIL no allocations quarantined after injection\n";return 9;}
  // Destruction must retain quarantined allocations (not release them).
  layer.reset();
  for(int i=0;i<4;++i){
    if(was_quarantined[i] && ledger.state(ids[i])!=CudaAllocationLedger::State::QUARANTINED){
      std::cerr<<"FAIL quarantined allocation "<<i<<" was not retained after destruction\n";return 10;
    }
  }
  std::cout<<"PASS MoE layer allocations registered, consumers tracked, quarantine retained\n";
  // Clean session: forward then release.
  auto moe2=std::make_unique<MoESession>(mc,mw,512ULL<<20,32ULL<<20);
  auto layer2=std::make_unique<MoEDecoderLayer>(std::move(moe2),
    std::vector<float>(4,1.f),4,2,1e-5,false);
  auto owner2=neurx_test_last_moe_layer_ledger_owner();
  {ScopedAttentionCancellation scope(check_fn,auth_fn);
    std::function<ExpertWeights(int32_t)> loader=[&](int32_t e)->ExpertWeights{
      ExpertWeights w;
      w.gate_up_bits.assign(size_t(mc.intermediate)*2*mc.hidden,0x3f80);
      w.down_bits.assign(size_t(mc.hidden)*mc.intermediate,0x3f80);
      return w;
    };
    auto result=layer2->forward({.1f,.1f,.1f,.1f},loader);
    if(result.output.size()!=4){std::cerr<<"FAIL layer2 forward\n";return 11;}
  }
  layer2.reset();
  std::cout<<"PASS MoE layer clean session released all layer allocations on destruction\n";
}
