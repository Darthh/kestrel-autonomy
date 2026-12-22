// kestrel_mavlink: Kestrel's physics as a PX4 simulator, over the MAVLink HIL protocol that
// Gazebo Classic and jMAVSim speak to PX4's simulator_mavlink module.
//
// Listens on TCP (4560, which PX4 SITL connects to), then steps in lockstep at 250 Hz: sends
// HIL_SENSOR (IMU, magnetometer, barometer), HIL_GPS at the scenario's GPS rate and
// HIL_STATE_QUATERNION (ground truth) at 25 Hz, then waits for HIL_ACTUATOR_CONTROLS and puts
// the motor outputs straight onto Kestrel's rotor model. Optionally streams HEARTBEAT, ATTITUDE
// and GLOBAL_POSITION_INT over UDP so a ground station can watch the truth.
//
//   kestrel_mavlink [--scenario file.cfg] [--listen 127.0.0.1] [--port 4560] [--speed 1] [--seconds N] [--seed N]
//                   [--origin lat,lon,alt] [--mag north,east,down] [--gcs host:port] [--log truth.csv]
//   kestrel_mavlink --examples     one frame of each message with fixed values (pymavlink cross-check)
//   kestrel_mavlink --autopilot [--scenario file.cfg] [--gcs host:port] [--listen 127.0.0.1] [--port N] [--speed 1]
//                   [--seconds N] [--seed N] [--origin lat,lon,alt] [--signing-key file]
//
// --autopilot: Kestrel's own stack (navigation filter, behavior tree, controller) flies instead,
// and a ground station plans and commands it over MAVLink on UDP: QGroundControl listens on
// 14550, the default --gcs, and replies to the port this end binds (--port, default any). The
// vehicle sends HEARTBEAT and SYS_STATUS at 1 Hz and ATTITUDE and GLOBAL_POSITION_INT (the
// navigation estimate, not the truth) at 10 Hz, and LANDING_TARGET with the precision-landing
// camera's latest sighting when the scenario has one (landing_target). It accepts the mission
// protocol (upload, download, clear) with NAV_TAKEOFF, NAV_WAYPOINT, NAV_LAND and NAV_RETURN_TO_LAUNCH items, and
// COMMAND_LONG arm/disarm, NAV_TAKEOFF (param7: altitude above mean sea level), MISSION_START,
// NAV_RETURN_TO_LAUNCH and NAV_LAND. A flight plan becomes the scenario keys waypoints and
// mission_end, printed at launch so kestrel_sim can replay the flight. The vehicle waits on its
// pad, its simulation not yet started, until it is armed and told to take off or start the
// mission. Without --signing-key, message signatures are not checked, which is why it binds
// loopback unless told otherwise. With --signing-key (a file holding the 32-byte key as 64 hex
// digits) it signs what it sends and requires MAVLink 2 signing on what it reads: an unsigned,
// badly signed or replayed frame is dropped, logged, and counted in SYS_STATUS (errors_comm: all,
// errors_count1: unsigned, errors_count2: bad signature, errors_count3: replay), and only a
// correctly signed sender becomes the ground station it answers.
//
// Motor mapping. PX4's quad X (CA_ROTOR*, none_iris/gazebo-classic_iris airframes): output 0 front
// right CCW, 1 rear left CCW, 2 front left CW, 3 rear right CW. Kestrel's rotor i sits at
// pi/4 + i pi/2 clockwise from the nose, even rotors CCW: 0 front right CCW, 1 rear right CW,
// 2 rear left CCW, 3 front left CW. So Kestrel rotor i takes PX4 output kPx4Output[i]. A motor
// output (0..1) is the fraction of the rotor's maximum thrust (PX4's linear THR_MDL_FAC = 0 model).

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <map>
#include <memory>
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
static void closeSocket(Socket s) { closesocket(s); }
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
static void closeSocket(Socket s) { close(s); }
#endif

#include "kestrel/config.hpp"
#include "kestrel/mavlink.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/simulation.hpp"
#include "kestrel/vehicle.hpp"

using namespace kestrel;
namespace mav = kestrel::mavlink;

