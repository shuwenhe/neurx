#include "../../src/serving/native/request_lifecycle.h"
#include <iostream>
int main(){
 RequestLifecycle lifecycle("owner","id");
 lifecycle.transition(RequestLifecycle::State::AUTHENTICATED);
 lifecycle.transition(RequestLifecycle::State::QUEUED);
 lifecycle.transition(RequestLifecycle::State::RUNNING);
 lifecycle.cancel("owner");
 if(lifecycle.try_authorize_submission())return 1;
 std::cout<<"PASS canceled request cannot authorize submission\n";
}
