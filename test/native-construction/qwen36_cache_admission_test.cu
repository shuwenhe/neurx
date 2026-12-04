#include "../../backend/platform/cuda/hybrid_moe_bf16.h"
#include <iostream>
#include <stdexcept>
#include <vector>
using namespace neurx::cuda::hybrid;
int main() {
  try {
    MoEConfig config{4, 4, 2, 2, 2, true, 4};
    config.immutable_experts = true;
    MoEWeights weights{{1,0,0,0, 1,1,0,0, 0,1,0,0, -1,-1,0,0},
      std::vector<float>(4),std::vector<float>(8),std::vector<float>(8),std::vector<float>(8)};
    MoESession session(config, weights, 8ULL << 20, 0);
    const auto before=session.allocated_bytes();
    bool rejected=false;
    try { rejected=!session.try_enable_decode_cache(1); }
    catch (const std::invalid_argument&) { rejected=true; }
    if (!rejected || session.allocated_bytes()!=before) {
      std::cerr << "under-top-k cache was accepted or allocated storage\n"; return 1;
    }
    if (!session.try_enable_decode_cache(2)) { std::cerr << "valid top-k cache rejected\n"; return 1; }
    int reads=0;
    const auto load=[&](int32_t id) {
      ++reads;
      ExpertWeights result;
      result.gate_up=std::vector<float>(16,0.125f*(id+1));
      result.down=std::vector<float>(8,0.25f);
      return result;
    };
    const std::vector<float> first{1,0,1,0}, second{0,1,1,0};
    session.forward(first,load,false);
    session.forward(first,load,false);
    session.forward(second,load,false);
    session.forward(first,load,false);
    if (reads!=5) { std::cerr << "unexpected cache loader count\n"; return 1; }
    std::cout << "cache admission boundaries passed\n"; return 0;
  } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