namespace {

constexpr double kStep = 0.004;  // s: 250 Hz, PX4's IMU_INTEG_RATE for simulators
constexpr int kPx4Output[4] = {0, 3, 1, 2};
constexpr std::uint8_t kSysId = 42, kCompId = 1;  // not PX4's 1, so a ground station sees two systems
constexpr double kEarthRadius = 6378137.0;
constexpr double kGpsSigmaH = 0.3, kGpsSigmaV = 0.5, kGpsVelSigma = 0.05;  // m, m/s

struct Options {
  std::string scenario;
  std::string listen = "127.0.0.1";  // loopback unless PX4 runs on another machine: the link has no authentication
  int port = 0;  // 0: 4560 for PX4, any free port with --autopilot
  double speed = 1.0;    // x real time once PX4 is flying; 0 = as fast as PX4 keeps up
  double seconds = 0.0;  // 0: until PX4 disconnects
  std::uint64_t seed = 1;
  double lat0 = 47.397742, lon0 = 8.545594, alt0 = 488.0;  // PX4's default SITL home (Zurich)
  Vec3 mag{0.2135, 0.0123, 0.4308};  // gauss, NED: the field there (inclination 63.6, declination 3.3 deg)
  std::string gcs;  // host:port
  std::string log;
  bool examples = false;
  bool autopilot = false;
  std::string signing_key;  // file with the MAVLink 2 signing key; empty: no signing
};

std::vector<double> numbers(const std::string& s, std::size_t n) {
  std::vector<double> out;
  std::size_t pos = 0;
  while (pos <= s.size() && out.size() < n) {
    const std::size_t comma = s.find(',', pos);
    out.push_back(std::stod(s.substr(pos, comma - pos)));
    if (comma == std::string::npos) break;
    pos = comma + 1;
  }
  if (out.size() != n) throw std::invalid_argument("expected " + std::to_string(n) + " comma-separated numbers: " + s);
  return out;
}

Options parse(int argc, char** argv) {
  Options o;
  for (int i = 1; i < argc; ++i) {
    const std::string a = argv[i];
    auto value = [&]() -> std::string {
      if (i + 1 >= argc) throw std::invalid_argument(a + " needs a value");
      return argv[++i];
    };
    if (a == "--scenario") o.scenario = value();
    else if (a == "--listen") o.listen = value();
    else if (a == "--port") o.port = std::stoi(value());
    else if (a == "--speed") o.speed = std::stod(value());
    else if (a == "--seconds") o.seconds = std::stod(value());
    else if (a == "--seed") o.seed = std::stoull(value());
    else if (a == "--gcs") o.gcs = value();
    else if (a == "--log") o.log = value();
    else if (a == "--examples") o.examples = true;
    else if (a == "--autopilot") o.autopilot = true;
    else if (a == "--signing-key") o.signing_key = value();
    else if (a == "--origin") {
      const auto v = numbers(value(), 3);
      o.lat0 = v[0], o.lon0 = v[1], o.alt0 = v[2];
    } else if (a == "--mag") {
      const auto v = numbers(value(), 3);
      o.mag = Vec3(v[0], v[1], v[2]);
    } else {
      throw std::invalid_argument("unknown option " + a);
    }
  }
  if (o.port < 0 || o.port > 65535 || !(o.speed >= 0.0) || !(o.seconds >= 0.0)) throw std::invalid_argument("bad --port, --speed or --seconds");
  if (!o.signing_key.empty() && !o.autopilot) throw std::invalid_argument("--signing-key is for the --autopilot ground-station link");
  return o;
}

// A sighting as LANDING_TARGET, body frame (FRD): the angles are the line of sight's offset from
// the camera's axis (a multirotor's belly; a tail-sitter's tail, whose image x is its belly), and a
// tag's position rides along in the body frame.
mav::LandingTarget landingTarget(const TargetSighting& s, double t, bool apriltag, bool tailsitter) {
  mav::LandingTarget m;
  m.time_usec = static_cast<std::uint64_t>(std::llround(t * 1e6));
  const Vec3 c = tailsitter ? Vec3(s.los.z(), s.los.y(), -s.los.x()) : s.los;  // image x, y and the camera axis
  m.angle_x = static_cast<float>(std::atan2(c.x(), c.z()));
  m.angle_y = static_cast<float>(std::atan2(c.y(), c.z()));
  m.type = apriltag ? 2 : 0;
  if (apriltag) {
    m.distance = static_cast<float>(s.distance);
    m.x = static_cast<float>(s.distance * s.los.x()), m.y = static_cast<float>(s.distance * s.los.y());
    m.z = static_cast<float>(s.distance * s.los.z());
    m.position_valid = 1;
  }
  return m;
}

// Fixed values for every message this endpoint sends or reads; test_mavlink.py builds the same
// with pymavlink and compares bytes. Floats are exact in binary so both sides agree.
void printExamples() {
  auto hex = [](const char* name, const std::vector<std::uint8_t>& b) {
    std::printf("%s ", name);
    for (std::uint8_t x : b) std::printf("%02x", x);
    std::printf("\n");
  };
  mav::Heartbeat hb;
  hb.custom_mode = 65536, hb.type = 2, hb.autopilot = 0, hb.base_mode = 129, hb.system_status = 4;
  hex("HEARTBEAT", mav::encode(hb, 7, kSysId, kCompId));
  mav::Attitude at;
  at.time_boot_ms = 123456, at.roll = 0.125f, at.pitch = -0.25f, at.yaw = 3.0f, at.rollspeed = 0.5f, at.pitchspeed = -1.5f, at.yawspeed = 0.0f;
  hex("ATTITUDE", mav::encode(at, 7, kSysId, kCompId));
  mav::GlobalPositionInt gp;
  gp.time_boot_ms = 123456, gp.lat = 473977420, gp.lon = 85455940, gp.alt = 498250, gp.relative_alt = 10250;
  gp.vx = 120, gp.vy = -35, gp.vz = -50, gp.hdg = 9000;
  hex("GLOBAL_POSITION_INT", mav::encode(gp, 7, kSysId, kCompId));
  TargetSighting sight;
  sight.los = Vec3(0.0, 0.6, 0.8), sight.distance = 12.5;
  hex("LANDING_TARGET", mav::encode(landingTarget(sight, 2.5, true, false), 7, kSysId, kCompId));
  mav::HilActuatorControls ac;
  ac.time_usec = 1234567890, ac.flags = 1, ac.mode = 129;
  ac.controls = {0.5f, 0.625f, 0.75f, 0.875f};
  hex("HIL_ACTUATOR_CONTROLS", mav::encode(ac, 7, kSysId, kCompId));
  mav::HilSensor hs;
  hs.time_usec = 4000, hs.xacc = 0.25f, hs.yacc = -0.5f, hs.zacc = -9.75f, hs.xgyro = 0.0625f, hs.ygyro = -0.03125f, hs.zgyro = 0.0f;
  hs.xmag = 0.21875f, hs.ymag = 0.015625f, hs.zmag = 0.4375f, hs.abs_pressure = 955.25f, hs.diff_pressure = 0.0f;
  hs.pressure_alt = 488.5f, hs.temperature = 11.75f, hs.fields_updated = 0x1BFF, hs.id = 0;
  hex("HIL_SENSOR", mav::encode(hs, 7, kSysId, kCompId));
  mav::HilGps g;
  g.time_usec = 200000, g.lat = 473977420, g.lon = 85455940, g.alt = 488000, g.eph = 30, g.epv = 50, g.vel = 125;
  g.vn = 100, g.ve = -75, g.vd = -20, g.cog = 32313, g.fix_type = 3, g.satellites_visible = 10;
  hex("HIL_GPS", mav::encode(g, 7, kSysId, kCompId));
  mav::HilStateQuaternion q;
  q.time_usec = 40000, q.attitude_quaternion = {0.5f, 0.5f, -0.5f, 0.5f}, q.rollspeed = 0.25f, q.pitchspeed = -0.125f, q.yawspeed = 1.0f;
  q.lat = 473977420, q.lon = 85455940, q.alt = 498000, q.vx = 150, q.vy = -20, q.vz = 5, q.xacc = 12, q.yacc = -40, q.zacc = -1000;
  hex("HIL_STATE_QUATERNION", mav::encode(q, 7, kSysId, kCompId));
  mav::SysStatus ss;
  ss.sensors_present = 0x2F, ss.sensors_enabled = 0x2F, ss.sensors_health = 0x27, ss.load = 250, ss.battery_remaining = 87;
  hex("SYS_STATUS", mav::encode(ss, 7, kSysId, kCompId));
  mav::MissionRequestList rl;
  rl.target_system = 255, rl.target_component = 190, rl.mission_type = 1;
  hex("MISSION_REQUEST_LIST", mav::encode(rl, 7, kSysId, kCompId));
  mav::MissionCount mc;
  mc.count = 513, mc.target_system = 255, mc.target_component = 190;
  hex("MISSION_COUNT", mav::encode(mc, 7, kSysId, kCompId));
  mav::MissionClearAll ca;
  ca.target_system = 255, ca.target_component = 190;
  hex("MISSION_CLEAR_ALL", mav::encode(ca, 7, kSysId, kCompId));
  mav::MissionAck ma;
  ma.target_system = 255, ma.target_component = 190, ma.type = 3, ma.mission_type = 2;
  hex("MISSION_ACK", mav::encode(ma, 7, kSysId, kCompId));
  mav::MissionRequestInt rq;
  rq.seq = 258, rq.target_system = 255, rq.target_component = 190;
  hex("MISSION_REQUEST_INT", mav::encode(rq, 7, kSysId, kCompId));
  mav::MissionItemInt it;
  it.param1 = 0.5f, it.param2 = 2.0f, it.param4 = -1.25f, it.x = 473977420, it.y = 85455940, it.z = 30.5f, it.seq = 3;
  it.command = mav::kNavWaypoint, it.target_system = 255, it.target_component = 190, it.frame = 6, it.current = 1, it.autocontinue = 1;
  hex("MISSION_ITEM_INT", mav::encode(it, 7, kSysId, kCompId));
  mav::CommandLong cl;
  cl.param1 = 1.0f, cl.param7 = 518.5f, cl.command = mav::kArmDisarm, cl.target_system = 42, cl.target_component = 1, cl.confirmation = 2;
  hex("COMMAND_LONG", mav::encode(cl, 7, kSysId, kCompId));
  mav::CommandAck ack;
  ack.command = mav::kMissionStart, ack.result = mav::kDenied, ack.target_system = 255, ack.target_component = 190;
  hex("COMMAND_ACK", mav::encode(ack, 7, kSysId, kCompId));
}

bool sendAll(Socket s, const std::vector<std::uint8_t>& b) {
  std::size_t sent = 0;
  while (sent < b.size()) {
    const int n = send(s, reinterpret_cast<const char*>(b.data() + sent), static_cast<int>(b.size() - sent), MSG_NOSIGNAL);  // a closed link is an error, not SIGPIPE
    if (n <= 0) return false;
    sent += static_cast<std::size_t>(n);
  }
  return true;
}

// Reads whatever arrives within `timeout` seconds into the parser; false once the peer has gone.
bool receive(Socket s, mav::Parser& parser, double timeout) {
  fd_set set;
  FD_ZERO(&set);
  FD_SET(s, &set);
  timeval tv{};
  tv.tv_sec = static_cast<decltype(tv.tv_sec)>(timeout);
  tv.tv_usec = static_cast<decltype(tv.tv_usec)>(std::fmod(timeout, 1.0) * 1e6);  // int on macOS, long elsewhere
  const int ready = select(static_cast<int>(s + 1), &set, nullptr, nullptr, &tv);
  if (ready < 0) return false;
  if (ready == 0) return true;
  std::uint8_t buf[4096];
  const int n = recv(s, reinterpret_cast<char*>(buf), sizeof(buf), 0);
  if (n <= 0) return false;
  parser.feed(buf, static_cast<std::size_t>(n));
  return true;
}

double pressureHpa(double alt_msl) { return 1013.25 * std::pow(1.0 - 2.25577e-5 * alt_msl, 5.25588); }  // ISA

sockaddr_in ipv4(const std::string& host, int port, const char* what) {
  sockaddr_in a{};
  a.sin_family = AF_INET;
  a.sin_port = htons(static_cast<std::uint16_t>(port));
  if (inet_pton(AF_INET, host.c_str(), &a.sin_addr) != 1) throw std::invalid_argument(std::string(what) + " wants an IPv4 address");
  return a;
}

std::array<std::uint8_t, 32> readKey(const std::string& path) {
  std::ifstream in(path);
  std::string hex;
  in >> hex;
  if (hex.rfind("\xEF\xBB\xBF", 0) == 0) hex.erase(0, 3);  // a UTF-8 byte-order mark, as Windows PowerShell 5 writes
  if (hex.size() != 64 || hex.find_first_not_of("0123456789abcdefABCDEF") != std::string::npos) {
    throw std::invalid_argument("--signing-key wants a file holding the 32-byte key as 64 hex digits: " + path);
  }
  std::array<std::uint8_t, 32> key{};
  for (std::size_t i = 0; i < key.size(); ++i) key[i] = static_cast<std::uint8_t>(std::stoi(hex.substr(2 * i, 2), nullptr, 16));
  return key;
}

std::string fmt(double v) {
  std::ostringstream out;
  out.precision(10);
  out << v;
  return out.str();
}

// Kestrel's own autopilot, driven by a ground station (see the top of this file).
void runAutopilot(const Options& o) {
  if (!(o.speed > 0.0)) throw std::invalid_argument("--autopilot runs paced: --speed must be above 0");
  const Config base = o.scenario.empty() ? Config{} : Config::load(o.scenario);
  const Scenario s0 = Scenario::fromConfig(base);
  if (s0.agents != 1 || s0.ship || !s0.skill.empty() || s0.mission_type != "survey") {
    throw std::invalid_argument("--autopilot flies one vehicle from a pad: no swarm, ship, skill or track scenario");
  }
  const double dt = 1.0 / s0.sensors.imu_rate;
  const long telemetry_every = std::max(1L, std::lround(0.1 / dt)), heartbeat_every = 10 * telemetry_every;
  double sent_target_t = -1.0;  // the last precision-landing sighting sent as LANDING_TARGET

  const std::string gcs_spec = o.gcs.empty() ? "127.0.0.1:14550" : o.gcs;
  const std::size_t colon = gcs_spec.rfind(':');
  if (colon == std::string::npos) throw std::invalid_argument("--gcs wants host:port");
  sockaddr_in gcs = ipv4(gcs_spec.substr(0, colon), std::stoi(gcs_spec.substr(colon + 1)), "--gcs");
  Socket udp = socket(AF_INET, SOCK_DGRAM, 0);
  const sockaddr_in local = ipv4(o.listen, o.port, "--listen");
  if (udp == INVALID_SOCKET || bind(udp, reinterpret_cast<const sockaddr*>(&local), sizeof(local)) != 0) {
    throw std::runtime_error("cannot bind UDP " + o.listen + ':' + std::to_string(o.port));
  }
  sockaddr_in bound{};
  socklen_t bound_size = sizeof(bound);
  getsockname(udp, reinterpret_cast<sockaddr*>(&bound), &bound_size);
  std::cout << "kestrel_mavlink: autopilot on UDP " << o.listen << ':' << ntohs(bound.sin_port) << ", ground station " << gcs_spec
            << std::endl;

  mav::Signing signing;
  mav::Signing* const sign = o.signing_key.empty() ? nullptr : &signing;
  if (sign) {
    signing.key = readKey(o.signing_key);
    std::cout << "kestrel_mavlink: MAVLink 2 signing required" << std::endl;
  }
  std::map<std::string, long> rejected;  // by reason

  std::uint8_t seq = 0;
  auto send = [&](const std::vector<std::uint8_t>& b) {
    sendto(udp, reinterpret_cast<const char*>(b.data()), static_cast<int>(b.size()), 0, reinterpret_cast<const sockaddr*>(&gcs), sizeof(gcs));
  };
  mav::Parser parser;
  mav::MissionServer server(kSysId, kCompId, sign);
  std::unique_ptr<AgentSim> sim;
  bool armed = false, over = false;
  const double rad = kPi / 180.0;
  const Vec3 pad(s0.home[0], s0.home[1], 0.0);

  // A flight plan through the scenario parser, so its checks apply, as the lines that replay it.
  auto scenarioLines = [&](const mav::FlightPlan& plan) {
    std::string w;
    for (const Vec3& p : plan.waypoints) w += (w.empty() ? "" : ", ") + fmt(p.x()) + ' ' + fmt(p.y()) + ' ' + fmt(-p.z());
    std::vector<std::string> lines = {"waypoints = " + w, "mission_end = " + plan.end, "duration = 14400"};
    if (plan.takeoff > 0.0) lines.push_back("altitude = " + fmt(plan.takeoff));
    return lines;
  };
  auto act = [&](const mav::CommandLong& c) -> std::uint8_t {
    const bool flying = sim && !over;
    switch (c.command) {
      case mav::kArmDisarm:
        if (c.param1 == 1.0f) {
          if (over) return mav::kDenied;  // shortcut: one flight per run; restart for the next
          armed = true;
        } else {
          if (flying) return mav::kDenied;  // never in the air
          armed = false;
        }
        return mav::kAccepted;
      case mav::kNavTakeoff:
      case mav::kMissionStart: {
        if (!armed || over || (flying && c.command == mav::kNavTakeoff)) return mav::kDenied;
        const std::string path = flying ? sim->mission().activePath() : "";
        if (flying && path.rfind("Root > Mission > Takeoff", 0) != 0 && path.rfind("Root > Mission > Survey", 0) != 0) {
          return mav::kDenied;  // on the way home or landing
        }
        mav::FlightPlan plan;
        if (c.command == mav::kMissionStart) {
          if (server.mission().empty()) return mav::kDenied;
          plan = mav::toFlightPlan(server.mission(), o.lat0, o.lon0);
        } else if (std::isfinite(c.param7) && c.param7 > o.alt0) {
          plan.takeoff = c.param7 - o.alt0;
        }
        if (plan.waypoints.empty()) plan.waypoints.push_back(pad - Vec3(0.0, 0.0, plan.takeoff > 0.0 ? plan.takeoff : s0.altitude));
        Config cfg = base;
        const auto lines = scenarioLines(plan);
        for (const auto& line : lines) cfg.set(line);
        try {  // the simulator refuses some plans too, such as one too low among buildings
          const Scenario s = Scenario::fromConfig(cfg);
          if (sim) {
            sim->updateScenario(s);
            sim->mission().setWaypoints(s.waypoints, std::vector<char>(s.waypoints.size(), 1));
            return mav::kAccepted;
          }
          sim = std::make_unique<AgentSim>(s, o.seed);
        } catch (const std::exception& e) {
          std::cout << "kestrel_mavlink: cannot fly that plan: " << e.what() << std::endl;
          return mav::kFailed;
        }
        std::cout << "kestrel_mavlink: launched; kestrel_sim replays this flight with these scenario lines:\n";
        for (const auto& line : lines) std::cout << "  " << line << '\n';
        std::cout << std::flush;
        return mav::kAccepted;
      }
      case mav::kNavReturnToLaunch:
      case mav::kNavLand:
        if (!flying) return mav::kDenied;
        if (c.command == mav::kNavLand) sim->mission().commandLand();
        else sim->mission().commandReturn();
        return mav::kAccepted;
      default:
        return mav::kUnsupported;
    }
  };

  const auto wall0 = std::chrono::steady_clock::now();
  for (long k = 1;; ++k) {
    const double t = static_cast<double>(k) * dt;
    if (o.seconds > 0.0 && t > o.seconds) break;
    if (sign) signing.timestamp = std::max(signing.timestamp, mav::signingTime());
    for (;;) {  // every datagram that has arrived
      fd_set set;
      FD_ZERO(&set);
      FD_SET(udp, &set);
      timeval none{};
      if (select(static_cast<int>(udp + 1), &set, nullptr, nullptr, &none) <= 0) break;
      std::uint8_t buf[2048];
      sockaddr_in from{};
      socklen_t from_size = sizeof(from);
      const int n = recvfrom(udp, reinterpret_cast<char*>(buf), sizeof(buf), 0, reinterpret_cast<sockaddr*>(&from), &from_size);
      if (n <= 0) break;     // Windows reports an earlier datagram to a closed port here: nothing to read
      if (!sign) gcs = from;  // answer whoever spoke last
      if (sign) parser.clear();  // whole frames per datagram: no frame pieced together from two senders
      parser.feed(buf, static_cast<std::size_t>(n));
      while (auto f = parser.next()) {
        if (sign) {
          if (const char* why = signing.check(*f)) {
            if (++rejected[why] <= 20) {  // a flood is counted, not logged line by line
              std::cout << "kestrel_mavlink: rejected message " << f->msgid << " from " << int(f->sysid) << '/' << int(f->compid)
                        << ": " << why << (rejected[why] == 20 ? " (more of these are only counted)" : "") << std::endl;
            }
            continue;
          }
          gcs = from;  // answer whoever last spoke with the key
        }
        const auto reply = server.handle(*f, seq);
        for (const auto& b : reply.frames) send(b);
        if (reply.command) {
          mav::CommandAck ack;
          ack.command = reply.command->command;
          ack.result = act(*reply.command);
          ack.target_system = f->sysid, ack.target_component = f->compid;
          send(mav::encode(ack, seq++, kSysId, kCompId, sign));
          std::cout << "kestrel_mavlink: command " << ack.command << " -> result " << int(ack.result) << std::endl;
        }
      }
    }
    if (sim && !over && !sim->step()) {
      over = true;
      armed = false;
      std::cout << "kestrel_mavlink: flight over: " << sim->outcome() << std::endl;
    }

    if (k % telemetry_every == 0) {
      const NavState x = sim ? sim->navigation().state() : NavState{pad};
      const Mat3 R = x.q.toRotationMatrix();
      const double yaw = yawOf(R);
      const Vec3 w = sim ? Vec3(sim->status().gyro - x.bg) : Vec3::Zero();
      const auto boot_ms = static_cast<std::uint32_t>(std::llround(t * 1e3));
      if (k % heartbeat_every == 0) {
        mav::Heartbeat hb;
        hb.type = s0.airframe == "multirotor" ? (s0.rotors == 6 ? 13 : 2) : s0.airframe == "vtol" ? 22 : 23;  // MAV_TYPE
        hb.autopilot = 0;                                                  // MAV_AUTOPILOT_GENERIC
        hb.base_mode = armed ? 128 | 4 : 0;                                // armed, auto
        hb.system_status = armed ? 4 : 3;                                  // active, standby
        send(mav::encode(hb, seq++, kSysId, kCompId, sign));
        mav::SysStatus ss;
        ss.sensors_present = ss.sensors_enabled = 0x2F;  // gyro, accel, mag, baro, GPS
        if (sim) {
          const AgentStatus st = sim->status();
          ss.sensors_health = (st.imu_ok ? 3u : 0u) | (st.mag_ok ? 4u : 0u) | (st.baro_ok ? 8u : 0u) | (st.gps ? 32u : 0u);
        } else {
          ss.sensors_health = 0x2F;
        }
        ss.battery_remaining = static_cast<std::int8_t>(std::lround(sim ? sim->battery() : s0.battery_start));
        auto count = [](long v) { return static_cast<std::uint16_t>(std::min(v, 65535L)); };
        ss.errors_count1 = count(rejected["unsigned"]), ss.errors_count2 = count(rejected["bad signature"]);
        ss.errors_count3 = count(rejected["replay"]);
        ss.errors_comm = count(rejected["unsigned"] + rejected["bad signature"] + rejected["replay"]);
        send(mav::encode(ss, seq++, kSysId, kCompId, sign));
      }
      mav::Attitude at;
      at.time_boot_ms = boot_ms;
      at.roll = static_cast<float>(std::atan2(R(2, 1), R(2, 2)));
      at.pitch = static_cast<float>(-std::asin(std::clamp<double>(R(2, 0), -1.0, 1.0)));
      at.yaw = static_cast<float>(yaw);
      at.rollspeed = static_cast<float>(w.x()), at.pitchspeed = static_cast<float>(w.y()), at.yawspeed = static_cast<float>(w.z());
      send(mav::encode(at, seq++, kSysId, kCompId, sign));
      mav::GlobalPositionInt gp;
      gp.time_boot_ms = boot_ms;
      gp.lat = static_cast<std::int32_t>(std::lround((o.lat0 + x.p.x() / kEarthRadius / rad) * 1e7));
      gp.lon = static_cast<std::int32_t>(std::lround((o.lon0 + x.p.y() / (kEarthRadius * std::cos(o.lat0 * rad)) / rad) * 1e7));
      gp.alt = static_cast<std::int32_t>(std::lround((o.alt0 - x.p.z()) * 1e3));
      gp.relative_alt = static_cast<std::int32_t>(std::lround(-x.p.z() * 1e3));
      gp.vx = static_cast<std::int16_t>(std::lround(x.v.x() * 100)), gp.vy = static_cast<std::int16_t>(std::lround(x.v.y() * 100));
      gp.vz = static_cast<std::int16_t>(std::lround(x.v.z() * 100));
      gp.hdg = static_cast<std::uint16_t>(std::lround(std::fmod(yaw / rad + 360.0, 360.0) * 100)) % 36000;
      send(mav::encode(gp, seq++, kSysId, kCompId, sign));
      if (sim && sim->status().target_t > sent_target_t) {  // a new precision-landing sighting
        sent_target_t = sim->status().target_t;
        send(mav::encode(landingTarget(sim->status().target, sent_target_t, s0.landing_target == "apriltag", s0.airframe == "tailsitter"),
                         seq++, kSysId, kCompId, sign));
      }
    }
    std::this_thread::sleep_until(wall0 + std::chrono::duration_cast<std::chrono::steady_clock::duration>(std::chrono::duration<double>(t / o.speed)));
  }
  std::cout << "kestrel_mavlink: done, " << parser.dropped() << " bad frames";
  if (sign) {
    std::cout << ", rejected " << rejected["unsigned"] << " unsigned, " << rejected["bad signature"] << " badly signed, "
              << rejected["replay"] << " replayed";
  }
  std::cout << std::endl;
  closeSocket(udp);
}

}  // namespace

