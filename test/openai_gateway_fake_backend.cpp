#include "../src/serving/native/serving_socket.h"
#include <atomic>
#include <csignal>
#include <cstring>
#include <iostream>
#include <cstdlib>
#include <string>

static std::atomic<bool> running{true};
static void stop(int) { running = false; }

int main(int argc, char** argv) {
  int port = argc > 1 ? std::stoi(argv[1]) : 18081;
  std::signal(SIGINT, stop);
  std::signal(SIGTERM, stop);
  int listener = neurx_net_listen("127.0.0.1", port, 32);
  if (listener < 0) return 1;
  while (running) {
    int ready = neurx_net_poll(listener, NEURX_POLL_READ, 100);
    if (!(ready & NEURX_POLL_READ)) continue;
    int fd = neurx_net_accept(listener);
    if (fd < 0) continue;
    char buffer[8192];
    std::string request;
    for (int attempt = 0; attempt < 100; ++attempt) {
      int ready = neurx_net_poll(fd, NEURX_POLL_READ, 20);
      if (ready == 0) continue;
      if (ready & NEURX_POLL_ERROR) break;
      long long n = neurx_net_read(fd, buffer, sizeof(buffer));
      if (n < 0) {
        if (-n == 11) continue;
        break;
      }
      if (n == 0) break;
      request.append(buffer, static_cast<size_t>(n));
      size_t header_end = request.find("\r\n\r\n");
      if (header_end != std::string::npos) {
        size_t content_length = 0;
        size_t pos = request.find("Content-Length:");
        if (pos == std::string::npos) pos = request.find("content-length:");
        if (pos != std::string::npos) {
          size_t colon = request.find(':', pos);
          if (colon != std::string::npos) content_length = static_cast<size_t>(std::strtoul(request.c_str() + colon + 1, nullptr, 10));
        }
        if (request.size() >= header_end + 4 + content_length) break;
      }
    }
    std::string body;
    if (request.find("GET /health") == 0) {
      body = "{\"status\":\"healthy\"}";
    } else if (request.find("GET /v1/models") == 0) {
      body = "{\"object\":\"list\",\"data\":[{\"id\":\"fake\",\"object\":\"model\",\"created\":0,\"owned_by\":\"neurx\"}]}";
    } else if (request.find("POST ") == 0 &&
               request.find("\"stream\"") != std::string::npos &&
               request.find("true") != std::string::npos) {
      body = "data: {\"id\":\"chatcmpl-fake\",\"object\":\"chat.completion.chunk\",\"created\":0,\"model\":\"fake\",\"choices\":[{\"index\":0,\"delta\":{\"role\":\"assistant\"},\"finish_reason\":null}]}\n\n"
             "data: {\"id\":\"chatcmpl-fake\",\"object\":\"chat.completion.chunk\",\"created\":0,\"model\":\"fake\",\"choices\":[{\"index\":0,\"delta\":{\"content\":\"protocol test\"},\"finish_reason\":null}]}\n\n"
             "data: {\"id\":\"chatcmpl-fake\",\"object\":\"chat.completion.chunk\",\"created\":0,\"model\":\"fake\",\"choices\":[{\"index\":0,\"delta\":{},\"finish_reason\":\"stop\"}]}\n\n"
             "data: [DONE]\n\n";
    } else {
      body = "{\"id\":\"chatcmpl-fake\",\"object\":\"chat.completion\",\"created\":0,\"model\":\"fake\",\"choices\":[{\"index\":0,\"message\":{\"role\":\"assistant\",\"content\":\"protocol test\"},\"finish_reason\":\"stop\"}],\"usage\":{\"prompt_tokens\":1,\"completion_tokens\":2,\"total_tokens\":3}}";
    }
    bool stream = request.find("\"stream\"") != std::string::npos &&
                  request.find("true") != std::string::npos;
    std::string content_type = stream ? "text/event-stream" : "application/json";
    std::string response = "HTTP/1.1 200 OK\r\nContent-Type: " + content_type +
      "\r\nContent-Length: " + std::to_string(body.size()) +
      "\r\nConnection: close\r\n\r\n" + body;
    size_t offset = 0;
    while (offset < response.size()) {
      long long n = neurx_net_write(fd, response.data() + offset, response.size() - offset);
      if (n <= 0) break;
      offset += static_cast<size_t>(n);
    }
    neurx_net_close(fd);
  }
  neurx_net_close(listener);
  return 0;
}
