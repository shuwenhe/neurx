#pragma once
#include "event_transport.h"
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <memory>
#include <mutex>
#include <string>
#include <vector>
struct UnifiedEvent {uint64_t sequence,request,owner,ticket;int64_t monotonic_ns;std::string source,type,result;};
struct NativeCounters {uint64_t generated,sent,rejected,first_rejected,last_rejected;};
class UnifiedEvents {
 std::mutex mutex_;uint64_t next_=0,dropped_=0,sent_=0,rejected_=0,first_rejected_=0,last_rejected_=0;std::vector<UnifiedEvent> events_;std::unique_ptr<EventTransport> transport_;
 public:
 UnifiedEvents(){const char* f=std::getenv("NEURX_TEST_EVENT_FD");if(f){char* end=nullptr;long n=std::strtol(f,&end,10);if(end&&*end==0&&n>=0&&n<1000000)transport_=std::make_unique<EventTransport>(int(n));}}
 void emit(const char* source,const char* type,uint64_t request,uint64_t owner,uint64_t ticket,const char* result){std::lock_guard<std::mutex> l(mutex_);auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();auto seq=++next_;if(events_.size()<4096)events_.push_back(UnifiedEvent{seq,request,owner,ticket,ns,source,type,result});else ++dropped_;if(transport_){WireEvent e{};e.sequence=seq;e.request=request;e.owner=owner;e.ticket=ticket;e.monotonic_ns=ns;std::snprintf(e.source,sizeof(e.source),"%s",source);std::snprintf(e.type,sizeof(e.type),"%s",type);std::snprintf(e.result,sizeof(e.result),"%s",result);if(transport_->send_event(e))++sent_;else { ++rejected_; if(!first_rejected_) first_rejected_=seq; last_rejected_=seq; } transport_->read_ack();} else { ++rejected_; if(!first_rejected_) first_rejected_=seq; last_rejected_=seq; }}
 uint64_t admission_ack(){std::lock_guard<std::mutex> l(mutex_);if(!transport_)return 0;transport_->read_ack();return transport_->acknowledged();}
 NativeCounters counters(){std::lock_guard<std::mutex> l(mutex_);return NativeCounters{next_,sent_,rejected_,first_rejected_,last_rejected_};}
 std::vector<UnifiedEvent> snapshot(){std::lock_guard<std::mutex> l(mutex_);return events_;}
 uint64_t delivery_failures(){std::lock_guard<std::mutex> l(mutex_);return transport_ ? transport_->failures() : 0;}
 uint64_t dropped(){std::lock_guard<std::mutex> l(mutex_);return dropped_;}
};
inline UnifiedEvents phase46_events;
