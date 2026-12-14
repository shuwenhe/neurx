#include "src/runtime/model/qwen35_checkpoint_binding.h"
#include <openssl/sha.h>
#include <cstdio>
#include <iostream>
#include <vector>
#include <stdexcept>
int main(int argc,char**argv){try{if(argc!=2)throw std::runtime_error("MODEL required");auto b=neurx::runtime::model::Qwen35CheckpointBinding::open(argv[1]);for(int id:{1,3,8,25,36,149,167,190,245}){auto e=b.expert(0,id);for(auto item:{std::pair<const char*,neurx::runtime::model::TensorSlice>{"gate_up",e.gate_up},{"down",e.down}}){if(item.second.dtype()!="BF16")throw std::runtime_error("not BF16");std::vector<unsigned char> data(item.second.size());item.second.copy(0,data.data(),data.size());unsigned char digest[SHA256_DIGEST_LENGTH];SHA256(data.data(),data.size(),digest);std::cout<<id<<","<<item.first<<","<<data.size()<<",";for(unsigned char b:digest)std::printf("%02x",b);std::cout<<"\n";}}return 0;}catch(const std::exception&e){std::cerr<<e.what()<<"\n";return 1;}}
