// kestrel_dis: a swarm scenario on a DIS network (IEEE 1278.1-2012, protocol version 7), so
// military simulations such as VBS4, MAK VR-Forces or AFSIM see Kestrel's drones and Kestrel's
// drones see theirs.
//
//   kestrel_dis scenarios/track_vehicles.cfg [--seed N] [--out DIR] [--set key=value]...
//               [--send host:port] [--listen addr:port] [--exercise N] [--site N] [--application N]
//               [--entity-type kind.domain.country.category.subcategory.specific.extra]
//               [--rate Hz] [--speed x] [--seconds N] [--origin lat,lon,alt]
//
// Outbound: one Entity State PDU per drone at --rate (default 5 Hz) to --send (default
// 127.0.0.1:3000, DIS's usual port; a broadcast address such as 192.168.1.255 works too), from
// --site and --application (default 1, 1), entity numbers 1, 2, ... in drone order, typed as a
// SISO-REF-010 unmanned air vehicle (1.2.225.50.0.0.0) unless --entity-type says otherwise. The
// truth goes out: ECEF position, velocity and acceleration, with dead-reckoning algorithm 5
// (FVW) so the receiver can extrapolate, and Euler angles from the ECEF frame. NED is placed on
// the earth at --origin (default: the scenario's utm_origin), as Remote ID places it. The
// scenario's platforms follow the drones, numbered on after them, each with its own kind's
// entity type (platform.hpp) and its side as the force: blue friendly (country 225), red
// opposing and neutral neutral (country 0, other), marked with its kind and number.
//
// Inbound: Entity State PDUs on --listen (default 127.0.0.1:3000: DIS has no authentication, so
// listen wider only on a closed exercise network) from any other site or application in the
// same exercise. Air platforms become the scenario's non-cooperative intruder, seen by the
// drones only through their own sensor tracks (the one nearest a flying drone: the swarm models
// one); land platforms not on the drones' (friendly) side take the place of a track mission's
// ground vehicles, in entity ID order. Both are dead-reckoned between PDUs and dropped after 12 s without one (DIS's default
// 5 s heartbeat times its 2.4 timeout multiplier).
//
// Writes swarm.json and dis.csv (every PDU sent and received, with its NED position). Paced at
// --speed times real time (default 1; 0 runs flat out). Exit status 2: invalid input.
//
// Entity State only: no HLA RTI, and no Fire or Detonation PDUs, so a sam platform's engagements
// stay inside Kestrel (a downed drone goes out as destroyed).

#include <algorithm>
#include <cctype>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <iterator>
#include <limits>
#include <map>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

#ifdef _WIN32
#define NOMINMAX
#include <winsock2.h>
#include <ws2tcpip.h>
using Socket = SOCKET;
#else
#include <arpa/inet.h>
#include <netinet/in.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <unistd.h>
using Socket = int;
constexpr Socket INVALID_SOCKET = -1;
#endif

#include "kestrel/config.hpp"
#include "kestrel/dis.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/simulation.hpp"
#include "kestrel/swarm.hpp"

namespace fs = std::filesystem;
using namespace kestrel;

namespace {

constexpr double kTimeout = 12.0;  // s without a PDU before a remote entity is dropped
constexpr std::size_t kMostRemote = 1000;  // entities at once: anyone can send them, under any number

std::vector<double> split(const std::string& s, char sep, std::size_t n, const std::string& what) {
  std::vector<double> out;
  std::stringstream in(s);
  for (std::string part; std::getline(in, part, sep);) out.push_back(std::stod(part));
  if (out.size() != n) throw std::invalid_argument(what + " wants " + std::to_string(n) + " numbers: " + s);
  return out;
}

int inRange(const std::string& v, int lo, int hi, const std::string& what) {
  const int x = std::stoi(v);
  if (x < lo || x > hi) throw std::invalid_argument(what + " must be " + std::to_string(lo) + " to " + std::to_string(hi));
  return x;
}

sockaddr_in address(const std::string& spec, const std::string& what) {
  const std::size_t colon = spec.rfind(':');
  if (colon == std::string::npos) throw std::invalid_argument(what + " wants host:port");
  sockaddr_in a{};
  a.sin_family = AF_INET;
  a.sin_port = htons(static_cast<std::uint16_t>(inRange(spec.substr(colon + 1), 0, 65535, what + " port")));
  if (inet_pton(AF_INET, spec.substr(0, colon).c_str(), &a.sin_addr) != 1) throw std::invalid_argument(what + " wants an IPv4 address");
  return a;
}

// A remote entity as last heard, in NED, and where it has dead-reckoned to by time t.
struct Remote {
  dis::EntityState pdu;
  Vec3 p, v, a;
  double heard = 0.0;
  Vec3 at(double t) const {
    const double dt = t - heard;
    const bool accel = pdu.dead_reckoning == 4 || pdu.dead_reckoning == 5;  // world-frame acceleration
    // shortcut: body-frame algorithms (6-9) are extrapolated without their acceleration; rotate it by orientation if a federate sends them.
    return p + v * dt + (accel ? Vec3(0.5 * a * dt * dt) : Vec3::Zero());
  }
};

}  // namespace

