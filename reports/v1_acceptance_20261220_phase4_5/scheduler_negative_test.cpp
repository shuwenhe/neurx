#include "scheduler_checker.h"
#include <cassert>
#include <chrono>
#include <iostream>
using namespace std::chrono_literals;
void test(const char* label,const std::vector<RequestScheduler::Event>& events){auto on=check_scheduler_events(events);auto off=check_scheduler_events(events,false);assert(!on.empty());assert(off.empty());std::cout<<label<<" DETECTED "<<on.front()<<" checker_disabled_misses=1\n";}
int main(){
 {RequestScheduler q(1);q.release(1,11);test("release_before_acquire",q.events());}
 {RequestScheduler q(1);assert(q.acquire(1s,{},1,11)==RequestScheduler::Result::acquired);q.release(1,11);q.release(1,11);test("duplicate_release",q.events());}
 {RequestScheduler q(1);assert(q.acquire(1s,{},1,11)==RequestScheduler::Result::acquired);q.release(1,22);test("wrong_owner",q.events());}
 {RequestScheduler q(1);assert(q.acquire(1s,{},1,11)==RequestScheduler::Result::acquired);test("missing_release",q.events());q.release(1,11);}
 {RequestScheduler q(1);assert(q.acquire(1s,{},1,11)==RequestScheduler::Result::acquired);q.release(1,11);assert(check_scheduler_events(q.events()).empty());std::cout<<"valid_control PASS\n";}
}
