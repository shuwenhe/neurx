#include "../../src/serving/native/request_scheduler.h"
#include "ledger.h"
#include <atomic>
#include <chrono>
#include <iostream>
#include <stdexcept>
#include <thread>
using namespace std::chrono_literals;
void need(bool b,const char* msg){if(!b)throw std::runtime_error(msg);}
int main(){try{
 for(int i=0;i<100;++i){
  phase43::Ledger ledger;auto a=ledger.request("owner-a","request");RequestScheduler q(2);
  need(q.acquire(1s)==RequestScheduler::Result::acquired,"acquire");ledger.acquire(a);
  auto b=ledger.request("owner-b","request");std::atomic<bool> cancelled{false};RequestScheduler::Result result=RequestScheduler::Result::stopped;
  std::thread waiter([&]{result=q.acquire(5s,[&]{return cancelled.load();});});
  auto deadline=std::chrono::steady_clock::now()+2s;while(q.queued()!=1){if(std::chrono::steady_clock::now()>deadline){cancelled=true;waiter.join();throw std::runtime_error("queue timeout");}std::this_thread::yield();}
  cancelled=true;waiter.join();need(result==RequestScheduler::Result::cancelled,"queued cancellation");need(q.queued()==0,"queue cleanup");
  q.release();ledger.worker_release(a);ledger.terminal(a);ledger.unreg(a);ledger.cleanup(a);need(ledger.check(a).empty(),"acquired lifecycle");
  ledger.terminal(b);ledger.unreg(b);ledger.cleanup(b);need(ledger.check(b).empty(),"queued lifecycle");q.shutdown();q.shutdown();need(q.acquire(1s)==RequestScheduler::Result::stopped,"shutdown");
 }
 std::cout<<"PASS 100 scheduler acquisition/release, queued cancellation and repeated shutdown; wrapper ledger calls\n";return 0;
 }catch(const std::exception& e){std::cerr<<"FAIL "<<e.what()<<"\n";return 1;}}
