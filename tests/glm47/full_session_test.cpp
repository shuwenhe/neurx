#include "../../src/runtime/model/glm47/model_cpu.h"
#include <algorithm>
#include <chrono>
#include <iostream>
#include <stdexcept>
int main(int argc,char**argv){try{
 if(argc!=2)return 2;
 neurx::glm47::GlmCpuModel model(argv[1]);auto s=model.create_session(2);const size_t bytes=s->kv_bytes();auto start=std::chrono::steady_clock::now();auto a=s->forward(0);auto mid=std::chrono::steady_clock::now();auto b=s->forward(1);auto end=std::chrono::steady_clock::now();if(s->position()!=2 || s->kv_bytes()!=bytes || a.size()!=154880 || b.size()!=154880)return 1;
 try{s->forward(1);return 1;}catch(const std::invalid_argument&){}if(s->position()!=2)return 1;
 s->reset();if(s->position()!=0 || s->kv_bytes()!=bytes)return 1;auto repeated=s->forward(0);if(repeated!=a)throw std::runtime_error("reset run is not deterministic");
 std::cout<<"PASS two positions, capacity rejection, reset and bit-exact repeat; kv_bytes="<<bytes<<" first_ms="<<std::chrono::duration<double,std::milli>(mid-start).count()<<" second_ms="<<std::chrono::duration<double,std::milli>(end-mid).count()<<'\n';
 }catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
