#include "request_scheduler.h"
#include <cassert>
#include <chrono>
#include <iostream>
#include <thread>
using namespace std::chrono_literals;
int main(){RequestScheduler q(2);assert(q.acquire(1s,{},10,7)==RequestScheduler::Result::acquired);q.release(10,7);q.shutdown();auto c=phase46_events.counters();auto end=std::chrono::steady_clock::now()+5s;uint64_t ack=0;while((ack=phase46_events.admission_ack())<c.generated&&std::chrono::steady_clock::now()<end)std::this_thread::yield();std::cout<<"generated="<<c.generated<<" sent="<<c.sent<<" rejected="<<c.rejected<<" durable_ack="<<ack<<"\n";return ack==c.generated&&c.rejected==0?0:1;}