int main(int argc, char** argv) {
  try {
    const Options o = parse(argc, argv);
    if (o.examples) {
      printExamples();
      return 0;
    }
#ifdef _WIN32
    WSADATA wsa;
    if (WSAStartup(MAKEWORD(2, 2), &wsa) != 0) throw std::runtime_error("WSAStartup failed");
#endif
    if (o.autopilot) {
      runAutopilot(o);
      return 0;
    }
    const Scenario s = o.scenario.empty() ? Scenario{} : Scenario::fromConfig(Config::load(o.scenario));
    if (s.airframe != "multirotor" || s.rotors != 4) throw std::invalid_argument("PX4's simulator protocol is flown with a quad X here: airframe = multirotor, rotors = 4");
    const Terrain terrain(s.terrain_amplitude, 7, s.elevation_grid, s.elevation_step);  // 7: simulation.cpp's terrain seed
    Rng rng(o.seed), noise(o.seed + 101);
    Vehicle vehicle(s.sensors, s.wind, terrain, rng, Vec2(s.home[0], s.home[1]));
    vehicle.setMotors(s.thrust_to_weight, s.motor_tau);
    vehicle.setPayloadFraction(s.payload_fraction);
    vehicle.setRotorModel(s.rotor_spec);
    vehicle.setGroundEffect(s.ground_effect);
    const double ground0 = -vehicle.truth().p.z();
    Socket gcs = INVALID_SOCKET;
    sockaddr_in gcs_addr{};
    if (!o.gcs.empty()) {
      const std::size_t colon = o.gcs.rfind(':');
      if (colon == std::string::npos) throw std::invalid_argument("--gcs wants host:port");
      gcs_addr.sin_family = AF_INET;
      gcs_addr.sin_port = htons(static_cast<std::uint16_t>(std::stoi(o.gcs.substr(colon + 1))));
      if (inet_pton(AF_INET, o.gcs.substr(0, colon).c_str(), &gcs_addr.sin_addr) != 1) throw std::invalid_argument("--gcs wants an IPv4 address");
      gcs = socket(AF_INET, SOCK_DGRAM, 0);
    }

    Socket server = socket(AF_INET, SOCK_STREAM, 0);
    int yes = 1;
    setsockopt(server, SOL_SOCKET, SO_REUSEADDR, reinterpret_cast<const char*>(&yes), sizeof(yes));
    sockaddr_in addr{};
    addr.sin_family = AF_INET;
    addr.sin_port = htons(static_cast<std::uint16_t>(o.port == 0 ? 4560 : o.port));
    if (inet_pton(AF_INET, o.listen.c_str(), &addr.sin_addr) != 1) throw std::invalid_argument("--listen wants an IPv4 address");
    if (server == INVALID_SOCKET || bind(server, reinterpret_cast<sockaddr*>(&addr), sizeof(addr)) != 0 || listen(server, 1) != 0) {
      throw std::runtime_error("cannot listen on TCP port " + std::to_string(o.port == 0 ? 4560 : o.port));
    }
    std::cout << "kestrel_mavlink: waiting for PX4 on TCP " << o.listen << ':' << (o.port == 0 ? 4560 : o.port) << std::endl;
    Socket px4 = accept(server, nullptr, nullptr);
    closeSocket(server);
    if (px4 == INVALID_SOCKET) throw std::runtime_error("accept failed");
    setsockopt(px4, IPPROTO_TCP, TCP_NODELAY, reinterpret_cast<const char*>(&yes), sizeof(yes));

    mav::Parser parser;
    // PX4 sends a heartbeat first; sensors start after it.
    bool heard = false;
    while (!heard) {
      if (!receive(px4, parser, 1.0)) throw std::runtime_error("PX4 disconnected before its first message");
      while (auto f = parser.next()) heard = true;
    }
    std::cout << "kestrel_mavlink: PX4 connected" << std::endl;

    std::ofstream log;
    if (!o.log.empty()) {
      log.open(o.log);
      log << "t,north,east,down,vn,ve,vd,roll,pitch,yaw,m0,m1,m2,m3,armed\n";
    }
    std::vector<double> throttle(4, 0.0);
    bool flying = false, armed = false;  // flying: PX4 has sent motor outputs, so lockstep is on
    std::uint8_t seq = 0, gcs_seq = 0;
    long timeouts = 0;
    const int gps_every = std::max(1, static_cast<int>(std::lround(1.0 / (s.sensors.gps_rate * kStep))));
    const auto wall0 = std::chrono::steady_clock::now();
    double paced_from = 0.0;  // sim time when pacing switched to --speed
    auto wall_from = wall0;

    for (long k = 1;; ++k) {
      const double t = k * kStep;
      if (o.seconds > 0.0 && t > o.seconds) break;
      const ImuSample imu = vehicle.stepRotors(throttle, kStep);
      const TruthState& x = vehicle.truth();
      const Mat3 R = x.q.toRotationMatrix();
      const auto usec = static_cast<std::uint64_t>(std::llround(t * 1e6));
      const double alt_msl = o.alt0 - x.p.z();
      const double lat = o.lat0 + x.p.x() / kEarthRadius * 180.0 / kPi;
      const double lon = o.lon0 + x.p.y() / (kEarthRadius * std::cos(o.lat0 * kPi / 180.0)) * 180.0 / kPi;
      const double roll = std::atan2(R(2, 1), R(2, 2)), pitch = -std::asin(std::clamp<double>(R(2, 0), -1.0, 1.0)), yaw = yawOf(R);

      mav::HilSensor hs;
      hs.time_usec = usec;
      hs.xacc = static_cast<float>(imu.accel.x()), hs.yacc = static_cast<float>(imu.accel.y()), hs.zacc = static_cast<float>(imu.accel.z());
      hs.xgyro = static_cast<float>(imu.gyro.x()), hs.ygyro = static_cast<float>(imu.gyro.y()), hs.zgyro = static_cast<float>(imu.gyro.z());
      const Vec3 mag = R.transpose() * o.mag + noise.normal3(o.mag.norm() * s.sensors.mag_sigma);
      hs.xmag = static_cast<float>(mag.x()), hs.ymag = static_cast<float>(mag.y()), hs.zmag = static_cast<float>(mag.z());
      const double baro_alt = o.alt0 + vehicle.baroAltitude();
      hs.abs_pressure = static_cast<float>(pressureHpa(baro_alt));
      hs.pressure_alt = static_cast<float>(baro_alt);
      hs.temperature = static_cast<float>(15.0 - 0.0065 * baro_alt);
      hs.fields_updated = 0x1BFF;  // accel, gyro, mag, baro (PX4's SensorSource bits); no airspeed
      bool ok = sendAll(px4, mav::encode(hs, seq++, kSysId, kCompId));
      if (k % gps_every == 0) {
        mav::HilGps g;
        g.time_usec = usec;
        g.lat = static_cast<std::int32_t>(std::lround((lat + noise.normal(kGpsSigmaH) / kEarthRadius * 180.0 / kPi) * 1e7));
        g.lon = static_cast<std::int32_t>(std::lround((lon + noise.normal(kGpsSigmaH) / (kEarthRadius * std::cos(o.lat0 * kPi / 180.0)) * 180.0 / kPi) * 1e7));
        g.alt = static_cast<std::int32_t>(std::lround((alt_msl + noise.normal(kGpsSigmaV)) * 1e3));
        g.eph = static_cast<std::uint16_t>(kGpsSigmaH * 100), g.epv = static_cast<std::uint16_t>(kGpsSigmaV * 100);
        const Vec3 v = x.v + noise.normal3(kGpsVelSigma);
        g.vel = static_cast<std::uint16_t>(std::lround(v.head<2>().norm() * 100));
        g.vn = static_cast<std::int16_t>(std::lround(v.x() * 100)), g.ve = static_cast<std::int16_t>(std::lround(v.y() * 100));
        g.vd = static_cast<std::int16_t>(std::lround(v.z() * 100));
        g.cog = static_cast<std::uint16_t>(std::lround(std::fmod(std::atan2(v.y(), v.x()) * 180.0 / kPi + 360.0, 360.0) * 100)) % 36000;
        g.fix_type = 3, g.satellites_visible = 10;
        ok = ok && sendAll(px4, mav::encode(g, seq++, kSysId, kCompId));
      }
      if (k % 10 == 0) {
        mav::HilStateQuaternion q;
        q.time_usec = usec;
        q.attitude_quaternion = {static_cast<float>(x.q.w()), static_cast<float>(x.q.x()), static_cast<float>(x.q.y()), static_cast<float>(x.q.z())};
        const Vec3 w = vehicle.rotorcraft()->rates();
        q.rollspeed = static_cast<float>(w.x()), q.pitchspeed = static_cast<float>(w.y()), q.yawspeed = static_cast<float>(w.z());
        q.lat = static_cast<std::int32_t>(std::lround(lat * 1e7)), q.lon = static_cast<std::int32_t>(std::lround(lon * 1e7));
        q.alt = static_cast<std::int32_t>(std::lround(alt_msl * 1e3));
        q.vx = static_cast<std::int16_t>(std::lround(x.v.x() * 100)), q.vy = static_cast<std::int16_t>(std::lround(x.v.y() * 100));
        q.vz = static_cast<std::int16_t>(std::lround(x.v.z() * 100));
        const Vec3 f = R.transpose() * (x.a - gravityNed()) / kGravity * 1000.0;
        q.xacc = static_cast<std::int16_t>(std::lround(f.x())), q.yacc = static_cast<std::int16_t>(std::lround(f.y()));
        q.zacc = static_cast<std::int16_t>(std::lround(f.z()));
        ok = ok && sendAll(px4, mav::encode(q, seq++, kSysId, kCompId));
      }
      if (!ok) break;

      if (gcs != INVALID_SOCKET && k % 25 == 0) {  // 10 Hz
        auto udp = [&](const std::vector<std::uint8_t>& b) {
          sendto(gcs, reinterpret_cast<const char*>(b.data()), static_cast<int>(b.size()), 0, reinterpret_cast<const sockaddr*>(&gcs_addr), sizeof(gcs_addr));
        };
        const auto boot_ms = static_cast<std::uint32_t>(std::llround(t * 1e3));
        if (k % 250 == 0) {  // 1 Hz
          mav::Heartbeat hb;
          hb.type = 2;       // MAV_TYPE_QUADROTOR
          hb.autopilot = 0;  // MAV_AUTOPILOT_GENERIC
          hb.base_mode = armed ? 128 : 0;
          hb.system_status = armed ? 4 : 3;  // active, standby
          udp(mav::encode(hb, gcs_seq++, kSysId, kCompId));
        }
        mav::Attitude at;
        at.time_boot_ms = boot_ms;
        at.roll = static_cast<float>(roll), at.pitch = static_cast<float>(pitch), at.yaw = static_cast<float>(yaw);
        const Vec3 w = vehicle.rotorcraft()->rates();
        at.rollspeed = static_cast<float>(w.x()), at.pitchspeed = static_cast<float>(w.y()), at.yawspeed = static_cast<float>(w.z());
        udp(mav::encode(at, gcs_seq++, kSysId, kCompId));
        mav::GlobalPositionInt gp;
        gp.time_boot_ms = boot_ms;
        gp.lat = static_cast<std::int32_t>(std::lround(lat * 1e7)), gp.lon = static_cast<std::int32_t>(std::lround(lon * 1e7));
        gp.alt = static_cast<std::int32_t>(std::lround(alt_msl * 1e3));
        gp.relative_alt = static_cast<std::int32_t>(std::lround((-x.p.z() - ground0) * 1e3));
        gp.vx = static_cast<std::int16_t>(std::lround(x.v.x() * 100)), gp.vy = static_cast<std::int16_t>(std::lround(x.v.y() * 100));
        gp.vz = static_cast<std::int16_t>(std::lround(x.v.z() * 100));
        gp.hdg = static_cast<std::uint16_t>(std::lround(std::fmod(yaw * 180.0 / kPi + 360.0, 360.0) * 100)) % 36000;
        udp(mav::encode(gp, gcs_seq++, kSysId, kCompId));
      }
      if (log.is_open() && k % 25 == 0) {
        log << t << ',' << x.p.x() << ',' << x.p.y() << ',' << x.p.z() << ',' << x.v.x() << ',' << x.v.y() << ',' << x.v.z() << ','
            << roll << ',' << pitch << ',' << yaw;
        for (double m : throttle) log << ',' << m;
        log << ',' << (armed ? 1 : 0) << '\n';
      }

      // Lockstep: once PX4 flies, each sensor message is answered by one HIL_ACTUATOR_CONTROLS.
      bool got = false;
      const auto asked = std::chrono::steady_clock::now();
      do {
        const double wait = flying ? 0.05 : 0.0;
        if (!receive(px4, parser, wait)) {
          ok = false;
          break;
        }
        while (auto f = parser.next()) {
          if (auto a = mav::decode<mav::HilActuatorControls>(*f)) {
            for (int i = 0; i < 4; ++i) throttle[static_cast<std::size_t>(i)] = a->controls[static_cast<std::size_t>(kPx4Output[i])];
            armed = (a->mode & 128) != 0;
            got = true;
          }
        }
        if (flying && !got && std::chrono::steady_clock::now() - asked > std::chrono::seconds(2)) {
          ++timeouts;  // PX4 skipped an answer: carry on rather than deadlock
          break;
        }
      } while (flying && !got);
      if (!ok) break;
      if (got && !flying) {
        flying = true;
        paced_from = t;
        wall_from = std::chrono::steady_clock::now();
      }
      // Real time while PX4 boots (its start-up runs on the wall clock), then --speed.
      const double speed = flying ? o.speed : 1.0;
      if (speed > 0.0) {
        const auto due = wall_from + std::chrono::duration_cast<std::chrono::steady_clock::duration>(
                                         std::chrono::duration<double>((t - paced_from) / speed));
        std::this_thread::sleep_until(due);
      }
    }
    const double wall = std::chrono::duration<double>(std::chrono::steady_clock::now() - wall0).count();
    std::cout << "kestrel_mavlink: done, " << parser.dropped() << " bad frames, " << timeouts << " lockstep timeouts, " << wall
              << " s wall clock" << std::endl;
    closeSocket(px4);
    if (gcs != INVALID_SOCKET) closeSocket(gcs);
    return 0;
  } catch (const std::exception& e) {
    std::cerr << "kestrel_mavlink: " << e.what() << '\n';
    return 2;
  }
}
