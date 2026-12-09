#include "../../backend/platform/cuda/qwen35_vision_block.h"
#include <stdexcept>
#include <iostream>
#include <vector>
int main(int argc,char**argv){if(argc!=2)return 2;auto m=neurx::runtime::model::Qwen35VisionBinding::open(argv[1]);int h=m.config().hidden_size;std::vector<float>x(4*h,0);int detected=0;try{(void)neurx::cuda::hybrid::qwen35_vision_block(m,m.config().depth,x,2,2);}catch(const std::invalid_argument&){++detected;}try{(void)neurx::cuda::hybrid::qwen35_vision_block(m,0,x,1,4);}catch(const std::invalid_argument&){++detected;}try{(void)neurx::cuda::hybrid::qwen35_vision_block(m,0,std::vector<float>(1,0),2,2);}catch(const std::invalid_argument&){++detected;}std::cout<<"structural_rejections="<<detected<<" expected=3\n";return detected==3?0:1;}
