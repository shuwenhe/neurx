#include "../../backend/platform/cuda/qwen35_vision_block.h"
#include <cuda_runtime.h>
#include <algorithm>
#include <chrono>
#include <iostream>
#include <numeric>
#include <stdexcept>
#include <vector>
void ck(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
int main(int argc,char**argv){if(argc!=2)return 2;auto m=neurx::runtime::model::Qwen35VisionBinding::open(argv[1]);for(auto grid:std::vector<std::pair<int,int>>{{2,2},{2,4},{4,4},{8,8}}){int gh=grid.first,gw=grid.second;std::vector<float>x(size_t(gh)*gw*m.config().hidden_size);for(size_t i=0;i<x.size();++i)x[i]=float(int((i*37+53)%257)-128)/128;size_t base,total,end,after;ck(cudaMemGetInfo(&base,&total));std::vector<double>times;for(int i=0;i<13;++i){auto start=std::chrono::steady_clock::now();auto y=neurx::cuda::hybrid::qwen35_vision_block(m,0,x,gh,gw);ck(cudaDeviceSynchronize());auto ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count();if(y.size()!=x.size())return 1;if(i>=3)times.push_back(ms);}ck(cudaMemGetInfo(&end,&after));std::sort(times.begin(),times.end());double avg=std::accumulate(times.begin(),times.end(),0.0)/times.size();std::cout<<"grid="<<gh<<"x"<<gw<<" host_ms_min="<<times.front()<<" median="<<(times[4]+times[5])/2<<" mean="<<avg<<" p95_nearest_rank="<<times[9]<<" max="<<times.back()<<" device_free_before="<<base<<" device_free_after="<<end<<" device_total="<<total<<" peak=NOT_MEASURED\n";} }
