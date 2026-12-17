#pragma once
#include <chrono>
#include <cstdint>
#include <map>
#include <mutex>
#include <string>
#include <vector>
namespace phase43 {
using Id=uint64_t;
inline int64_t now_ns(){return std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();}
struct Resource {Id id,owner;std::string type;uintptr_t pointer;int64_t allocation_ns,release_ns=0;bool alloc_ok,release_ok=false;unsigned alloc_count=0,release_count=0;};
struct Request {std::string tenant,external_id;unsigned terminal=0,unreg=0,acquire=0,release=0,cleanup=0,errors=0;};
class Ledger {
 std::mutex mu_;Id next_req_=1,next_res_=1;std::map<Id,Request> req_;std::map<Id,Resource> resources_;
 public:
 Id request(std::string tenant,std::string ext){std::lock_guard<std::mutex> l(mu_);auto id=next_req_++;req_.emplace(id,Request{tenant,ext});return id;}
 void terminal(Id id){std::lock_guard<std::mutex> l(mu_);++req_.at(id).terminal;}
 void unreg(Id id){std::lock_guard<std::mutex> l(mu_);++req_.at(id).unreg;}
 void acquire(Id id){std::lock_guard<std::mutex> l(mu_);++req_.at(id).acquire;}
 void worker_release(Id id){std::lock_guard<std::mutex> l(mu_);++req_.at(id).release;}
 void cleanup(Id id){std::lock_guard<std::mutex> l(mu_);auto& q=req_.at(id);if(q.terminal!=1||q.unreg!=1||q.acquire!=q.release)++q.errors;for(const auto& x:resources_)if(x.second.owner==id&&x.second.alloc_ok&&x.second.release_count!=1)++q.errors;++q.cleanup;}
 Id allocation(Id owner,std::string type,bool success,uintptr_t ptr){std::lock_guard<std::mutex> l(mu_);req_.at(owner);auto id=next_res_++;resources_.emplace(id,Resource{id,owner,type,ptr,now_ns(),0,success,false,success?1u:0u,0});return id;}
 void release(Id owner,Id id,bool success){std::lock_guard<std::mutex> l(mu_);auto& q=req_.at(owner);auto it=resources_.find(id);if(it==resources_.end()||it->second.owner!=owner){++q.errors;return;}auto& r=it->second;if(!r.alloc_ok){++q.errors;return;}if(r.release_ns!=0)++q.errors;r.release_ns=now_ns();if(success){++r.release_count;r.release_ok=true;} }
 std::string check(Id id){std::lock_guard<std::mutex> l(mu_);auto& q=req_.at(id);if(q.terminal!=1)return "terminal";if(q.unreg!=1)return "unregistration";if(q.acquire>1||q.release!=q.acquire)return "worker";if(q.cleanup!=1||q.errors)return "cleanup or invalid event";for(const auto& x:resources_){auto& r=x.second;if(r.owner==id&&r.alloc_ok&&(r.alloc_count!=1||r.release_count!=1||!r.release_ok))return "resource";}return {};}
 std::vector<Resource> resources(Id owner){std::lock_guard<std::mutex> l(mu_);std::vector<Resource> out;for(auto& x:resources_)if(x.second.owner==owner)out.push_back(x.second);return out;}
};
}
