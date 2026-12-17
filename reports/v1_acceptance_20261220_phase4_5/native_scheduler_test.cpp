#include "scheduler_checker.h"
#include <atomic>
#include <cassert>
#include <chrono>
#include <iostream>
#include <thread>
using namespace std::chrono_literals;
int main(){
 for(int i=0;i<100;i++){
  RequestScheduler q(2);assert(q.acquire(1s,{},1,11)==RequestScheduler::Result::acquired);
  std::atomic<bool> cancel{false};RequestScheduler::Result out=RequestScheduler::Result::stopped;
  std::thread t([&]{out=q.acquire(4s,[&]{return cancel.load();},2,22);});
  auto end=std::chrono::steady_clock::now()+2s;while(q.queued()!=1){assert(std::chrono::steady_clock::now()<end);std::this_thread::yield();}
  cancel=true;t.join();assert(out==RequestScheduler::Result::cancelled);q.release(1,11);q.shutdown();q.shutdown();
  auto events=q.events();assert(events.size()>=6);assert(events[0].kind=="admitted"&&events[0].request==1&&events[0].owner==11);bool cancelled=false,released=false;unsigned long long prev=0;
  for(auto& e:events){assert(e.sequence>prev);prev=e.sequence;if(e.kind=="cancelled"&&e.request==2)cancelled=true;if(e.kind=="release"&&e.request==1)released=true;assert(!(e.kind=="acquired"&&e.request==2));}
  assert(cancelled&&released);assert(check_scheduler_events(events).empty());
  if(i==0) for(const auto& e:events) std::cout << "EVENT " << e.sequence << " " << e.time_ns << " " << e.kind << " " << e.request << " " << e.owner << " " << e.ticket << "\n";
 }
 std::cout<<"PASS 100 native scheduler acquisition/cancel/release/shutdown event sequences\n";
}
