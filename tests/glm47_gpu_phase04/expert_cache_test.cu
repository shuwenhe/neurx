#include "../../src/runtime/model/glm47/expert_cuda_cache.h"
#include "../../src/runtime/model/glm47/gguf_reader.h"
#include <cuda_runtime.h>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <vector>
using namespace neurx::glm47;
int main(int argc,char**argv){try{if(argc!=2)return 2;GgufReader reader(argv[1]);ExpertCudaCache cache(reader,2,0,nullptr);auto find=[&](const std::string&n)->const Tensor&{for(const auto&t:reader.tensors())if(t.name==n)return t;throw std::runtime_error("missing tensor");};constexpr size_t gs=1769472,us=1769472,ds=2580480;auto&g=find("blk.1.ffn_gate_exps.weight");auto&u=find("blk.1.ffn_up_exps.weight");auto&d=find("blk.1.ffn_down_exps.weight");
 auto read=[&](size_t id){std::vector<unsigned char> actual(3*64),expected(3*64);std::memcpy(expected.data(),reader.data(g)+id*gs,64);std::memcpy(expected.data()+64,reader.data(u)+id*us,64);std::memcpy(expected.data()+128,reader.data(d)+id*ds,64);cache.with_expert(1,id,[&](const void*p,cudaStream_t s){auto*b=(const unsigned char*)p;auto cp=[&](void*dst,const void*src){auto e=cudaMemcpyAsync(dst,src,64,cudaMemcpyDeviceToHost,s);if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));};cp(actual.data(),b);cp(actual.data()+64,b+gs);cp(actual.data()+128,b+gs+us);});if(actual!=expected)throw std::runtime_error("wrong expert bytes");};
 read(0);read(1);read(0);read(2);auto st=cache.stats();if(st.hits!=1||st.misses!=3||st.evictions!=1||st.bytes_transferred!=3*(gs+us+ds))throw std::runtime_error("wrong cache statistics");bool bad=false;try{cache.with_expert(1,64,[](const void*,cudaStream_t){});}catch(const std::invalid_argument&){bad=true;}if(!bad)throw std::runtime_error("invalid expert accepted");std::cout<<"PASS GPU expert LRU slots=2 hits="<<st.hits<<" misses="<<st.misses<<" evictions="<<st.evictions<<" H2D_bytes="<<st.bytes_transferred<<"\n";
 }catch(const std::exception&e){std::cerr<<"FAIL "<<e.what()<<'\n';return 1;}}
