// kestrel_pilot: Kestrel as the pilot of a real autopilot, over MAVLink (kestrel/companion.hpp).
//
//   kestrel_pilot --connect /dev/ttyUSB0 --baud 921600 --plan survey.cfg
//   kestrel_pilot --connect udpin:127.0.0.1:14540 --plan survey.cfg [--check]
//
// It runs on a computer aboard (or on the ground) next to PX4 or ArduCopter, which keep flying
// the aircraft. Kestrel never arms it and never takes control: take off, hover over the launch
// point and switch to Offboard (PX4) or Guided (ArduCopter) yourself, and the mission starts
// then. Any other flight mode stops Kestrel at once. If this program stops, the autopilot's own
// failsafe for lost offboard control takes over, so set and test that first (PX4: COM_OF_LOSS_T,
// COM_OBL_RC_ACT).
//
// Anything that can reach a network link can command the aircraft and feed this program false
// positions. So a network address other than this computer's own needs --signing-key FILE (the
// same 32-byte key as the autopilot's, in hex; unsigned messages are then ignored) or an explicit
// --allow-unsigned.
//
// --check only connects, runs the checks and prints the plan. --takeoff arms and takes off by
// itself; it is for simulators and refused without --simulator, which also makes the flight run on
// the aircraft's own clock, however fast the simulation goes.
//
// This has flown simulated aircraft only. Try it first in PX4's or ArduPilot's simulator with your
// plan, then with propellers off, then over open ground with a second person watching.

#include <algorithm>
#include <chrono>
#include <csignal>
#include <cstdio>
#include <fstream>
#include <iterator>
#include <optional>
#include <stdexcept>
#include <string>
#include <vector>

#include "sockets.hpp"
#ifndef _WIN32
#include <cerrno>
#include <fcntl.h>
#include <netdb.h>
#include <termios.h>
#endif

#include "kestrel/companion.hpp"

using namespace kestrel;
namespace mav = kestrel::mavlink;

namespace {

volatile std::sig_atomic_t stopped = 0;

double wallTime() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }

void say(const std::string& line) {
  std::printf("%s\n", line.c_str());
  std::fflush(stdout);
}

sockaddr_in resolve(const std::string& host, int port) {
  addrinfo hints{}, *found = nullptr;
  hints.ai_family = AF_INET;
  if (getaddrinfo(host.c_str(), nullptr, &hints, &found) != 0 || !found) throw std::invalid_argument("cannot find the address " + host);
  sockaddr_in a = *reinterpret_cast<const sockaddr_in*>(found->ai_addr);
  freeaddrinfo(found);
  a.sin_port = htons(static_cast<std::uint16_t>(port));
  return a;
}

// A UDP socket, a TCP connection or a serial port.
class Link {
 public:
  Link(const LinkAddress& a, int baud) : kind_(a.kind) {
    if (kind_ == LinkAddress::Kind::Serial) {
      openSerial(a.host, baud);
      return;
    }
    startSockets();
    const sockaddr_in at = resolve(a.host, a.port);
    socket_ = socket(AF_INET, kind_ == LinkAddress::Kind::Tcp ? SOCK_STREAM : SOCK_DGRAM, 0);
    const auto* address = reinterpret_cast<const sockaddr*>(&at);
    // A connected UDP socket hears only the address it sends to.
    const int failed = kind_ == LinkAddress::Kind::UdpIn ? bind(socket_, address, sizeof(at)) : connect(socket_, address, sizeof(at));
    if (socket_ == INVALID_SOCKET || failed != 0) throw std::runtime_error("cannot open " + a.host + ':' + std::to_string(a.port));
  }
  ~Link() {
    if (socket_ != INVALID_SOCKET) closeSocket(socket_);
#ifdef _WIN32
    if (serial_ != INVALID_HANDLE_VALUE) CloseHandle(serial_);
#endif
  }
  Link(const Link&) = delete;
  Link& operator=(const Link&) = delete;

  bool datagrams() const { return kind_ == LinkAddress::Kind::UdpIn || kind_ == LinkAddress::Kind::UdpOut; }
  void answer() { peer_ = from_; }  // a listening socket sends to whoever sent the last bytes

