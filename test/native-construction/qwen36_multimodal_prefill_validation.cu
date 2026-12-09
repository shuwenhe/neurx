#include "../../backend/platform/cuda/qwen35_model_session.h"
#include <nlohmann/json.hpp>
#include <fstream>
#include <cmath>
#include <iostream>
#include <stdexcept>
#include <vector>
using neurx::cuda::hybrid::Qwen35ModelSession;using neurx::cuda::hybrid::Qwen35ImageSpan;
int main(int argc,char**argv){if(argc!=2)return 2;try{Qwen35ModelSession s(argv[1],64,32,12ULL<<30,512ULL<<20);std::ifstream config(std::string(argv[1])+"/config.json");nlohmann::json doc;config>>doc;const int image_id=doc.at("image_token_id").get<int>();std::vector<float> visual(2048,0.125f);std::vector<int32_t> good={10,image_id,20};int rejects=0;auto check=[&](const char*name,const std::vector<int32_t>&t,const std::vector<Qwen35ImageSpan>&sp){try{s.prefill_images(t,sp);std::cout<<name<<" rejected=0\n";}catch(const std::invalid_argument&){++rejects;std::cout<<name<<" rejected=1\n";}};check("no_image",good,{});check("wrong_token",{10,20,20},{{1,visual,2,2}});check("invalid_grid",good,{{1,visual,3,2}});check("wrong_dimension",good,{{1,std::vector<float>(2047),2,2}});check("unbound_image_token",{10,image_id,image_id,20},{{1,visual,2,2}});auto logits=s.prefill_images(good,{{1,visual,2,2}});size_t bad=0;for(float x:logits)bad+=!std::isfinite(x);std::cout<<"valid_logits="<<logits.size()<<" nonfinite="<<bad<<" length="<<s.length()<<" rejected="<<rejects<<"\n";s.reset();std::cout<<"reset_length="<<s.length()<<"\n";return rejects==5&&!bad&&s.length()==0?0:1;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
