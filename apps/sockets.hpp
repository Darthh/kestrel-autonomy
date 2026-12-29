#pragma once

// What Windows and POSIX sockets call differently, for the programs that speak MAVLink.
#include <cstdint>
#include <stdexcept>
#include <string>

#ifdef _WIN32
#define NOMINMAX
#include <winsock2.h>
#include <ws2tcpip.h>
using Socket = SOCKET;
inline void closeSocket(Socket s) { closesocket(s); }
constexpr int MSG_NOSIGNAL = 0;
#else
#include <arpa/inet.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <unistd.h>
using Socket = int;
constexpr Socket INVALID_SOCKET = -1;
inline void closeSocket(Socket s) { close(s); }
#endif

// Call once before using sockets.
inline void startSockets() {
#ifdef _WIN32
  WSADATA wsa;
  if (WSAStartup(MAKEWORD(2, 2), &wsa) != 0) throw std::runtime_error("WSAStartup failed");
#endif
}

inline sockaddr_in ipv4(const std::string& host, int port, const char* what) {
  if (port < 0 || port > 65535) throw std::invalid_argument(std::string(what) + " port must be 0..65535");
  sockaddr_in a{};
  a.sin_family = AF_INET;
  a.sin_port = htons(static_cast<std::uint16_t>(port));
  if (inet_pton(AF_INET, host.c_str(), &a.sin_addr) != 1) throw std::invalid_argument(std::string(what) + " wants an IPv4 address");
  return a;
}
