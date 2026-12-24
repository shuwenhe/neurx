// Regression: authorization rejection must preserve the same MoE session.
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
  MoESession session(c,moe_weights(c),512ULL<<20,32ULL<<20);
  auto check=[]{};
  auto deny=[]{throw std::logic_error("authorization denied");};
  auto allow=[]{};
  std::function<ExpertWeights(int32_t)> loader=[&](int32_t){return expert(c);};
  bool denied=false;
  {
    ScopedAttentionCancellation scope(check,deny);
    try { session.forward({.1f,.1f,.1f,.1f},loader); }
    catch(const std::logic_error&) { denied=true; }
  }
  if(!denied) { std::cerr << "FAIL authorization did not reject\n"; return 21; }
  try {
    if (!session.try_enable_decode_cache(2)) return 22;
    ScopedAttentionCancellation scope(check,allow);
    if (session.forward({.1f,.1f,.1f,.1f},loader).output.size()!=4) return 24;
  } catch (const std::exception& e) {
    std::cerr << "FAIL authorization rejection poisoned session: " << e.what() << "\n";
    return 23;
  }
  std::cout << "PASS authorization rejection preserves session and allows subsequent forward\n";
}
