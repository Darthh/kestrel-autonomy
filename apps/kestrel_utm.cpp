// kestrel_utm: several operators' drones sharing airspace with manned traffic.
//
//   kestrel_utm scenarios/utm_corridor.cfg --seed 3 --out runs/utm/3 [--set key=value]...
//
// Before take-off, each flight files its planned 4-D route (the mission's own waypoints, timed
// at its planning speed, inside margins from its navigation uncertainty) with a strategic
// deconfliction service, which checks it against the flights filed before it and against the
// manned traffic and delays or re-altitudes it if they conflict. Then every approved flight is
// flown in lockstep with its whole stack. Flights do not hear each other (different operators,
// no shared radio): only the strategic plan keeps them apart. Each drone hears the manned
// traffic through ADS-B In (noise, dropouts) and avoids it with the same avoidance it uses for
// neighbours, and broadcasts ASTM F3411 Remote ID at 1 Hz from its own estimate.
//
// Writes utm.json (plan, outcomes, separations) and remote_id.csv. Exit status 2: invalid input.

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

#include "kestrel/config.hpp"
#include "kestrel/json.hpp"
#include "kestrel/mission.hpp"
#include "kestrel/nav.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/simulation.hpp"
#include "kestrel/utm.hpp"

namespace fs = std::filesystem;
using namespace kestrel;

namespace {

constexpr double kPlanClimb = 3.0;      // m/s, the mission's climb and descent rate
constexpr double kPlanSpeedShare = 0.9;  // the share of cruise speed a survey averages over its turns
constexpr double kVerticalBuffer = 10.0;  // m, on top of 3-sigma height

Scenario flightScenario(const Scenario& base, const Scenario::UtmFlight& f, std::size_t i, double altitude) {
  Scenario s = base;
  s.name = base.name + "_flight" + std::to_string(i + 1);
  s.home = f.home;
  s.survey = f.survey;
  s.altitude = altitude;
  s.utm_flights.clear();
  return s;
}

// The flight's 4-D intent: climb at home, the mission's waypoints, home, descend.
Intent plan(const Scenario& s, const std::vector<Vec3>& waypoints, double altitude, double takeoff) {
  Intent in;
  const Vec3 home(s.home[0], s.home[1], 0.0);
  const double speed = kPlanSpeedShare * s.cruise_speed;
  double t = takeoff;
  in.path.push_back({t, home});
  Vec3 at = home;
  at.z() = -altitude;
  t += altitude / kPlanClimb;
  in.path.push_back({t, at});
  std::vector<Vec3> route = waypoints;
  route.push_back(home);
  for (Vec3 w : route) {
    w.z() = -altitude;
    t += (w - at).norm() / speed;
    in.path.push_back({t, w});
    at = w;
  }
  in.path.push_back({t + altitude / kPlanClimb, home});
  // Margins: GPS-quality navigation, or the mission's own limit on horizontal uncertainty if
  // the flight is planned to lose GPS; plus the avoidance radius it keeps from anything.
  const bool denied = !s.gps_outages.empty() || !s.gps_jammers.empty();
  in.h_margin = 3.0 * (denied ? s.nav_sigma_max : s.sensors.gps_sigma_h) + s.avoid_radius;
  in.v_margin = 3.0 * s.sensors.baro_sigma + kVerticalBuffer;
  return in;
}

struct Flight {
  Scenario scenario;
  std::unique_ptr<AgentSim> sim;
  std::unique_ptr<AdsbReceiver> adsb;
  Deconfliction slot;
  double filed_altitude = 0.0, filed_takeoff = 0.0, start = 0.0;
  std::string uas_id, operator_id;
  int messages = 0;
  bool done = false;
};

bool airborne(const Flight& f) {
  return f.sim && !f.done && f.sim->time() > 0.0 && -f.sim->truth().p.z() > 2.0;
}

}  // namespace

