#include "../../src/runtime/model/qwen35_vision_binding.h"
#include <openssl/sha.h>
#include <cstdint>
#include <iostream>
#include <iomanip>
#include <vector>
int main(int argc,char**argv){if(argc!=2)return 2;auto model=neurx::runtime::model::Qwen35VisionBinding::open(argv[1]);for(auto name:{"norm2.weight","norm2.bias","mlp.linear_fc1.weight","mlp.linear_fc1.bias","mlp.linear_fc2.weight","mlp.linear_fc2.bias"}){auto s=model.tensor(std::string("blocks.0.")+name);std::vector<uint8_t>v(s.size());s.copy(0,v.data(),v.size());unsigned char d[32];SHA256(v.data(),v.size(),d);std::cout<<name<<" ";for(auto b:d)std::cout<<std::hex<<std::setw(2)<<std::setfill('0')<<int(b);std::cout<<std::dec<<" bytes="<<v.size()<<'\n';}return 0;}
