#include "../../backend/platform/cuda/qwen35_weight_session.h"
#include <cuda_runtime.h>
#include <cassert>
#include <algorithm>
#include <iostream>
#include <stdexcept>
#include <thread>
#include <vector>
using namespace neurx::cuda::hybrid;
int main(int argc, char** argv) {
  try {
    if (argc != 2 && argc != 3) return 2;
    if (argc == 3) {
      Qwen35WeightSession real(argv[1], 16ULL*1024*1024);
      auto v=real.layer(39);
      if(v.weights.at("input_layernorm.weight").size()!=4096) throw std::runtime_error("real norm shape");
      auto first=real.expert(0,0,true);
      auto last=real.expert(39,255,false);
      unsigned char host[64], gpu[64];
      auto reference=neurx::runtime::model::Qwen35CheckpointBinding::open(argv[1]).expert(0,0);
      reference.gate_up.copy(0,host,sizeof(host));
      if(cudaMemcpy(gpu,first.data(),sizeof(gpu),cudaMemcpyDeviceToHost)!=cudaSuccess || !std::equal(host,host+sizeof(host),gpu))
        throw std::runtime_error("real expert GPU copy mismatch");
      bool rejected=false; try { real.expert(39,256,false); } catch(const std::out_of_range&) { rejected=true; }
      if(!rejected) throw std::runtime_error("real expert bound ignored");
      auto st=real.stats();
      std::cout << "REAL " << first.size() << ' ' << last.size() << ' ' << st.resident_bytes << ' ' << st.bytes_read << '\n';
      return 0;
    }
    Qwen35WeightSession session(argv[1], 64);
    auto view = session.layer(0);
    if (view.weights.at("input_layernorm.weight").size() != 16) throw std::runtime_error("layer slice size");
    std::vector<std::thread> threads;
    for (int i=0;i<8;++i) threads.emplace_back([&session] { for(int j=0;j<100;++j) { auto v=session.layer(j%2); if(v.weights.empty()) std::terminate(); } });
    for (auto& t:threads) t.join();
    auto a = session.weight(0, "input_layernorm.weight");
    auto b = session.weight(0, "input_layernorm.weight");
    if (a.data()!=b.data()) throw std::runtime_error("cache hit mismatch");
    unsigned short values[8];
    if (cudaMemcpy(values,a.data(),sizeof(values),cudaMemcpyDeviceToHost)!=cudaSuccess || values[0]!=0x3f80) throw std::runtime_error("wrong BF16 bytes");
    bool rejected=false;
    try { session.expert(0, 4, true); } catch(const std::out_of_range&) { rejected=true; }
    if(!rejected) throw std::runtime_error("expert bound ignored");
    rejected=false;
    try { session.weight(0,"mlp.experts.gate_up_proj"); } catch(const std::length_error&) { rejected=true; }
    if(!rejected) throw std::runtime_error("oversized allocation accepted");
    auto stats=session.stats();
    if(stats.hits!=1 || stats.misses!=2 || stats.resident_bytes!=16 || stats.bytes_read!=16 || stats.h2d_bytes!=16) throw std::runtime_error("bad accounting");
    rejected=false;
    try { session.expert(0,0,false); } catch(const std::length_error&) { rejected=true; }
    if(!rejected) throw std::runtime_error("active lease was evicted");
    {
      Qwen35WeightSession evict(argv[1],64);
      { auto old=evict.weight(0,"input_layernorm.weight"); }
      { auto selected=evict.expert(0,0,false); if(selected.size()!=64) throw std::runtime_error("expert size"); }
      auto st=evict.stats();
      if(st.evictions!=1 || st.resident_bytes!=64 || st.peak_bytes!=64) throw std::runtime_error("eviction accounting");
    }
    {
      Qwen35WeightSession concurrent(argv[1],64);
      std::vector<std::thread> workers;
      for(int i=0;i<8;++i) workers.emplace_back([&concurrent] {
        auto e=concurrent.expert(0,0,false);
        if(e.size()!=64) std::terminate();
      });
      for(auto& worker:workers) worker.join();
      auto st=concurrent.stats();
      if(st.hits!=7 || st.misses!=1 || st.resident_bytes!=64) throw std::runtime_error("concurrent expert accounting");
    }
    std::cout << "PASS " << stats.resident_bytes << ' ' << stats.hits << ' ' << stats.misses << '\n';
  } catch(const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
