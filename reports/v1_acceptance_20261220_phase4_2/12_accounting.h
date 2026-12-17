#pragma once
#include <cstdint>
#include <map>
#include <mutex>
#include <string>
namespace phase42 {
enum class Kind { Cuda, KV };
struct Resource { Kind kind; unsigned alloc=0, freed=0; };
class Record {
 public:
 explicit Record(uint64_t identity):id_(identity) {}
 void terminal(){std::lock_guard<std::mutex> l(mu_);++terminal_;}
 void unregister(){std::lock_guard<std::mutex> l(mu_);++unregister_;}
 void acquire(){std::lock_guard<std::mutex> l(mu_);++acquire_;}
 void release(){std::lock_guard<std::mutex> l(mu_);++release_;}
 void cleanup(){std::lock_guard<std::mutex> l(mu_);if(terminal_!=1||unregister_!=1||acquire_!=release_)++errors_;for(const auto& p:resources_)if(p.second.alloc!=1||p.second.freed!=1)++errors_;++cleanup_;}
 void allocate(uint64_t id,Kind kind){std::lock_guard<std::mutex> l(mu_);auto it=resources_.find(id);if(it==resources_.end())it=resources_.emplace(id,Resource{kind,0,0}).first;else if(it->second.kind!=kind)++errors_;++it->second.alloc;}
 void free(uint64_t id){std::lock_guard<std::mutex> l(mu_);auto it=resources_.find(id);if(it==resources_.end()){++errors_;return;}++it->second.freed;}
 std::string check(){std::lock_guard<std::mutex> l(mu_);if(!id_)return "invalid request identity";if(terminal_!=1)return "terminal transition count";if(unregister_!=1)return "unregister count";if(acquire_>1||release_!=acquire_)return "worker acquire/release count";if(cleanup_!=1)return "cleanup count";if(errors_)return "invalid resource operation";for(const auto& p:resources_)if(p.second.alloc!=1||p.second.freed!=1)return "resource allocation/release count";return {};}
 private:
 uint64_t id_;std::mutex mu_;unsigned terminal_=0,unregister_=0,acquire_=0,release_=0,cleanup_=0,errors_=0;std::map<uint64_t,Resource> resources_;
};
}
