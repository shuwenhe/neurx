#include "request_scheduler.h"
#include <cassert>
#include <chrono>
#include <cstdlib>
#include <iostream>
#include <sys/socket.h>
#include <sys/wait.h>
#include <unistd.h>
using namespace std::chrono_literals;
int main(int argc,char** argv){if(argc==2){RequestScheduler q(1);assert(q.acquire(1s,{},55,7)==RequestScheduler::Result::acquired);q.release(55,7);q.shutdown();return 0;}int s[2];assert(socketpair(AF_UNIX,SOCK_SEQPACKET,0,s)==0);auto pid=fork();assert(pid>=0);if(!pid){close(s[0]);auto n=std::to_string(s[1]);setenv("NEURX_TEST_EVENT_FD",n.c_str(),1);execl(argv[0],argv[0],"child",nullptr);_exit(127);}close(s[1]);WireEvent e;unsigned n=0;while(recv(s[0],&e,sizeof(e),0)==sizeof(e)){assert(e.sequence==++n);assert(e.version==1);std::cout<<e.sequence<<" "<<e.source<<" "<<e.type<<" "<<e.request<<" "<<e.owner<<"\n";}int status;waitpid(pid,&status,0);close(s[0]);assert(WIFEXITED(status)&&WEXITSTATUS(status)==0&&n==4);std::cout<<"PASS four native scheduler events exported\n";}