  // What arrives within `seconds`: how many bytes, 0 for none. Throws once the link has closed.
  std::size_t read(std::uint8_t* out, std::size_t size, double seconds) {
#ifdef _WIN32
    if (serial_ != INVALID_HANDLE_VALUE) {
      DWORD n = 0;  // waits up to its own 10 ms
      if (!ReadFile(serial_, out, static_cast<DWORD>(size), &n, nullptr)) throw std::runtime_error("the serial port closed");
      return n;
    }
#endif
    fd_set set;
    FD_ZERO(&set);
    FD_SET(socket_, &set);
    timeval tv{};
    tv.tv_usec = static_cast<decltype(tv.tv_usec)>(std::clamp(seconds, 0.0, 0.5) * 1e6);
    if (select(static_cast<int>(socket_ + 1), &set, nullptr, nullptr, &tv) <= 0) return 0;
    if (datagrams()) {
      socklen_t length = sizeof(from_);
      const auto n = recvfrom(socket_, reinterpret_cast<char*>(out), static_cast<int>(size), 0, reinterpret_cast<sockaddr*>(&from_), &length);
      return n > 0 ? static_cast<std::size_t>(n) : 0;  // an error is an earlier packet nobody was there to receive
    }
#ifndef _WIN32
    if (kind_ == LinkAddress::Kind::Serial) {
      const auto n = ::read(socket_, out, size);
      if (n == 0 || (n < 0 && errno != EAGAIN && errno != EINTR)) throw std::runtime_error("the serial port closed");
      return n > 0 ? static_cast<std::size_t>(n) : 0;
    }
#endif
    const auto n = recv(socket_, reinterpret_cast<char*>(out), static_cast<int>(size), 0);
    if (n <= 0) throw std::runtime_error("the connection closed");
    return static_cast<std::size_t>(n);
  }

  // Best effort: a frame that does not fit now is lost, and the next one is due in 50 ms.
  void write(const std::vector<std::uint8_t>& b) {
    const char* data = reinterpret_cast<const char*>(b.data());
    const int size = static_cast<int>(b.size());
    if (kind_ == LinkAddress::Kind::UdpIn) {
      if (peer_) sendto(socket_, data, size, 0, reinterpret_cast<const sockaddr*>(&*peer_), sizeof(*peer_));
    } else if (kind_ != LinkAddress::Kind::Serial) {
      (void)send(socket_, data, size, MSG_NOSIGNAL);
    } else {
#ifdef _WIN32
      DWORD n = 0;
      WriteFile(serial_, data, static_cast<DWORD>(size), &n, nullptr);
#else
      if (::write(socket_, data, b.size()) < 0 && errno != EAGAIN && errno != EINTR) throw std::runtime_error("the serial port closed");
#endif
    }
  }

 private:
#ifdef _WIN32
  void openSerial(const std::string& device, int baud) {
    serial_ = CreateFileA(("\\\\.\\" + device).c_str(), GENERIC_READ | GENERIC_WRITE, 0, nullptr, OPEN_EXISTING, 0, nullptr);
    if (serial_ == INVALID_HANDLE_VALUE) throw std::runtime_error("cannot open " + device);
    DCB d{};
    d.DCBlength = sizeof(d);
    GetCommState(serial_, &d);
    d.BaudRate = static_cast<DWORD>(baud), d.ByteSize = 8, d.Parity = NOPARITY, d.StopBits = ONESTOPBIT, d.fBinary = TRUE;
    d.fOutxCtsFlow = d.fOutxDsrFlow = d.fOutX = d.fInX = FALSE;
    COMMTIMEOUTS t{MAXDWORD, MAXDWORD, 10, 0, 50};  // read what is there, or wait 10 ms for the first byte
    if (!SetCommState(serial_, &d) || !SetCommTimeouts(serial_, &t)) throw std::runtime_error(device + " does not take " + std::to_string(baud) + " baud");
  }
  HANDLE serial_ = INVALID_HANDLE_VALUE;
#else
  void openSerial(const std::string& device, int baud) {
    socket_ = open(device.c_str(), O_RDWR | O_NOCTTY | O_NONBLOCK);
    termios t{};
    if (socket_ < 0 || tcgetattr(socket_, &t) != 0) throw std::runtime_error("cannot open " + device);
    cfmakeraw(&t);
    t.c_cflag |= CLOCAL | CREAD;
    t.c_cflag &= ~static_cast<tcflag_t>(CRTSCTS | CSTOPB);
    const speed_t speed = rate(baud);
    if (speed == B0 || cfsetispeed(&t, speed) != 0 || cfsetospeed(&t, speed) != 0 || tcsetattr(socket_, TCSANOW, &t) != 0)
      throw std::runtime_error(device + " does not take " + std::to_string(baud) + " baud");
  }
  static speed_t rate(int baud) {
    switch (baud) {
      case 57600: return B57600;
      case 115200: return B115200;
      case 230400: return B230400;
#ifdef B460800
      case 460800: return B460800;
      case 500000: return B500000;
      case 921600: return B921600;
      case 1500000: return B1500000;
#endif
      default: return B0;
    }
  }
#endif

  LinkAddress::Kind kind_;
  Socket socket_ = INVALID_SOCKET;  // the serial port's descriptor too, on POSIX
  sockaddr_in from_{};
  std::optional<sockaddr_in> peer_;
};

struct Options {
  std::string connect, plan, signing_key;
  int baud = 921600;
  bool check = false, takeoff = false, simulator = false, allow_unsigned = false;
};

