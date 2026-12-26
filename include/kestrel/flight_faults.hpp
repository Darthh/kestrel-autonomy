#pragma once

#include <algorithm>
#include <cstddef>
#include <stdexcept>
#include <string>
#include <vector>

#include "kestrel/scenario.hpp"

namespace kestrel {

// World and HIL fly the vehicle without the mission, radio, or redundancy logic.
// A disabled scenario option (e.g. link_losses=none) is still safe to share.
inline Scenario flightScenario(const Config& config, double hz, const std::string& mode, bool vo = false) {
  if (!(hz >= 100 && hz <= 1000)) throw std::invalid_argument(mode + " expects 100..1000 Hz");
  Scenario s = Scenario::fromConfig(config, hz);
  const auto reject = [&](bool enabled, const char* key) {
    if (enabled) throw std::invalid_argument(mode + " does not support " + key);
  };
  reject(!vo && !s.vo_outages.empty(), "vo_outages (requires World visual_odometry=True)");
  reject(!vo && s.sensors.voTiming(), "vo timing settings (requires World visual_odometry=True)");
  reject(!s.link_losses.empty(), "link_losses");
  reject(!s.agent_failures.empty(), "agent_failures");
  reject(!s.agent_returns.empty(), "agent_returns");
  reject(!s.airspeed_faults.empty(), "airspeed_faults");
  reject(config.has("airspeed_fault_scale"), "airspeed_fault_scale");
  reject(!s.sat_faults.empty(), "sat_faults");
  reject(s.sat_fault_prn != 0, "sat_fault_prn");
  reject(s.sat_fault_bias != 0.0, "sat_fault_bias");
  reject(s.sat_fault_rate != 0.0, "sat_fault_rate");
  reject(!s.gnss_canyons.empty(), "gnss_canyons");
  reject(s.gnss_multipath > 0.0, "gnss_multipath");
  reject(s.gnss_pseudorange, "gnss_pseudorange");
  reject(!s.gps_jammers.empty(), "gps_jammers");
  reject(!s.gps_spoofers.empty(), "gps_spoofers");
  reject(!s.comm_jammers.empty(), "comm_jammers");
  reject(s.comm_drop > 0.0, "comm_drop");
  reject(config.has("adsb_drop") && s.adsb_drop > 0.0, "adsb_drop");
  reject(s.nav_channels > 1, "nav_channels");
  reject(s.motor_fdi, "motor_fdi");
  std::stable_sort(s.wind_changes.begin(), s.wind_changes.end(), [](const auto& a, const auto& b) { return a.t < b.t; });
  std::stable_sort(s.motor_failures.begin(), s.motor_failures.end(), [](auto a, auto b) { return a.second < b.second; });
  return s;
}

struct FlightFaultEvent {
  const char* key;
  double requested_s, applied_s;
  bool active;
  int rotor = -1;
};

// Which instruments take a reading at the end of this interval.
struct FlightSamples {
  bool gps, baro, mag, vo;
};

// Timed faults are common to a fleet. Each sensor retains its own held value.
class FlightFaults {
  struct WindowState {
    bool active = false, started = false;
    double until = 0.0;

    void update(const char* key, const std::vector<Window>& windows, double t, std::vector<FlightFaultEvent>& log) {
      started = false;
      if (windows.empty()) return;
      const auto current = std::find_if(windows.begin(), windows.end(), [t](const Window& w) { return w.contains(t); });
      const bool now = current != windows.end();
      if (now != active) {
        started = now;
        active = now;
        log.push_back({key, now ? current->start : until, t, now});
      }
      if (now) until = current->end;
    }
  };
  std::size_t next_motor = 0, next_wind = 0;
  WindowState gyro_stuck, gyro_offsets, baro_frozen, baro_biases, mag_disturbances;
  WindowState gps_outages, gps_glitches, gps_spoofs, mag_outages, vo_outages;

 public:
  std::vector<FlightFaultEvent> events;
  Vec3 gps_offset = Vec3::Zero();
  double mag_offset = 0.0;
  bool gpsValid() const { return !gps_outages.active; }
  bool magValid() const { return !mag_outages.active; }
  bool voValid() const { return !vo_outages.active; }
  bool baroFrozen() const { return baro_frozen.active; }
  double baroBias(const Scenario& s) const { return baro_biases.active ? s.baro_bias : 0.0; }

  // Same convention as AgentSim. Motors and gyro faults use the interval start.
  template <class ForEachVehicle>
  void begin(const Scenario& s, double t, ForEachVehicle each) {
    while (next_wind < s.wind_changes.size() && s.wind_changes[next_wind].t <= t) {
      const auto& w = s.wind_changes[next_wind++];
      each([&](Vehicle& vehicle) { vehicle.setMeanWind(w.speed, w.from_deg); });
      events.push_back({"wind_changes", w.t, t, true});
    }
    while (next_motor < s.motor_failures.size() && s.motor_failures[next_motor].second <= t) {
      const auto& failure = s.motor_failures[next_motor++];
      each([&](Vehicle& vehicle) { vehicle.failRotor(failure.first, s.motor_fail_efficiency); });
      events.push_back({"motor_failures", failure.second, t, true, failure.first});
    }
    gyro_offsets.update("gyro_offsets", s.gyro_offsets, t, events);
    gyro_stuck.update("gyro_stuck", s.gyro_stuck, t, events);
  }

  void applyGyro(const Scenario& s, Vec3& gyro, double& hold) const {
    auto& value = gyro[s.gyro_stuck_axis];
    if (gyro_offsets.active) value += s.gyro_offset;
    if (gyro_stuck.started) hold = value;
    if (gyro_stuck.active) value = hold;
  }

  // A short window between samples cannot affect the instrument. Log changes
  // only when observed, including the first healthy sample after recovery.
  void sample(const Scenario& s, double t, FlightSamples due) {
    if (due.gps) {
      gps_outages.update("gps_outages", s.gps_outages, t, events);
      if (gpsValid()) {
        gps_glitches.update("gps_glitches", s.gps_glitches, t, events);
        gps_spoofs.update("gps_spoofs", s.gps_spoofs, t, events);
        gps_offset.x() = gps_glitches.active ? s.gps_glitch_offset : 0.0;
        gps_offset.y() = gps_spoofs.active ? s.gps_spoof_rate * (t - windowStart(s.gps_spoofs, t)) : 0.0;
      }
    }
    if (due.baro) {
      baro_frozen.update("baro_frozen", s.baro_frozen, t, events);
      baro_biases.update("baro_biases", s.baro_biases, t, events);
    }
    if (due.mag) {
      mag_outages.update("mag_outages", s.mag_outages, t, events);
      if (magValid()) {
        mag_disturbances.update("mag_disturbances", s.mag_disturbances, t, events);
        mag_offset = mag_disturbances.active ? s.mag_disturbance : 0.0;
      }
    }
    if (due.vo) vo_outages.update("vo_outages", s.vo_outages, t, events);
  }

  double barometer(const Scenario& s, double value, double& hold) const {
    if (baro_frozen.started) hold = value;
    return (baro_frozen.active ? hold : value) + baroBias(s);
  }
};

}  // namespace kestrel
