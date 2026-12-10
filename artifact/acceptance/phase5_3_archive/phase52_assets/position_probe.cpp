#include "/app/shuwen/neurx/src/runtime/model/qwen35_image_positions.h"
#include <iostream>
int main(){auto r=neurx::runtime::model::qwen35_image_positions(5,12,10,22,2);for(auto const* a:{&r.time,&r.height,&r.width}){for(auto v:*a)std::cout<<v<<' ';std::cout<<'\n';}std::cout<<r.next_position<<'\n';}
