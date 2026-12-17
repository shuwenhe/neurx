#pragma once
#include <cstdlib>
#include <cstring>
#include <string>
#include <poll.h>
#include <sys/socket.h>
#include <unistd.h>
#include <cstdio>
// Diagnostic binary only: a parent-owned socket carries one hit and one release.
inline void test_barrier(const char* point, const std::string& id) {
 const char* p=std::getenv("NEURX_TEST_BARRIER_POINT");
 const char* i=std::getenv("NEURX_TEST_BARRIER_ID");
 const char* f=std::getenv("NEURX_TEST_BARRIER_FD");
 if (!p || !i || !f || std::strcmp(p,point)!=0 || id!=i) return;
 char* end=nullptr; long n=std::strtol(f,&end,10); if (!end || *end || n<0 || n>1000000) return;
 int fd=static_cast<int>(n); char msg='H';
 if (send(fd,&msg,1,MSG_NOSIGNAL)!=1) { std::fprintf(stderr,"test barrier %s notification failed\n",point); return; }
 pollfd poller{fd,POLLIN,0}; int r=poll(&poller,1,60000); char release=0;
 if (r!=1 || !(poller.revents&POLLIN) || recv(fd,&release,1,0)!=1 || release!='R')
   std::fprintf(stderr,"test barrier %s timeout or controller disconnected\n",point);
}
