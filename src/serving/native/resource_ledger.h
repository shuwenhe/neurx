#pragma once
#include <chrono>
#include <cstdint>
#include <map>
#include <mutex>
#include <optional>
#include <string>

class ResourceLedger {
 public:
  struct Identity { std::string request, tenant, session, lifecycle; };
  struct Resource { Identity identity; std::string id, type; int64_t acquired_ns, released_ns; };
  bool acquire(const Identity& identity, const std::string& id, const std::string& type) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (identity.request.empty() || identity.tenant.empty() || identity.session.empty() ||
        identity.lifecycle.empty() || id.empty() || type.empty()) return false;
    return resources_.emplace(id, Resource{identity, id, type, now(), 0}).second;
  }
  bool acquire(const std::string& owner, const std::string& id, const std::string& type) {
    return acquire(Identity{owner, owner, "unspecified", owner}, id, type);
  }
  bool release(const std::string& owner, const std::string& id) {
    std::lock_guard<std::mutex> lock(mutex_);
    auto it = resources_.find(id);
    if (it == resources_.end() || it->second.identity.request != owner || it->second.released_ns) return false;
    it->second.released_ns = now();
    return true;
  }
  std::optional<Resource> get(const std::string& id) const {
    std::lock_guard<std::mutex> lock(mutex_);
    auto it = resources_.find(id);
    if (it == resources_.end()) return std::nullopt;
    return it->second;
  }
  size_t outstanding(const std::string& owner) const {
    std::lock_guard<std::mutex> lock(mutex_);
    size_t n = 0;
    for (const auto& entry : resources_) if (entry.second.identity.request == owner && !entry.second.released_ns) ++n;
    return n;
  }
 private:
  static int64_t now() { return std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
  mutable std::mutex mutex_;
  std::map<std::string, Resource> resources_;
};
