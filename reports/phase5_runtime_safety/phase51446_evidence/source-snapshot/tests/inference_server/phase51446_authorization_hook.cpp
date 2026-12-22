#include "../../backend/platform/cuda/attention_cancellation.h"
#include <stdexcept>
#include <iostream>
using namespace neurx::cuda::hybrid;
int main(){
 int checks=0,commits=0;auto check=[&]{++checks;};auto auth=[&]{++commits;};
 {ScopedAttentionCancellation scope(check);bool denied=false;try{authorize_attention_submission();}catch(const std::logic_error&){denied=true;}if(!denied)return 1;}
 {ScopedAttentionCancellation scope(check,auth);check_attention_cancellation();authorize_attention_submission();}
 if(checks!=1||commits!=1)return 2;
 authorize_attention_submission();
 std::cout<<"PASS scoped submission requires authorizer; unscoped standalone supported\n";
}