Options parse(int argc, char** argv) {
  Options o;
  for (int i = 1; i < argc; ++i) {
    const std::string a = argv[i];
    auto value = [&]() -> std::string {
      if (i + 1 >= argc) throw std::invalid_argument(a + " needs a value");
      return argv[++i];
    };
    if (a == "--connect") o.connect = value();
    else if (a == "--baud") o.baud = std::stoi(value());
    else if (a == "--plan") o.plan = value();
    else if (a == "--signing-key") o.signing_key = value();
    else if (a == "--check") o.check = true;
    else if (a == "--takeoff") o.takeoff = true;
    else if (a == "--simulator") o.simulator = true;
    else if (a == "--allow-unsigned") o.allow_unsigned = true;
    else throw std::invalid_argument("unknown option " + a);
  }
  if (o.connect.empty() || o.plan.empty()) throw std::invalid_argument("--connect and --plan are needed");
  if (!parseLinkAddress(o.connect).local() && o.signing_key.empty() && !o.allow_unsigned)
    throw std::invalid_argument("anyone who reaches this network link could command the aircraft: use --signing-key, or --allow-unsigned if you accept that");
  if (o.takeoff && !o.simulator)
    throw std::invalid_argument("--takeoff arms the motors, so it needs --simulator. On a real aircraft, take off yourself");
  return o;
}

int run(const Options& o) {
  std::ifstream file(o.plan, std::ios::binary);
  if (!file) throw std::invalid_argument("cannot read " + o.plan);
  const std::string plan{std::istreambuf_iterator<char>(file), {}};
  std::array<std::uint8_t, 32> key{};
  if (!o.signing_key.empty()) key = mav::readSigningKey(o.signing_key);

  Link link(parseLinkAddress(o.connect), o.baud);
  Companion craft(plan, [&](const std::vector<std::uint8_t>& b) { link.write(b); }, say, o.simulator ? 255 : 1, o.signing_key.empty() ? nullptr : &key);
  mav::Parser parser;
  const double began = wallTime();
  double sim_time = 0.0, beat = -1.0;
  const auto now = [&] { return o.simulator ? sim_time : wallTime() - began; };

  // Listen for `seconds`, and beat once a second.
  const auto pump = [&](double seconds) {
    const double end = wallTime() + seconds;
    do {
      if (const double t = wallTime() - began; t - beat >= 1.0) beat = t, craft.heartbeat(now());
      std::uint8_t in[4096];
      const std::size_t n = link.read(in, sizeof(in), end - wallTime());
      if (link.datagrams() && n > 0) parser.clear();  // whole frames per datagram: none pieced together from two senders
      parser.feed(in, n);
      if (n > 0 && !craft.known()) link.answer();  // before take(), which asks a new aircraft for its telemetry
      bool ours = false;
      while (const auto f = parser.next()) {
        if (!craft.take(*f, now())) continue;
        ours = true;
        if (f->msgid == mav::Attitude::kId || f->msgid == mav::LocalPositionNed::kId || f->msgid == mav::GlobalPositionInt::kId) {
          std::uint32_t boot_ms = 0;  // the first field of each
          mav::Reader{f->payload}(boot_ms);
          sim_time = std::max(sim_time, boot_ms / 1e3);
        }
      }
      if (ours) link.answer();
    } while (!stopped && wallTime() < end);
  };

  while (!stopped && !craft.missing(now()).empty()) {
    if (wallTime() - began > 15.0) throw std::runtime_error("no " + craft.missing(now()) + " from the aircraft");
    pump(0.05);
  }
  if (stopped) return 1;
  say(craft.summary(now()));
  const auto wrong = craft.checks(now());
  for (const std::string& line : wrong) say("NOT READY: " + line);
  if (!wrong.empty() || o.check) return wrong.empty() ? 0 : 1;

  if (o.takeoff) {
    for (const double start = wallTime(); !craft.takeoff(wallTime(), std::min(craft.pilot().altitude(), 10.0)); pump(0.05))
      if (stopped || wallTime() - start > 90.0) throw std::runtime_error("the takeoff did not finish");
  } else {
    say("Take off, hover over the launch point and select Offboard (PX4) or Guided (ArduCopter).");
  }
  const double turn = o.simulator ? 0.01 : 0.05;  // s: 20 setpoints a second, more when time may run fast
  std::string why;
  try {
    while (!stopped && craft.step(now())) pump(turn);
  } catch (const std::exception& e) {  // the link closed, say
    why = std::string(": ") + e.what();
  }
  if (craft.done()) return 0;
  say("Stopped" + why + ". The autopilot's failsafe takes over.");
  return 1;
}

}  // namespace

int main(int argc, char** argv) {
  std::signal(SIGINT, [](int) { stopped = 1; });
  std::signal(SIGTERM, [](int) { stopped = 1; });
  try {
    return run(parse(argc, argv));
  } catch (const std::invalid_argument& e) {
    std::fprintf(stderr, "kestrel_pilot: %s\n", e.what());
    return 2;
  } catch (const std::exception& e) {
    say(std::string("NOT READY: ") + e.what());
    return 1;
  }
}
