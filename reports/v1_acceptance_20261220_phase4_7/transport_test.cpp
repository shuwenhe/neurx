#include "event_transport.h"
#include <cassert>
#include <sys/socket.h>
#include <unistd.h>
#include <iostream>
int main(){int s[2];assert(socketpair(AF_UNIX,SOCK_SEQPACKET,0,s)==0);EventTransport t(s[0]);WireEvent e{};e.version=1;e.sequence=1;e.request=42;e.owner=7;assert(t.send_event(e));WireEvent got{};assert(recv(s[1],&got,sizeof(got),0)==sizeof(got));assert(got.version==1&&got.sequence==1&&got.request==42&&got.owner==7);uint64_t ack=1;assert(send(s[1],&ack,sizeof(ack),0)==sizeof(ack));t.read_ack();assert(t.acknowledged()==1);close(s[1]);e.sequence=2;assert(!t.send_event(e));assert(t.failures()==1);close(s[0]);std::cout<<"PASS delivered event, acknowledgment, and disconnect detection\n";}
