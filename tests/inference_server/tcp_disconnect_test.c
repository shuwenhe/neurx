#include "../../src/serving/native/serving_socket.h"
#include <arpa/inet.h>
#include <assert.h>
#include <netinet/in.h>
#include <poll.h>
#include <sys/socket.h>
#include <unistd.h>

static void pair(int *client, int *server) {
  int listener = socket(AF_INET, SOCK_STREAM, 0);
  assert(listener >= 0);
  struct sockaddr_in addr = {0}; addr.sin_family = AF_INET; addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
  assert(bind(listener, (struct sockaddr *)&addr, sizeof(addr)) == 0);
  assert(listen(listener, 1) == 0);
  socklen_t len = sizeof(addr); assert(getsockname(listener, (struct sockaddr *)&addr, &len) == 0);
  *client = socket(AF_INET, SOCK_STREAM, 0); assert(*client >= 0);
  assert(connect(*client, (struct sockaddr *)&addr, sizeof(addr)) == 0);
  *server = accept(listener, 0, 0); assert(*server >= 0); close(listener);
}
int main(void) {
  int client, server; pair(&client, &server);
  assert(shutdown(client, SHUT_WR) == 0);
  struct pollfd p = {server, POLLIN, 0}; assert(poll(&p, 1, 1000) > 0);
  assert(!neurx_net_has_error(server));
  close(client); close(server);
  pair(&client, &server);
  struct linger l = {1, 0}; assert(setsockopt(client, SOL_SOCKET, SO_LINGER, &l, sizeof(l)) == 0);
  close(client); p.fd = server; p.events = POLLIN; p.revents = 0;
  assert(poll(&p, 1, 1000) > 0); assert(neurx_net_has_error(server)); close(server);
}
