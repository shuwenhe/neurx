#include "../../src/serving/native/request_scheduler.h"
#include <atomic>
#include <chrono>
#include <iostream>
#include <thread>
using namespace std::chrono_literals;
int main(){for(int i=0;i<100;++i){
 {RequestScheduler q(1);if(q.acquire(1s)!=RequestScheduler::Result::acquired)return 1;std::atomic<bool>cancel{false};RequestScheduler::Result outcome=RequestScheduler::Result::stopped;std::thread w([&]{outcome=q.acquire(2s,[&]{return cancel.load();});});while(q.queued()!=1)std::this_thread::yield();cancel=true;w.join();q.release();if(outcome!=RequestScheduler::Result::cancelled||q.queued()!=0)return 2;}
 {RequestScheduler q(1);if(q.acquire(1s)!=RequestScheduler::Result::acquired)return 3;std::atomic<bool>cancel{false},acquired{false},finish{false};RequestScheduler::Result outcome=RequestScheduler::Result::stopped;std::thread w([&]{outcome=q.acquire(2s,[&]{return cancel.load();});acquired=true;while(!finish.load())std::this_thread::yield();if(outcome==RequestScheduler::Result::acquired)q.release();});while(q.queued()!=1)std::this_thread::yield();q.release();while(!acquired.load())std::this_thread::yield();cancel=true;finish=true;w.join();if(outcome!=RequestScheduler::Result::acquired||q.queued()!=0)return 4;}
 }std::cout<<"PASS 100 ordered cancellations before dequeue and 100 after acquisition\n";}
