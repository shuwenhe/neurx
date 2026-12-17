#include "barrier.h"
#include <cassert>
#include <chrono>
#include <cstdlib>
#include <sys/socket.h>
#include <thread>
#include <unistd.h>
int main() {
 int pair[2]; assert(socketpair(AF_UNIX,SOCK_STREAM,0,pair)==0);
 auto fd=std::to_string(pair[1]); setenv("NEURX_TEST_BARRIER_FD",fd.c_str(),1);
 setenv("NEURX_TEST_BARRIER_POINT","terminal",1); setenv("NEURX_TEST_BARRIER_ID","test",1);
 std::thread worker([]{test_barrier("terminal","test");});
 char x; assert(read(pair[0],&x,1)==1 && x=='H'); assert(write(pair[0],"R",1)==1); worker.join();
 close(pair[0]); close(pair[1]); return 0;
}
