#include "request_scheduler.h"
#include <atomic>
#include <cassert>
#include <chrono>
#include <iostream>
#include <thread>
using namespace std::chrono_literals;
int main(){
 RequestScheduler q(2);assert(q.acquire(1s,{},11,1)==RequestScheduler::Result::acquired);std::atomic<bool> cancel{false};RequestScheduler::Result out=RequestScheduler::Result::stopped;
 std::thread t([&]{out=q.acquire(3s,[&]{return cancel.load();},12,2);});auto end=std::chrono::steady_clock::now()+2s;while(q.queued()!=1){assert(std::chrono::steady_clock::now()<end);std::this_thread::yield();}cancel=true;t.join();assert(out==RequestScheduler::Result::cancelled);q.release(11,1);q.shutdown();auto v=phase46_events.snapshot();assert(v.size()==6);uint64_t seq=0;for(auto&e:v){assert(e.sequence==++seq);assert(e.source=="scheduler");std::cout<<e.sequence<<" "<<e.monotonic_ns<<" "<<e.source<<" "<<e.type<<" "<<e.request<<" "<<e.owner<<" "<<e.ticket<<" "<<e.result<<"\n";}assert(v[0].request==11&&v[0].owner==1);assert(v[2].request==12&&v[2].owner==2);assert(v[3].type=="cancelled");std::cout<<"PASS unified scheduler ownership and sequence\n";
}