int main(int argc, char** argv) {
  bool validating = true;
  try {
    std::string scenario_path, send_spec = "127.0.0.1:3000", listen_spec = "127.0.0.1:3000", origin_spec;
    fs::path out_dir = ".";
    std::uint64_t seed = 1;
    std::vector<std::string> overrides;
    int exercise = 1, site = 1, application = 1;
    dis::EntityType type = dis::kUav;
    double rate = 5.0, speed = 1.0, seconds = 0.0;
    for (int i = 1; i < argc; ++i) {
      const std::string arg = argv[i];
      auto value = [&]() -> std::string {
        if (i + 1 >= argc) throw std::invalid_argument(arg + " needs a value");
        return argv[++i];
      };
      if (arg == "--seed") seed = std::stoull(value());
      else if (arg == "--out") out_dir = value();
      else if (arg == "--set") overrides.push_back(value());
      else if (arg == "--send") send_spec = value();
      else if (arg == "--listen") listen_spec = value();
      else if (arg == "--exercise") exercise = inRange(value(), 1, 255, "--exercise");
      else if (arg == "--site") site = inRange(value(), 1, 65534, "--site");
      else if (arg == "--application") application = inRange(value(), 1, 65534, "--application");
      else if (arg == "--rate") rate = std::stod(value());
      else if (arg == "--speed") speed = std::stod(value());
      else if (arg == "--seconds") seconds = std::stod(value());
      else if (arg == "--origin") origin_spec = value();
      else if (arg == "--entity-type") {
        const auto f = split(value(), '.', 7, "--entity-type");
        for (std::size_t j = 0; j < f.size(); ++j) {
          if (f[j] < 0 || f[j] > (j == 2 ? 65535 : 255) || f[j] != std::floor(f[j])) {
            throw std::invalid_argument("--entity-type fields are whole numbers 0 to 255 (country: 0 to 65535)");
          }
        }
        type = {static_cast<std::uint8_t>(f[0]), static_cast<std::uint8_t>(f[1]), static_cast<std::uint16_t>(f[2]), static_cast<std::uint8_t>(f[3]),
                static_cast<std::uint8_t>(f[4]), static_cast<std::uint8_t>(f[5]), static_cast<std::uint8_t>(f[6])};
      } else if (!arg.empty() && arg[0] != '-' && scenario_path.empty()) {
        scenario_path = arg;
      } else {
        throw std::invalid_argument("usage: kestrel_dis <scenario.cfg> [--seed N] [--out DIR] [--set key=value]... [--send host:port] "
                                    "[--listen addr:port] [--exercise N] [--site N] [--application N] [--entity-type k.d.c.c.s.s.e] "
                                    "[--rate Hz] [--speed x] [--seconds N] [--origin lat,lon,alt]");
      }
    }
    if (scenario_path.empty()) throw std::invalid_argument("missing scenario file");
    if (!(rate > 0.0) || !(speed >= 0.0) || !(seconds >= 0.0)) throw std::invalid_argument("--rate must be above 0, --speed and --seconds 0 or more");
    Config config = Config::load(scenario_path);
    for (const auto& o : overrides) config.set(o);
    const Scenario scenario = Scenario::fromConfig(config);
    if (scenario.agents < 2) throw std::invalid_argument("swarm scenarios need agents >= 2");
    GeoOrigin origin{scenario.utm_origin[0], scenario.utm_origin[1], scenario.utm_origin[2]};
    if (!origin_spec.empty()) {
      const auto o = split(origin_spec, ',', 3, "--origin");
      origin = {o[0], o[1], o[2]};
    }
#ifdef _WIN32
    WSADATA wsa;
    if (WSAStartup(MAKEWORD(2, 2), &wsa) != 0) throw std::runtime_error("WSAStartup failed");
#endif
    const sockaddr_in to = address(send_spec, "--send"), local = address(listen_spec, "--listen");
    const Socket udp = socket(AF_INET, SOCK_DGRAM, 0);
    const int on = 1;
    if (udp == INVALID_SOCKET || bind(udp, reinterpret_cast<const sockaddr*>(&local), sizeof(local)) != 0) {
      throw std::runtime_error("cannot bind UDP " + listen_spec);
    }
    setsockopt(udp, SOL_SOCKET, SO_BROADCAST, reinterpret_cast<const char*>(&on), sizeof(on));
    fs::create_directories(out_dir);
    std::ofstream log(out_dir / "dis.csv"), json(out_dir / "swarm.json");
    if (!log || !json) throw std::runtime_error("cannot write to " + out_dir.string());
    log << "t,direction,site,application,entity,north,east,down\n" << std::fixed << std::setprecision(4);
    validating = false;

    SwarmWorld world(scenario, seed);
    double next_send = 0.0;
    std::map<dis::EntityId, Remote> remote;
    std::map<dis::EntityId, std::size_t> vehicle;  // which of the track mission's vehicles each ground entity is
    std::size_t sent = 0, received = 0;
    const auto wall0 = std::chrono::steady_clock::now();
    for (;;) {
      const double t = world.time();
      if (seconds > 0.0 && t >= seconds) break;

      for (;;) {  // every datagram that has arrived
        fd_set set;
        FD_ZERO(&set);
        FD_SET(udp, &set);
        timeval none{};
        if (select(static_cast<int>(udp + 1), &set, nullptr, nullptr, &none) <= 0) break;
        std::uint8_t buf[1500];
        const int n = recv(udp, reinterpret_cast<char*>(buf), sizeof(buf), 0);
        if (n <= 0) break;  // Windows reports an earlier datagram to a closed port here: nothing to read
        const auto e = dis::decode(buf, static_cast<std::size_t>(n));
        if (!e || e->exercise != exercise || (e->id.site == site && e->id.application == application)) continue;
        if (e->type.kind != dis::kPlatform || (e->type.domain != dis::kAir && e->type.domain != dis::kLand)) continue;
        if (e->type.domain == dis::kLand && e->force == dis::kFriendly) continue;  // the drones' own side: not a target
        // Platform appearance: bits 3 and 4 are the damage (3: destroyed), bit 23 says it has been taken out of the exercise.
        if ((e->appearance >> 3 & 3) == 3 || (e->appearance >> 23 & 1) == 1) {
          remote.erase(e->id);
          continue;
        }
        // Unauthenticated input: only places near the earth's surface (sea floor to low orbit), at plausible speeds.
        const double radius = e->location.norm();
        if (!(radius > 6.3e6 && radius < 7.0e6)) continue;
        const auto g = dis::ecefToGeodetic(e->location);
        const Mat3 r = dis::nedToEcef(g[0], g[1]).transpose();
        const Remote rm{*e, origin.toNed(g[0], g[1], g[2]), r * e->velocity, r * e->acceleration, t};
        if (!rm.p.allFinite() || !(rm.v.norm() < 1e4) || !(rm.a.norm() < 1e3)) continue;  // m/s, m/s^2: nothing flies faster
        if (remote.size() >= kMostRemote && remote.count(e->id) == 0) continue;
        remote[e->id] = rm;
        ++received;
        log << t << ",rx," << e->id.site << ',' << e->id.application << ',' << e->id.entity << ',' << rm.p.x() << ',' << rm.p.y() << ',' << rm.p.z() << '\n';
      }
      for (auto it = remote.begin(); it != remote.end();) it = t - it->second.heard > kTimeout ? remote.erase(it) : std::next(it);

      // Hand them to the swarm: the air entity nearest a flying drone, and the ground vehicles.
      std::vector<double> intruder;
      // A ground vehicle keeps its number while it is there: another one leaving must not move it.
      for (auto it = vehicle.begin(); it != vehicle.end();) it = remote.count(it->first) == 0 ? vehicle.erase(it) : std::next(it);
      std::vector<char> taken(world.vehicles().size(), 0);
      for (const auto& [id, number] : vehicle) taken[number] = 1;
      std::vector<Vec2> ground(taken.size(), Vec2::Constant(std::numeric_limits<double>::quiet_NaN()));
      double nearest = std::numeric_limits<double>::infinity();
      for (const auto& [id, rm] : remote) {
        const Vec3 p = rm.at(t);
        if (rm.pdu.type.domain == dis::kLand) {
          if (vehicle.count(id) == 0) {
            const auto free = std::find(taken.begin(), taken.end(), 0);
            if (free == taken.end()) continue;  // the mission has no more vehicles
            *free = 1;
            vehicle[id] = static_cast<std::size_t>(free - taken.begin());
          }
          ground[vehicle[id]] = p.head<2>();
          continue;
        }
        for (int i = 0; i < world.agents(); ++i) {
          if (!world.alive(i) || world.agent(i).done()) continue;
          const double d = (world.agent(i).truth().p - p).norm();
          if (d >= nearest) continue;
          nearest = d;
          // From now on, straight and level at its velocity (the swarm's intruder model) until the next tick.
          intruder = {p.x(), p.y(), -p.z(), rm.v.x(), rm.v.y(), t};
        }
      }
      // The scenario's own, while no federate flies one. The scenario's aircraft platforms are tracked besides it.
      world.setIntruder(intruder.empty() ? scenario.intruder : intruder);
      world.placeVehicles(ground);

      if (t + 1e-9 >= next_send) {
        next_send += 1.0 / rate;
        // One entity, `entity` from 1, at NED position p with body-to-NED attitude q.
        auto emit = [&](int entity, const Vec3& p, const Vec3& v, const Vec3& a, const Quat& q, dis::EntityState e) {
          const auto g = origin.toGeo(p);
          const Mat3 r = dis::nedToEcef(g[0], g[1]);
          e.exercise = static_cast<std::uint8_t>(exercise);
          e.timestamp = dis::timestamp(t);
          e.id = {static_cast<std::uint16_t>(site), static_cast<std::uint16_t>(application), static_cast<std::uint16_t>(entity)};
          e.location = dis::toEcef(origin, p);
          e.velocity = r * v;
          e.acceleration = r * a;
          e.orientation = dis::eulerAngles(q, g[0], g[1]);
          const auto b = dis::encode(e);
          sendto(udp, reinterpret_cast<const char*>(b.data()), static_cast<int>(b.size()), 0, reinterpret_cast<const sockaddr*>(&to), sizeof(to));
          ++sent;
          log << t << ",tx," << site << ',' << application << ',' << entity << ',' << p.x() << ',' << p.y() << ',' << p.z() << '\n';
        };
        for (int i = 0; i < world.agents(); ++i) {
          const TruthState& x = world.agent(i).truth();
          dis::EntityState e;
          e.type = type;
          e.appearance = world.alive(i) ? 0u : 3u << 3;  // damage: destroyed
          e.marking = "KESTREL" + std::to_string(i + 1);
          emit(i + 1, x.p, x.v, x.a, x.q, e);
        }
        const auto& platforms = world.platforms();
        for (std::size_t q = 0; q < platforms.size(); ++q) {
          const Platform& p = platforms[q];
          const bool blue = p.side == "blue";
          const auto& t = p.spec().dis;  // validated to fit each field
          dis::EntityState e;
          e.force = blue ? dis::kFriendly : p.side == "red" ? dis::kOpposing : dis::kNeutral;
          e.type = {static_cast<std::uint8_t>(t[0]), static_cast<std::uint8_t>(t[1]), static_cast<std::uint16_t>(t[2] >= 0 ? t[2] : blue ? 225 : 0),
                    static_cast<std::uint8_t>(t[3]), static_cast<std::uint8_t>(t[4]), static_cast<std::uint8_t>(t[5]), static_cast<std::uint8_t>(t[6])};
          e.marking = p.kind + std::to_string(q + 1);
          std::transform(e.marking.begin(), e.marking.end(), e.marking.begin(), [](unsigned char c) { return static_cast<char>(std::toupper(c)); });
          emit(world.agents() + 1 + static_cast<int>(q), p.p, p.v, Vec3::Zero(), Quat(Eigen::AngleAxisd(p.heading, Vec3::UnitZ())), e);
        }
      }

      if (!world.step()) break;
      if (speed > 0.0) {
        std::this_thread::sleep_until(wall0 + std::chrono::duration_cast<std::chrono::steady_clock::duration>(std::chrono::duration<double>(world.time() / speed)));
      }
    }
    world.writeJson(json);
    std::cout << scenario.name << " seed=" << seed << " t=" << world.time() << "s pdus_sent=" << sent << " pdus_received=" << received << "\n";
    return 0;
  } catch (const std::exception& e) {
    std::cerr << "kestrel_dis: " << e.what() << "\n";
    return validating ? 2 : 1;
  }
}
