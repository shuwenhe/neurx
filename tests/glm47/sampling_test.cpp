#include "../../src/runtime/model/glm47/sampling.h"
#include <iostream>
#include <stdexcept>
using namespace neurx::glm47;
int main(){try{
 Sampler a(42),b(42);SamplingConfig c;std::vector<float> x{1,2,3,4};std::vector<uint8_t> allowed{1,1,1,0};if(a.select(x,{},allowed,c)!=2)return 1;
 c.repetition_penalty=2.f;if(a.select(x,{2},allowed,c)!=1)return 1;c.frequency_penalty=1.f;if(a.select(x,{1,1},allowed,c)!=2)return 1;
 c={};c.temperature=1.f;c.top_k=2;c.top_p=1.f;bool seen1=false,seen2=false;for(int i=0;i<50;i++){int v=a.select(x,{},allowed,c);if(v!=b.select(x,{},allowed,c))return 1;seen1|=v==1;seen2|=v==2;}if(!seen1 || !seen2)return 1; c.top_p=.1f;for(int i=0;i<10;i++)if(a.select(x,{},allowed,c)!=2)return 1;
 c={};c.repetition_penalty=2.f;if(a.select({-2,-3},{0},{1,1},c)!=1)return 1;
 c.top_p=0;try{a.select(x,{},allowed,c);return 1;}catch(const std::invalid_argument&){}
 allowed={0,0,0,0};c={};try{a.select(x,{},allowed,c);return 1;}catch(const std::invalid_argument&){}
 std::cout<<"PASS greedy, penalties, filtering, seeded sampling and invalid configuration\n";
 }catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
