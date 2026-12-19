#include "../../backend/platform/cuda/hybrid_moe_bf16.h"
#include <cassert>
#include <cstdlib>
#include <iostream>
#include <stdexcept>
#include <vector>
using namespace neurx::cuda::hybrid;
int main() {
  MoEConfig c{4, 4, 2, 2, 2, true, 0};
  MoEWeights w{{1,0,0,0, 1,1,0,0, 0,1,0,0, -1,-1,0,0}, std::vector<float>(4), std::vector<float>(8), std::vector<float>(8), std::vector<float>(8)};
  auto loader = [](int32_t) { ExpertWeights e; e.gate_up=std::vector<float>(16,.125f); e.down=std::vector<float>(8,.25f); return e; };
  const std::vector<float> input{1,0,1,0};
  {
    MoESession s(c,w,8ULL<<20,0); auto before=s.allocated_bytes();
    bool invalid=false; try { s.forward({1,2},loader,false); } catch(const std::invalid_argument&) { invalid=true; }
    assert(invalid); auto a=s.forward(input,loader,false); auto b=s.forward(input,loader,false);
    assert(a.output==b.output); assert(s.allocated_bytes()==before);
    std::cout << "PASS normal release and invalid input\n";
  }
  {
    MoESession s(c,w,8ULL<<20,0); auto before=s.allocated_bytes();
    setenv("NEURX_TEST_MOE_SYNC_FAILURE","1",1);
    bool failed=false; try { s.forward(input,loader,false); } catch(const std::exception&) { failed=true; }
    unsetenv("NEURX_TEST_MOE_SYNC_FAILURE"); assert(failed);
    assert(s.allocated_bytes()>before);
    bool rejected=false; try { s.forward(input,loader,false); } catch(const std::exception&) { rejected=true; }
    assert(rejected);
    bool cache_rejected=false; try { s.try_enable_decode_cache(2); } catch(const std::exception&) { cache_rejected=true; }
    assert(cache_rejected); std::cout << "PASS uncertain synchronization retains workspace and rejects reuse\n";
  }
  {
    MoEConfig bounded=c; bounded.max_tokens=4;
    MoESession s(bounded,w,8ULL<<20,0);
    setenv("NEURX_TEST_MOE_SYNC_FAILURE","1",1);
    bool failed=false; try { s.forward(input,loader,false); } catch(const std::exception&) { failed=true; }
    unsetenv("NEURX_TEST_MOE_SYNC_FAILURE"); assert(failed);
    bool rejected=false; try { s.forward(input,loader,false); } catch(const std::exception&) { rejected=true; }
    assert(rejected); std::cout << "PASS bounded workspace rejects reuse\n";
  }
  {
    MoESession s(c,w,8ULL<<20,0); auto before=s.allocated_bytes();
    bool failed=false; try { s.forward(input,[](int32_t)->ExpertWeights { throw std::runtime_error("routing failure"); },false); } catch(const std::exception&) { failed=true; }
    assert(failed); assert(s.allocated_bytes()>before);
    bool rejected=false; try { s.forward(input,loader,false); } catch(const std::exception&) { rejected=true; }
    assert(rejected); std::cout << "PASS loader failure retains workspace and rejects reuse\n";
  }
}
