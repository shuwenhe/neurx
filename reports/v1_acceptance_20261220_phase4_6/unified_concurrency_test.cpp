#include "request_scheduler.h"
#include <cassert>
#include <chrono>
#include <iostream>
#include <thread>
#include <vector>
#include <map>
using namespace std::chrono_literals;
int main(){RequestScheduler q(100);std::vector<std::thread> threads;for(uint64_t i=1;i<=40;i++)threads.emplace_back([&,i]{auto owner=(i%2)+1;assert(q.acquire(10s,{},i,owner)==RequestScheduler::Result::acquired);q.release(i,owner);});for(auto&t:threads)t.join();q.shutdown();auto v=phase46_events.snapshot();uint64_t prev=0;std::map<uint64_t,int> state;for(const auto&e:v){assert(e.sequence==++prev);if(e.type=="shutdown")continue;assert(e.owner==(e.request%2)+1);int& s=state[e.request];if(e.type=="admitted"){assert(s==0);s=1;}else if(e.type=="acquired"){assert(s==1);s=2;}else if(e.type=="release"){assert(s==2);s=3;}else assert(false);}assert(state.size()==40);for(auto& it:state)assert(it.second==3);std::cout<<"PASS 40 concurrent requests; "<<v.size()<<" unique globally ordered events; ownership preserved\n";}
