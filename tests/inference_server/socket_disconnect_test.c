#include "../../src/serving/native/serving_socket.h"
#include <assert.h>
#include <sys/socket.h>
#include <unistd.h>
int main(void) {
  int sockets[2];
  assert(socketpair(AF_UNIX, SOCK_STREAM, 0, sockets) == 0);
  assert(!neurx_net_has_error(sockets[0]));
  assert(shutdown(sockets[1], SHUT_WR) == 0);
  assert(!neurx_net_has_error(sockets[0]));
  close(sockets[1]);
  assert(neurx_net_has_error(sockets[0]));
  close(sockets[0]);
}
