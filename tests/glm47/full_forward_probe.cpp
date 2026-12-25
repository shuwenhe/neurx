#include "../../src/runtime/model/glm47/model_cpu.h"
#include <chrono>
#include <cmath>
#include <iomanip>
#include <iostream>
int main(int argc,char** argv){try{
 if(argc!=2)return 2;
 auto init=std::chrono::steady_clock::now();neurx::glm47::GlmCpuModel model(argv[1]);auto session=model.create_session(2);auto ready=std::chrono::steady_clock::now();std::cerr<<"init_ms="<<std::chrono::duration<double,std::milli>(ready-init).count()<<" kv_bytes="<<session->kv_bytes()<<'\n';
 neurx::glm47::ModelTrace trace;auto start=std::chrono::steady_clock::now();auto logits=session->forward(0,&trace);auto end=std::chrono::steady_clock::now();std::cerr<<"forward_ms="<<std::chrono::duration<double,std::milli>(end-start).count()<<" logits_ms="<<trace.logits_ms<<" position="<<session->position()<<'\n';
 std::cout<<std::setprecision(9);for(size_t l=0;l<trace.layer_outputs.size();l++){std::cerr<<"layer="<<l<<" elapsed_ms="<<trace.layer_ms[l]<<'\n';for(size_t i=0;i<trace.layer_outputs[l].size();i++)std::cout<<"layer "<<l<<' '<<i<<' '<<trace.layer_outputs[l][i]<<'\n';}
 for(size_t i=0;i<trace.final_hidden.size();i++)std::cout<<"hidden "<<i<<' '<<trace.final_hidden[i]<<'\n';
 for(size_t i=0;i<logits.size();i++)std::cout<<"logit "<<i<<' '<<logits[i]<<'\n';
 }catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
