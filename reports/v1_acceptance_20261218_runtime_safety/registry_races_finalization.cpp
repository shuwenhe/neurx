#define main neurx_test_hidden_server_main
#include "diagnostic_gateway.cpp"
#undef main
#include <iostream>
#include <thread>
#include <atomic>
#include <stdexcept>
using namespace std::chrono_literals;
static void require(bool value,const char* why){if(!value)throw std::runtime_error(why);}
static std::shared_ptr<RequestContext> context(const std::string& id,const std::string& owner){auto p=std::make_shared<RequestContext>();p->id=id;p->owner=owner;return p;}
int main(){try{
 Runtime runtime(Config{});int cancel_wins=0,complete_wins=0,queue_acquired=0,queue_cancelled=0;
 for(int i=0;i<100;++i){
  auto a=context("before","A");require(runtime.register_request(a),"register before");require(runtime.cancel_request("A","before"),"cancel before");require(!runtime.complete_request(a),"cancel should win");runtime.unregister_request(a);require(!runtime.cancel_request("A","before"),"cleanup before");
  auto b=context("after","A");require(runtime.register_request(b),"register after");require(runtime.complete_request(b),"complete before cancel");{std::lock_guard<std::mutex> l(runtime.requests_mutex);require(runtime.requests.size()==1 && b->terminal,"terminal remains registered during finalization");}require(!runtime.cancel_request("A","after"),"terminal cancel denied during finalization");runtime.unregister_request(b);require(!runtime.cancel_request("A","after"),"cancel denied after cleanup");
  auto c=context("race","A");require(runtime.register_request(c),"register race");std::atomic<int> ready{0};std::atomic<bool> go{false};bool cancelled=false,completed=false;
  std::thread one([&]{++ready;while(!go.load())std::this_thread::yield();cancelled=runtime.cancel_request("A","race");});std::thread two([&]{++ready;while(!go.load())std::this_thread::yield();completed=runtime.complete_request(c);});while(ready.load()!=2)std::this_thread::yield();go=true;one.join();two.join();require(cancelled!=completed,"race has exactly one winner");cancel_wins+=cancelled;complete_wins+=completed;runtime.unregister_request(c);require(!runtime.cancel_request("A","race"),"race cleanup");
  auto d=context("double","A");require(runtime.register_request(d),"register double");ready=0;go=false;bool x=false,y=false;std::thread t1([&]{++ready;while(!go.load())std::this_thread::yield();x=runtime.cancel_request("A","double");});std::thread t2([&]{++ready;while(!go.load())std::this_thread::yield();y=runtime.cancel_request("A","double");});while(ready.load()!=2)std::this_thread::yield();go=true;t1.join();t2.join();require(x&&y&&!runtime.complete_request(d),"idempotent simultaneous cancellation");runtime.unregister_request(d);
  auto e=context("shared","A"),f=context("shared","B");require(runtime.register_request(e)&&runtime.register_request(f),"owner key isolation");require(runtime.cancel_request("A","shared"),"owner A cancel");require(!f->cancel_requested.load(),"owner B unaffected");runtime.unregister_request(e);runtime.unregister_request(f);
  RequestScheduler q(2);require(q.acquire(1s)==RequestScheduler::Result::acquired,"occupy queue");std::atomic<bool> cancel{false};RequestScheduler::Result got=RequestScheduler::Result::stopped;std::thread waiter([&]{got=q.acquire(2s,[&]{return cancel.load();});if(got==RequestScheduler::Result::acquired)q.release();});while(q.queued()!=1)std::this_thread::yield();ready=0;go=false;std::thread release([&]{++ready;while(!go.load())std::this_thread::yield();q.release();});std::thread trigger([&]{++ready;while(!go.load())std::this_thread::yield();cancel=true;});while(ready.load()!=2)std::this_thread::yield();go=true;release.join();trigger.join();waiter.join();require(got==RequestScheduler::Result::acquired||got==RequestScheduler::Result::cancelled,"queue race outcome");queue_acquired+=got==RequestScheduler::Result::acquired;queue_cancelled+=got==RequestScheduler::Result::cancelled;require(q.queued()==0,"queue drained");
  RequestScheduler shutdown(1);require(shutdown.acquire(1s)==RequestScheduler::Result::acquired,"shutdown active");RequestScheduler::Result stopped=RequestScheduler::Result::acquired;std::thread pending([&]{stopped=shutdown.acquire(2s);});while(shutdown.queued()!=1)std::this_thread::yield();shutdown.shutdown();pending.join();require(stopped==RequestScheduler::Result::stopped,"queued shutdown");shutdown.release();require(shutdown.queued()==0,"shutdown drained");
 }
 {std::lock_guard<std::mutex> l(runtime.requests_mutex);require(runtime.requests.empty(),"registry empty");}
 std::cout<<"PASS iterations=100 before=100 after=100 double_cancel=100 owner=100 simultaneous_cancel_wins="<<cancel_wins<<" simultaneous_complete_wins="<<complete_wins<<" queue_acquired="<<queue_acquired<<" queue_cancelled="<<queue_cancelled<<" shutdown=100 registry_final=0\n";return 0;
 }catch(const std::exception& e){std::cerr<<"FAIL "<<e.what()<<"\n";return 1;}}
