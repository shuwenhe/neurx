#pragma once
#include "request_scheduler.h"
#include <map>
#include <string>
#include <vector>
inline std::vector<std::string> check_scheduler_events(const std::vector<RequestScheduler::Event>& events,bool enabled=true) {
 std::vector<std::string> errors;if(!enabled)return errors;
 struct State{unsigned admit=0,acquire=0,cancel=0,release=0;uint64_t owner=0;};std::map<uint64_t,State> states;uint64_t prev=0;
 for(const auto& e:events){if(e.sequence<=prev)errors.push_back("sequence");prev=e.sequence;if(e.kind=="shutdown")continue;
 auto& s=states[e.request];if(e.kind=="admitted"){++s.admit;s.owner=e.owner;}else if(e.kind=="acquired"){++s.acquire;if(!s.admit||s.owner!=e.owner||s.cancel)errors.push_back("ownership");}else if(e.kind=="cancelled"||e.kind=="timeout"||e.kind=="stopped"){++s.cancel;if(s.acquire||s.owner!=e.owner)errors.push_back("ownership");}else if(e.kind=="release"){++s.release;if(!s.acquire||s.owner!=e.owner)errors.push_back("ownership");}else if(e.kind=="wrong_owner_release")errors.push_back("wrong_owner_release");else if(e.kind=="invalid_release")errors.push_back("invalid_release");}
 for(const auto& x:states){const auto& s=x.second;if(s.admit!=1||s.acquire>1||s.cancel>1||s.release!=s.acquire||s.cancel+s.acquire!=1)errors.push_back("counts");}
 return errors;
}