int main(int argc, char** argv) {
  bool validating = true;
  try {
    std::string scenario_path;
    fs::path out_dir = ".";
    std::uint64_t seed = 1;
    std::vector<std::string> overrides;
    for (int i = 1; i < argc; ++i) {
      const std::string arg = argv[i];
      const bool has_value = i + 1 < argc;
      if (arg == "--seed" && has_value) {
        seed = std::stoull(argv[++i]);
      } else if (arg == "--out" && has_value) {
        out_dir = argv[++i];
      } else if (arg == "--set" && has_value) {
        overrides.emplace_back(argv[++i]);
      } else if (!arg.empty() && arg[0] != '-' && scenario_path.empty()) {
        scenario_path = arg;
      } else {
        throw std::runtime_error("usage: kestrel_utm <scenario.cfg> [--seed N] [--out DIR] [--set key=value]...");
      }
    }
    if (scenario_path.empty()) throw std::runtime_error("missing scenario file");
    Config config = Config::load(scenario_path);
    for (const auto& o : overrides) config.set(o);
    const Scenario base = Scenario::fromConfig(config);
    if (base.utm_flights.empty()) throw std::runtime_error("kestrel_utm needs utm_flights");
    if (base.agents != 1) throw std::runtime_error("kestrel_utm flies single-drone operations: leave agents at 1");

    const GeoOrigin origin{base.utm_origin[0], base.utm_origin[1], base.utm_origin[2]};
    AdsbTraffic traffic;
    if (!base.adsb_traffic.empty()) {
      fs::path path = base.adsb_traffic;
      if (path.is_relative()) path = fs::path(scenario_path).parent_path() / path;
      traffic = AdsbTraffic::load(path.string(), origin);
    }

    // File every flight's plan, in order, and deconflict it.
    std::vector<Flight> flights(base.utm_flights.size());
    std::vector<std::vector<Vec3>> waypoints(flights.size());
    std::vector<double> filed(flights.size());
    for (std::size_t i = 0; i < flights.size(); ++i) {
      const auto& f = base.utm_flights[i];
      flights[i].scenario = flightScenario(base, f, i, f.altitude);
      waypoints[i] = AgentSim(flights[i].scenario, seed).mission().waypoints();
      filed[i] = f.altitude;
    }
    const PlanFn intent = [&](std::size_t i, double altitude, double delay) {
      return plan(flights[i].scenario, waypoints[i], altitude, base.utm_flights[i].takeoff + delay);
    };
    std::vector<Intent> manned;
    for (const auto& a : traffic.aircraft()) {
      Intent in;
      for (const auto& smp : a.samples) in.path.push_back({smp.t, smp.p});
      in.h_margin = base.utm_traffic_margin[0];
      in.v_margin = base.utm_traffic_margin[1];
      manned.push_back(std::move(in));
    }
    DeconflictParams dp;
    dp.time_buffer = base.utm_time_buffer;
    std::vector<Deconfliction> slots(flights.size());
    if (base.utm_deconflict) {
      slots = deconflict(filed, intent, manned, dp);
    } else {
      for (std::size_t i = 0; i < flights.size(); ++i) slots[i].altitude = filed[i];
    }
    validating = false;

    for (std::size_t i = 0; i < flights.size(); ++i) {
      Flight& f = flights[i];
      f.slot = slots[i];
      f.filed_altitude = filed[i];
      f.filed_takeoff = base.utm_flights[i].takeoff;
      f.start = f.filed_takeoff + f.slot.delay;
      f.uas_id = "KSTRA" + std::string(9, '0') + std::to_string(i + 1);
      f.operator_id = "KESTREL-OP-" + std::to_string(i + 1);
      f.scenario = flightScenario(base, base.utm_flights[i], i, f.slot.altitude);
      f.done = !f.slot.approved;  // a flight with no slot stays on the ground
      if (f.slot.approved) {
        f.sim = std::make_unique<AgentSim>(f.scenario, seed * 1000003ULL + i);
        f.adsb = std::make_unique<AdsbReceiver>(AdsbReceiver::Params{15000.0, base.adsb_drop, base.adsb_sigma},
                                                seed * 7919ULL + 31ULL * i + 5ULL);
      }
    }

    // Fly them all in lockstep, one IMU step at a time on a shared clock.
    const double dt = 1.0 / base.sensors.imu_rate;
    const long ticks_per_second = std::lround(base.sensors.imu_rate);
    std::vector<RemoteIdMessage> remote_id;
    double min_sep = std::numeric_limits<double>::infinity(), traffic_miss = min_sep;
    std::string sep_pair, miss_pair;
    for (long k = 0;; ++k) {
      const double t = static_cast<double>(k) * dt;
      bool running = false;
      for (Flight& f : flights) {
        if (f.done) continue;
        running = true;
        if (t + 1e-9 < f.start) continue;
        if (k % ticks_per_second == 0) {
          // 1 Hz: hear the traffic, broadcast Remote ID.
          const Vec3 p = f.sim->truth().p;
          f.adsb->receive(t, p, traffic);
          const NavFilter& nav = f.sim->navigation();
          const Mat3 pc = nav.cov().block<3, 3>(idx::P, idx::P), vc = nav.cov().block<3, 3>(idx::V, idx::V);
          RemoteIdMessage m = remoteId(t, f.uas_id, f.operator_id, origin, Vec3(f.scenario.home[0], f.scenario.home[1], 0.0),
                                       nav.state().p, nav.state().v, Mission::horizontalSigma(pc), std::sqrt(pc(2, 2)),
                                       std::sqrt(0.5 * (vc(0, 0) + vc(1, 1))), airborne(f));
          m.truth_error = (nav.state().p - p).head<2>().norm();
          remote_id.push_back(m);
          ++f.messages;
        }
        f.sim->setNeighbours(f.adsb->neighbours(t));
        f.done = !f.sim->step();
      }
      if (!running) break;
      for (std::size_t i = 0; i < flights.size(); ++i) {
        if (!airborne(flights[i])) continue;
        const Vec3 pi = flights[i].sim->truth().p;
        for (std::size_t j = i + 1; j < flights.size(); ++j) {
          if (!airborne(flights[j])) continue;
          const double d = (pi - flights[j].sim->truth().p).norm();
          if (d < min_sep) {
            min_sep = d;
            sep_pair = flights[i].uas_id + " " + flights[j].uas_id;
          }
        }
        for (std::size_t a = 0; a < traffic.aircraft().size(); ++a) {
          Vec3 p, v;
          if (!traffic.state(a, t, p, v)) continue;
          const double d = (pi - p).norm();
          if (d < traffic_miss) {
            traffic_miss = d;
            miss_pair = flights[i].uas_id + " " + traffic.aircraft()[a].icao24;
          }
        }
      }
    }

    fs::create_directories(out_dir);
    std::ofstream rid(out_dir / "remote_id.csv");
    std::ofstream js(out_dir / "utm.json");
    if (!rid || !js) throw std::runtime_error("cannot write to " + out_dir.string());
    writeRemoteIdCsv(rid, remote_id);
    auto num = [](double x) { return std::isfinite(x) ? std::to_string(x) : std::string("null"); };
    js << std::fixed << std::setprecision(2) << "{\n  \"scenario\": " << jsonString(base.name) << ",\n  \"seed\": " << seed
       << ",\n  \"deconflict\": " << (base.utm_deconflict ? "true" : "false") << ",\n  \"min_separation\": " << num(min_sep)
       << ",\n  \"min_separation_pair\": " << jsonString(sep_pair) << ",\n  \"traffic_miss\": " << num(traffic_miss)
       << ",\n  \"traffic_miss_pair\": " << jsonString(miss_pair) << ",\n  \"traffic\": " << traffic.aircraft().size()
       << ",\n  \"flights\": [";
    for (std::size_t i = 0; i < flights.size(); ++i) {
      const Flight& f = flights[i];
      const RunResult r = f.sim ? f.sim->result() : RunResult{};
      js << (i ? ",\n    " : "\n    ") << "{\"uas_id\": " << jsonString(f.uas_id) << ", \"operator_id\": " << jsonString(f.operator_id)
         << ", \"approved\": " << (f.slot.approved ? "true" : "false") << ", \"changed\": " << (f.slot.changed ? "true" : "false")
         << ", \"conflicts\": " << f.slot.conflicts << ", \"filed_altitude\": " << f.filed_altitude << ", \"altitude\": " << f.slot.altitude
         << ", \"filed_takeoff\": " << f.filed_takeoff << ", \"takeoff\": " << f.start << ", \"delay\": " << f.slot.delay
         << ", \"outcome\": " << jsonString(f.sim ? r.outcome : "not_approved") << ", \"end_time\": " << r.end_time
         << ", \"adsb_received\": " << (f.adsb ? f.adsb->received() : 0) << ", \"adsb_dropped\": " << (f.adsb ? f.adsb->dropped() : 0)
         << ", \"remote_id_messages\": " << f.messages << "}";
    }
    js << "\n  ]\n}\n";
    int approved = 0;
    for (const auto& f : flights) approved += f.slot.approved ? 1 : 0;
    std::cout << base.name << " seed=" << seed << " flights=" << approved << "/" << flights.size()
              << " min_separation=" << num(min_sep) << " traffic_miss=" << num(traffic_miss) << "\n";
    return 0;
  } catch (const std::exception& e) {
    std::cerr << "kestrel_utm: " << e.what() << "\n";
    return validating ? 2 : 1;
  }
}
