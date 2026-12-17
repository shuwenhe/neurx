#define main neurx_test_hidden_server_main
#include "diagnostic_gateway.cpp"
#undef main
#include <iostream>
#include <stdexcept>
static void require(bool b,const char* s){if(!b)throw std::runtime_error(s);}
int main(){try{
 Runtime r(Config{});for(int i=0;i<100;i++){
 auto q=std::make_shared<RequestContext>();q->id="shared";q->owner=(i%2)?"B":"A";require(r.register_request(q),"register");auto id=q->ledger_id;require(id!=0,"unique id");require(r.complete_request(q),"terminal");r.unregister_request(q);require(phase44_ledger.check(id).empty(),"ledger invariant");
 }
 auto duplicate=std::make_shared<RequestContext>();duplicate->id="duplicate";duplicate->owner="A";require(r.register_request(duplicate),"register duplicate control");require(r.complete_request(duplicate),"first transition");require(r.complete_request(duplicate),"second transition");r.unregister_request(duplicate);require(!phase44_ledger.check(duplicate->ledger_id).empty(),"detect duplicate terminal");
 auto double_unreg=std::make_shared<RequestContext>();double_unreg->id="double-unreg";double_unreg->owner="A";require(r.register_request(double_unreg),"register unregistration control");require(r.complete_request(double_unreg),"complete unregistration control");r.unregister_request(double_unreg);r.unregister_request(double_unreg);require(!phase44_ledger.check(double_unreg->ledger_id).empty(),"detect duplicate unregister");
 auto missing=std::make_shared<RequestContext>();missing->id="missing";missing->owner="A";require(r.register_request(missing),"register missing control");require(r.complete_request(missing),"complete missing control");require(!phase44_ledger.check(missing->ledger_id).empty(),"detect missing unregister");r.unregister_request(missing);
 auto unified=phase46_events.snapshot();require(!unified.empty(),"unified events missing");
 std::cout<<"PASS 100 real Runtime registry completions; detected duplicate terminal, duplicate unregister, missing unregister\n";return 0;
 }catch(const std::exception& e){std::cerr<<"FAIL "<<e.what()<<"\n";return 1;}}
