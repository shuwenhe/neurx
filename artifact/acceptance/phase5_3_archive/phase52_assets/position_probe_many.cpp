#include "/app/shuwen/neurx/src/runtime/model/qwen35_image_positions.h"
#include <iostream>
#include <cstdlib>
int main(int n,char**v){if(n!=5)return 2;auto r=neurx::runtime::model::qwen35_image_positions(std::atoi(v[1]),std::atoi(v[2]),std::atoi(v[3]),std::atoi(v[4]),2);for(auto const* a:{&r.time,&r.height,&r.width}){for(auto x:*a)std::cout<<x<<' ';std::cout<<'\n';}std::cout<<r.next_position<<'\n';}
