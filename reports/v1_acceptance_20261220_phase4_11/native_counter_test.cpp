#include "request_scheduler.h"
#include <cassert>
#include <chrono>
#include <iostream>
using namespace std::chrono_literals;
int main(){RequestScheduler q(2);assert(q.acquire(1s,{},10,7)==RequestScheduler::Result::acquired);q.release(10,7);q.shutdown();auto c=phase46_events.counters();assert(c.generated==4);assert(c.generated==c.sent+c.rejected);std::cout<<"generated="<<c.generated<<" sent="<<c.sent<<" rejected="<<c.rejected<<" first_rejected="<<c.first_rejected<<" last_rejected="<<c.last_rejected<<"\n";}
