#include "ledger.h"
#include <cassert>
#include <iostream>
#include <thread>
#include <vector>
using namespace phase43;
int main(){
 Ledger l;auto a=l.request("tenant-a","same");auto b=l.request("tenant-b","same");assert(a!=b);l.terminal(a);l.unreg(a);l.acquire(a);l.worker_release(a);auto r=l.allocation(a,"cuda",true,42);l.release(a,r,true);l.cleanup(a);assert(l.check(a).empty());
 auto neg=[&](const char* name,auto f){Ledger n;auto q=n.request("x","y");n.terminal(q);n.unreg(q);n.acquire(q);n.worker_release(q);auto x=n.allocation(q,"cuda",true,42);n.release(q,x,true);n.cleanup(q);f(n,q,x);bool detected=!n.check(q).empty();std::cout<<name<<" "<<(detected?"DETECTED":"MISSED")<<"\n";assert(detected);};
 neg("duplicate_terminal",[](auto&n,auto q,auto){n.terminal(q);});neg("duplicate_unregister",[](auto&n,auto q,auto){n.unreg(q);});neg("duplicate_worker_release",[](auto&n,auto q,auto){n.worker_release(q);});neg("duplicate_cuda_release",[](auto&n,auto q,auto x){n.release(q,x,true);});neg("unknown_release",[](auto&n,auto q,auto){n.release(q,99999,true);});
 {Ledger n;auto q=n.request("x","y");n.terminal(q);n.cleanup(q);assert(!n.check(q).empty());std::cout<<"missing_unregister DETECTED\n";}
 {Ledger n;auto q=n.request("x","y");n.terminal(q);n.unreg(q);n.allocation(q,"cuda",true,42);n.cleanup(q);assert(!n.check(q).empty());std::cout<<"missing_cuda_release DETECTED\n";}
 {Ledger n;auto q=n.request("x","y"),other=n.request("x","z");auto x=n.allocation(q,"cuda",true,42);n.release(other,x,true);assert(!n.check(other).empty());std::cout<<"wrong_owner DETECTED\n";}
 {Ledger n;auto q=n.request("x","y");n.terminal(q);n.unreg(q);n.allocation(q,"cuda",false,0);n.cleanup(q);assert(n.check(q).empty());auto v=n.resources(q);assert(v.size()==1&&!v[0].alloc_ok&&v[0].alloc_count==0);std::cout<<"allocation_failure PASS\n";}
 {Ledger n;auto q=n.request("x","y");n.terminal(q);n.unreg(q);auto x=n.allocation(q,"cuda",true,42);n.release(q,x,false);n.cleanup(q);assert(!n.check(q).empty());std::cout<<"release_failure PASS\n";}
 {Ledger n;auto q=n.request("x","y");n.terminal(q);n.unreg(q);std::vector<std::thread> ts;for(int t=0;t<8;t++)ts.emplace_back([&]{for(int i=0;i<100;i++){auto x=n.allocation(q,"cuda",true,42);n.release(q,x,true);}});for(auto& t:ts)t.join();n.cleanup(q);assert(n.check(q).empty());auto rs=n.resources(q);assert(rs.size()==800);std::cout<<"concurrent_allocation_release_pointer_reuse PASS\n";}
 {Ledger n;auto q=n.request("x","y");n.terminal(q);n.unreg(q);n.cleanup(q);n.cleanup(q);assert(!n.check(q).empty());std::cout<<"repeated_cleanup DETECTED\n";}
 std::cout<<"tenant_id_reuse PASS\n";
}
