#include "../../backend/platform/cuda/attention_cancellation.h"
#include <atomic>
#include <thread>
#include <iostream>
using namespace neurx::cuda::hybrid;
int main(){
 int outer=0,inner=0;auto a=[&]{++outer;};auto b=[&]{++inner;};
 {ScopedAttentionCancellation s(a);check_attention_cancellation();
  {ScopedAttentionCancellation nested(b);check_attention_cancellation();}
  check_attention_cancellation();
  std::thread t([&]{check_attention_cancellation();});t.join();}
 check_attention_cancellation();
 if(outer!=2||inner!=1)return 1;
 std::cout<<"PASS nested restoration and thread isolation\n";
}
