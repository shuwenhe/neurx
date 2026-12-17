#pragma once
#include <chrono>
#include <cstdint>
#include <mutex>
#include <string>
#include <vector>
struct UnifiedEvent {uint64_t sequence,request,owner,ticket;int64_t monotonic_ns;std::string source,type,result;};
class UnifiedEvents {
 std::mutex mutex_;uint64_t next_=0;std::vector<UnifiedEvent> events_;
public:
 void emit(const char* source,const char* type,uint64_t request,uint64_t owner,uint64_t ticket,const char* result){std::lock_guard<std::mutex> l(mutex_);auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();events_.push_back(UnifiedEvent{++next_,request,owner,ticket,ns,source,type,result});}
 std::vector<UnifiedEvent> snapshot(){std::lock_guard<std::mutex> l(mutex_);return events_;}
};
inline UnifiedEvents phase46_events;
