#include "event_transport.h"
#include <cassert>
#include <chrono>
#include <iostream>
#include <sys/socket.h>
#include <unistd.h>
int main(){int s[2];assert(socketpair(AF_UNIX,SOCK_SEQPACKET,0,s)==0);int size=4096;assert(setsockopt(s[0],SOL_SOCKET,SO_SNDBUF,&size,sizeof(size))==0);EventTransport t(s[0]);WireEvent e{};int sent=0;auto start=std::chrono::steady_clock::now();for(int i=0;i<10000;i++){e.sequence=i+1;if(t.send_event(e))sent++;}auto ms=std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now()-start).count();assert(t.failures()>0);assert(ms<2000);std::cout<<"sent="<<sent<<" failures="<<t.failures()<<" duration_ms="<<ms<<"\n";close(s[0]);close(s[1]);}
