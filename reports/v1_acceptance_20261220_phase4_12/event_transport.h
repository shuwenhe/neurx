#pragma once
#include <atomic>
#include <cstdint>
#include <sys/socket.h>
struct WireEvent {uint32_t version=1,reserved=0;uint64_t sequence=0,request=0,owner=0,ticket=0;int64_t monotonic_ns=0;char source[24]{},type[32]{},result[24]{};};
class EventTransport {
 int fd_;std::atomic<uint64_t> failures_{0},acked_{0};
public:
 explicit EventTransport(int fd):fd_(fd){}
 bool send_event(const WireEvent& event){auto n=send(fd_,&event,sizeof(event),MSG_DONTWAIT|MSG_NOSIGNAL);if(n!=static_cast<ssize_t>(sizeof(event))){++failures_;return false;}return true;}
 void read_ack(){uint64_t a=0;auto n=recv(fd_,&a,sizeof(a),MSG_DONTWAIT);if(n==sizeof(a))acked_.store(a);}
 uint64_t failures()const{return failures_.load();}uint64_t acknowledged()const{return acked_.load();}
};
