#include "../../src/runtime/model/glm47/expert_cuda_cache.h"
#include <cuda_runtime.h>
#include <atomic>
#include <cstring>
#include <iostream>
#include <thread>
#include <stdexcept>
using namespace neurx::glm47;
int main(int argc,char**argv){try{
 if(argc!=2)return 2; if(cudaSetDevice(0)!=cudaSuccess)throw std::runtime_error("device");
 GgufReader r(argv[1]); const Tensor* gate=nullptr;for(const auto&t:r.tensors())if(t.name=="blk.1.ffn_gate_exps.weight")gate=&t;
 if(!gate||gate->type!=12||gate->dims!=std::vector<uint64_t>{2048,1536,64})throw std::runtime_error("tensor metadata");
 ExpertCudaCache cache(r,1,0,nullptr);std::atomic<int> ready{0},active{0},overlap{0};std::string errors[2];
 auto worker=[&](int id){try{if(cudaSetDevice(0)!=cudaSuccess)throw std::runtime_error("thread device");++ready;while(ready.load()!=2)std::this_thread::yield();
  cache.with_expert(1,id,[&](const void*p,cudaStream_t){if(active.fetch_add(1)!=0)overlap++;unsigned char got[32];if(cudaMemcpy(got,p,sizeof(got),cudaMemcpyDeviceToHost)!=cudaSuccess)throw std::runtime_error("copy");if(std::memcmp(got,r.data(*gate)+size_t(id)*1769472,sizeof(got)))throw std::runtime_error("wrong expert");active--;});
 }catch(const std::exception&e){errors[id]=e.what();}};
 std::thread a(worker,0),b(worker,1);a.join();b.join();if(!errors[0].empty()||!errors[1].empty())throw std::runtime_error(errors[0]+errors[1]);auto stats=cache.stats();if(overlap||stats.misses!=2||stats.evictions!=1)throw std::runtime_error("concurrent eviction invariant");
 std::cout<<"PASS concurrent expert requests serialize safely, correct slices, misses=2 evictions=1\n";
 }catch(const std::exception&e){std::cerr<<"FAIL "<<e.what()<<'\n';return 1;}}
