#include "../../src/runtime/model/qwen35_vision_binding.h"
#include <openssl/sha.h>
#include <cstdio>
#include <iostream>
#include <string>
#include <vector>
int main(int argc,char**argv){if(argc!=2)return 2;auto m=neurx::runtime::model::Qwen35VisionBinding::open(argv[1]);const char* names[]={"norm1.weight","norm1.bias","attn.qkv.weight","attn.qkv.bias","attn.proj.weight","attn.proj.bias","norm2.weight","norm2.bias","mlp.linear_fc1.weight","mlp.linear_fc1.bias","mlp.linear_fc2.weight","mlp.linear_fc2.bias"};for(size_t l=0;l<m.config().depth;l++)for(auto s:names){auto name="blocks."+std::to_string(l)+"."+s;auto slice=m.tensor(name);std::vector<unsigned char>b(slice.size());slice.copy(0,b.data(),b.size());unsigned char digest[32];SHA256(b.data(),b.size(),digest);std::cout<<name<<" ";for(auto x:digest)std::printf("%02x",x);std::cout<<" "<<slice.dtype()<<" ";for(size_t i=0;i<slice.shape().size();i++)std::cout<<(i?",":"")<<slice.shape()[i];std::cout<<" "<<slice.size()<<"\n";}return 0;}
