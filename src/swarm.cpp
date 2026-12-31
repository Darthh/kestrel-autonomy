#include "kestrel/swarm.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <iomanip>
#include <limits>
#include <memory>
#include <sstream>
#include <string>
#include <utility>

#include "kestrel/daa.hpp"
#include "kestrel/emitters.hpp"
#include "kestrel/imm.hpp"
#include "kestrel/json.hpp"
#include "kestrel/link_budget.hpp"
#include "kestrel/perception.hpp"
#include "kestrel/rng.hpp"
#include "kestrel/simulation.hpp"
#include "kestrel/tracking.hpp"

namespace kestrel {
namespace {

constexpr double kReward = 1000.0;
constexpr double kDiscount = 0.995;          // per second of flight before the lane is finished
constexpr double kCoordinationPeriod = 1.0;  // s between broadcasts
constexpr double kLostAfter = 10.0;          // s of silence before an agent is presumed lost
constexpr double kFormed = 5.0;              // m from its place that counts as in formation
constexpr double kCloseUp = 20.0;            // s to close up after a drone joins or leaves, before the shape is measured
constexpr double kPadSpacing = 30.0;         // m between launch pads
constexpr double kOutbidMargin = 1.05;       // a bid must beat the holder's by 5 % to take a lane
constexpr double kBeaconPeriod = 0.2;        // s between position beacons (collision avoidance)
constexpr double kBeaconExpiry = 2.0;        // s after which a neighbour's last beacon is forgotten
constexpr double kCueSigma = 30.0;           // m, how roughly each ground vehicle is cued
constexpr double kTrackAccel = 0.5;          // m/s^2, manoeuvre noise of the ground-vehicle tracks
constexpr double kCameraPeriod = 0.2;        // s between camera frames when tracking
constexpr double kHomeMargin = 45.0;         // s of slack when a tracker works out when to head home
constexpr double kStaleAfter = 3.0;          // s without a detection before a tracker starts searching
constexpr double kLatencyJitter = 0.25;      // each message's delay is the latency +- this share of it
constexpr double kBudgetBeaconPeriod = 0.5;  // s between beacons when bandwidth is limited
constexpr double kDeadReckonGrowth = 1.0;    // m/s: how fast an old beacon's position uncertainty grows
constexpr double kRelayAfter = 5.0;          // s of silence before a teammate flies out to relay (relay_hold)
constexpr double kRelayGiveUp = 90.0;        // s of silence after which a relay stops waiting
constexpr double kMissileFlight = 6.0;       // s from an air-defense launch to impact
constexpr double kRadarMast = 4.0;           // m above the ground of an air-defence platform's radar
constexpr double kRadarWavelength = 0.03;    // m (X band): its line of sight clears the terrain by 60 % of this Fresnel zone
constexpr double kLookoutPad = 50.0;         // m a lookout keeps outside a known envelope, past the planner's own margin
constexpr double kThreatLead = 30.0;         // s of a moving air defence's travel added to its envelope
constexpr double kCueHold = 30.0;            // s a cued radar stays on after a drone was last seen
constexpr double kThreatSigmas = 1.5;        // how many sigma of doubt about a radar's place are added to its envelope
constexpr double kEmitterForget = 120.0;     // s of silence after which a radar once heard is no longer kept clear of
constexpr double kRelayRelease = 0.8;        // a relay stands down once the two ends are this share of comm_range apart
constexpr double kRelayArrive = 50.0;        // m from its hold point at which a relay counts as in place
constexpr double kPlanAhead = 60.0;          // s of teammates' routes a relay looks ahead for a radio split
constexpr double kPlanStep = 2.0;            // s between the predicted moments it checks
constexpr double kPlanMargin = 10.0;         // s early a relay means to be in place: it has to speed up, and the far drone moves on
constexpr double kSplitShare = 0.9;          // a split is predicted beyond this share of comm_range; a relay out stays until kRelayRelease
// Detect-and-avoid sensor for the non-cooperative intruder, read at the beacon rate: by
// default an ideal one, all-round with constant noise; daa_sensor = radar swaps in daa.hpp's radar.
constexpr double kIntruderRange = 1000.0;    // m
constexpr double kIntruderSigma = 3.0;       // m per axis, relative position
constexpr double kTurning = 0.5;             // probability above which an aircraft is taken to be turning
constexpr double kIntruderAccel = 2.0;       // m/s^2, manoeuvre noise of the intruder track

constexpr double kAlertHold = 4.0;           // s an alert outlasts its cause, unless a higher one replaces it: DO-365's minimum (NASA/TM-2016-219366)
constexpr double kAlertSpeedSigma = 10.0;    // m/s: a track whose velocity is less certain raises no alert

RadarSpec daaRadar(const Scenario& s) {
  RadarSpec r;
  r.half_azimuth = s.daa_fov[0] * kPi / 180.0;
  r.half_elevation = s.daa_fov[1] * kPi / 180.0;
  r.range = s.daa_range;
  return r;
}

WellClear wellClear(const Scenario& s) {
  WellClear wc;
  wc.horizontal = s.well_clear.at(0);
  wc.vertical = s.well_clear.at(1);
  wc.tau = s.well_clear.size() > 2 ? s.well_clear[2] : 0.0;
  return wc;
}

// Speed a vehicle flies its lanes at: a VTOL or tail-sitter flies them on the wing.
double laneSpeed(const Scenario& s) { return s.airframe == "multirotor" ? s.cruise_speed : s.wing_speed; }

// Each wing needs its own survey height, even in an all-wing fleet. Rotors share the
// nominal height and use horizontal avoidance. Keep solo flights at the requested height.
Scenario agentScenario(const Scenario& s, int i) {
  Scenario si = s;
  if (!s.airframes.empty()) si.airframe = s.airframes.at(static_cast<std::size_t>(i));
  if (s.agents > 1 && si.airframe != "multirotor") {
    si.wing_band = Scenario::kWingBand * (i + 1);
    si.altitude += si.wing_band;
  }
  // Each drone has its own sensors, and only the faults that are its own.
  si.sensor_faults.erase(std::remove_if(si.sensor_faults.begin(), si.sensor_faults.end(), [&](const SensorFault& f) { return f.agent >= 0 && f.agent != i; }),
                         si.sensor_faults.end());
  // One line of launch pads, or for a larger team rows of ten, one behind another.
  constexpr int kRow = 10;
  if (s.agents <= Scenario::kMaxWings) si.home = {0.0, (i - 0.5 * (s.agents - 1)) * kPadSpacing};
  else si.home = {-kPadSpacing * std::floor(1.0 * i / kRow), (i % kRow - 0.5 * (kRow - 1)) * kPadSpacing};
  return si;
}

// (entry, exit): enter at the end nearer `from`.
std::pair<Vec2, Vec2> entryExit(const Lane& lane, const Vec2& from) {
  const Vec2 a = lane.a.head<2>(), b = lane.b.head<2>();
  return (a - from).norm() <= (b - from).norm() ? std::make_pair(a, b) : std::make_pair(b, a);
}

}  // namespace

double intersectedRangeSigma(const Vec3& own, const Mat3& own_cov, const Vec3& anchor, const Mat3& anchor_cov,
                             double sigma) {
  const Vec3 d = own - anchor;
  const Vec3 u = d.norm() > 1e-6 ? Vec3(d.normalized()) : Vec3::UnitX();
  const double along = u.dot(anchor_cov * u);
  const double one = sq(sigma) + along;  // the variance one range gives along the line of sight
  const double prior = u.dot(own_cov * u);
  if (prior <= one * (1.0 + 1e-6)) return 0.0;
  // A Kalman update with noise R takes the prior along u to prior * R / (prior + R); pick R so that is `one`.
  return std::sqrt(one * prior / (prior - one) - along);
}

CbbaAgent::CbbaAgent(int id, std::vector<Lane> lanes, double speed, std::size_t max_bundle)
    : id_(id), lanes_(std::move(lanes)), speed_(speed), max_bundle_(max_bundle), winner_(lanes_.size(), -1),
      bid_(lanes_.size(), 0.0), done_(lanes_.size(), 0) {}

void CbbaAgent::setInProgress(int lane, const Vec2& exit) {
  progress_lane_ = lane;
  progress_exit_ = exit;
}

std::pair<Vec2, Vec2> CbbaAgent::legOf(int lane, const Vec2& at) const {
  if (lane == progress_lane_) return {at, progress_exit_};  // already on it: only the rest is left
  return entryExit(lanes_[static_cast<std::size_t>(lane)], at);
}

double CbbaAgent::reward(int j) const {
  const Lane& lane = lanes_[static_cast<std::size_t>(j)];
  return kReward * lane.weight * (lane.preferred == id_ ? 1.5 : 1.0);
}

double CbbaAgent::score(const Vec2& position, const std::vector<int>& path, double now) const {
  Vec2 at = position;
  double t = now, total = 0.0;
  for (const int j : path) {
    const auto [in, out] = legOf(j, at);
    t += ((in - at).norm() + (out - in).norm()) / speed_;
    total += reward(j) * std::pow(kDiscount, t);
    at = out;
  }
  return total;
}

bool CbbaAgent::buildBundle(const Vec2& position, double now) {
  // Re-score the lanes already held from the current path, so a claim reflects when this
  // agent will really finish it. A holder that falls behind (because it inserted other lanes
  // ahead, or was slowed) then loses the lane to anyone who can finish it sooner.
  {
    Vec2 at = position;
    double t = now;
    for (const int j : path_) {
      const auto [in, out] = legOf(j, at);
      t += ((in - at).norm() + (out - in).norm()) / speed_;
      bid_[static_cast<std::size_t>(j)] = reward(j) * std::pow(kDiscount, t);
      at = out;
    }
  }
  // Use only locally received completions to unlock the next pass.
  const auto pending = std::find(done_.begin(), done_.end(), 0);
  if (pending == done_.end()) return false;
  const int pass = lanes_[static_cast<std::size_t>(pending - done_.begin())].pass;
  bool grew = false;
  while (bundle_.size() < max_bundle_) {
    const double base = score(position, path_, now);
    int best = -1;
    std::size_t best_pos = 0;
    double best_gain = 0.0;
    for (std::size_t j = 0; j < lanes_.size(); ++j) {
      if (done_[j] || winner_[j] == id_ || lanes_[j].pass != pass) continue;
      const bool locked_front = !path_.empty() && path_.front() == progress_lane_;
      for (std::size_t pos = locked_front ? 1 : 0; pos <= path_.size(); ++pos) {
        std::vector<int> trial = path_;
        trial.insert(trial.begin() + static_cast<long>(pos), static_cast<int>(j));
        const double gain = score(position, trial, now) - base;
        const bool beats = winner_[j] < 0 || gain > kOutbidMargin * bid_[j];
        if (beats && gain > best_gain) {
          best = static_cast<int>(j);
          best_pos = pos;
          best_gain = gain;
        }
      }
    }
    if (best < 0) break;
    bundle_.push_back(best);
    path_.insert(path_.begin() + static_cast<long>(best_pos), best);
    winner_[static_cast<std::size_t>(best)] = id_;
    bid_[static_cast<std::size_t>(best)] = best_gain;
    grew = true;
  }
  return grew;
}

CbbaAgent::Message CbbaAgent::message() const { return {id_, winner_, bid_, done_}; }

bool CbbaAgent::receive(const Message& m) {
  const int k = m.from;
  if (m.done.size() != done_.size()) return false;  // malformed or from another auction
  for (std::size_t j = 0; j < done_.size(); ++j) done_[j] = done_[j] || m.done[j];
  if (k < 0 || m.winner.size() != lanes_.size() || m.bid.size() != lanes_.size()) return false;  // not for this auction
  if (const auto [it, fresh] = newest_.emplace(k, m.stamp); !fresh) {
    if (m.stamp < it->second) return false;  // a stale copy: newer claims already heard
    it->second = m.stamp;
  }
  for (std::size_t j = 0; j < lanes_.size(); ++j) {
    if (done_[j]) continue;
    if (m.winner[j] == k) {  // the sender's own claim
      const bool better = winner_[j] == k || winner_[j] < 0 || m.bid[j] > bid_[j] + 1e-9 ||
                          (std::abs(m.bid[j] - bid_[j]) <= 1e-9 && k < winner_[j]);
      if (better) {
        winner_[j] = k;
        bid_[j] = m.bid[j];
      }
    } else if (winner_[j] == k) {  // the sender has let it go
      winner_[j] = -1;
      bid_[j] = 0.0;
    }
  }
  for (std::size_t i = 0; i < bundle_.size(); ++i) {
    const auto j = static_cast<std::size_t>(bundle_[i]);
    if (done_[j] || winner_[j] != id_) {
      const bool lost = !done_[j];
      releaseFrom(i);
      return lost;
    }
  }
  return false;
}

void CbbaAgent::releaseFrom(std::size_t index) {
  for (std::size_t i = index; i < bundle_.size(); ++i) {
    const auto j = static_cast<std::size_t>(bundle_[i]);
    if (winner_[j] == id_) {
      winner_[j] = -1;
      bid_[j] = 0.0;
    }
    path_.erase(std::remove(path_.begin(), path_.end(), bundle_[i]), path_.end());
  }
  bundle_.resize(index);
}

void CbbaAgent::markDone(int lane) {
  done_[static_cast<std::size_t>(lane)] = 1;
  bundle_.erase(std::remove(bundle_.begin(), bundle_.end(), lane), bundle_.end());
  path_.erase(std::remove(path_.begin(), path_.end(), lane), path_.end());
}

void CbbaAgent::forget(int agent) {
  for (std::size_t j = 0; j < lanes_.size(); ++j) {
    if (winner_[j] == agent && !done_[j]) {
      winner_[j] = -1;
      bid_[j] = 0.0;
    }
  }
}

std::vector<Vec3> CbbaAgent::waypoints(const Vec2& position) const {
  std::vector<Vec3> out;
  Vec2 at = position;
  for (const int j : path_) {
    const Lane& lane = lanes_[static_cast<std::size_t>(j)];
    const auto [in, out_end] = entryExit(lane, at);
    out.emplace_back(in.x(), in.y(), lane.a.z());
    out.emplace_back(out_end.x(), out_end.y(), lane.a.z());
    at = out_end;
  }
  return out;
}

bool CbbaAgent::allDone() const {
  return std::all_of(done_.begin(), done_.end(), [](char d) { return d != 0; });
}

struct SwarmWorld::Impl {
  struct PlanItem {
    int lane;
    std::size_t exit_index;  // index of the lane's exit in the agent's waypoint list
    bool started = false;    // kept from the last plan: its entry is already behind the vehicle
    bool blocked = false;    // and was skipped
  };

  Impl(const Scenario& scenario, std::uint64_t seed_)
      : s(scenario), seed(seed_), lanes(surveyLanes(scenario)), n(scenario.agents), un(static_cast<std::size_t>(n)),
        radio(seed_ * 7919 + 1), beacon_rng(seed_ * 104729 + 3), coop_rng(seed_ * 15485863 + 5),
        lag_rng(seed_ * 32452843 + 7), intruder_rng(seed_ * 49979687 + 9), pk_rng(seed_ * 86028121 + 11),
        radar_rng(seed_ * 122949823 + 13), jam_rng(seed_ * 122949823 + 17), platforms(scenario.platforms) {
    for (std::size_t q = 0; q < platforms.size(); ++q) {
      if (platforms[q].tracked()) tracked.push_back(q);
      if (platforms[q].spec().air) aircraft.push_back(q);
    }
    for (int i = 0; i < n; ++i) {
      const Scenario si = agentScenario(s, i);
      homes.push_back(si.home);
      agents.push_back(std::make_unique<AgentSim>(si, seed * 1000 + static_cast<std::uint64_t>(i),
                                                  nullptr, nullptr, seed * 1000));
      cbba.emplace_back(i, lanes, laneSpeed(si));  // in a mixed fleet, lanes go to whoever finishes them sooner
      multirotor.push_back(si.airframe == "multirotor");
      speed.push_back(laneSpeed(si));
    }
    relay_for.assign(un, -1);
    jammer_found.assign(un, -1.0);
    if (inFormation()) {
      for (int i = 0; i < n; ++i) pilots.emplace_back(i, n, s.formation);
      formation_count.assign(un, 0);
      left_formation.assign(un, 0);
    }
    waiting.assign(un, 0);
    sorties.assign(un, 1);
    swap_done.assign(un, std::numeric_limits<double>::infinity());
    relay_arrived.assign(un, -1.0);
    relay_ended.assign(un * un, -1.0);
    intruder_tracks.assign(un, std::vector<IntruderTrack>(aircraftCount()));
    out_of_well_clear.assign(un, 0);
    alert_level.assign(un, kNoAlert);
    encounters.assign(un, std::vector<Encounter>(aircraftCount()));
    last_ended.assign(un, -1);
    recalled.assign(un, 0);
    fail_at.assign(un, std::numeric_limits<double>::infinity());
    impact_at.assign(un, std::numeric_limits<double>::infinity());
    impact_pk.assign(un, 1.0);
    shot_down.assign(un, 0);
    platform_log.resize(platforms.size());
    radars.resize(platforms.size());
    for (Radar& r : radars) {
      r.drones.resize(un);
      r.power = radar_rng.normal(kPowerSigma);
    }
    emitters.assign(un, std::vector<EmitterTrack>(platforms.size()));
    emitter_log.assign(un, std::vector<std::vector<std::array<double, 4>>>(platforms.size()));
    setFailures();
    alive.assign(un, 1);
    heard.assign(un * un, 0.0);
    forgotten.assign(un * un, 0);
    plan.resize(un);
    done_by.assign(lanes.size(), -1);
    done_at.assign(lanes.size(), -1.0);
    tracks.resize(un);
    fusions.assign(un, 0);
    last_beacon.assign(un * un, {-1.0, Neighbour{}});
    max_error.assign(un, 0.0);
    tokens.assign(un, mostTokens());
    sent.assign(un, 0);
    shed.assign(un, 0);
    beacon_due.assign(un, 0.0);
    relay_store.assign(un, std::vector<CbbaAgent::Message>(un));
    relayed.assign(un, std::vector<double>(un, -1.0));
    dt = 1.0 / s.sensors.imu_rate;
    steps = std::lround(s.duration / dt);
    if (tracking()) {
      // The vehicles are the scenario's random traffic, or else its non-blue ground platforms.
      double cue_speed = s.target_speed;
      if (s.ground_targets > 0) {
        traffic = std::make_unique<GroundTraffic>(s.ground_targets, s.survey, s.target_speed, seed * 7 + 11, s.road_spacing);
      } else {
        cue_speed = 0.0;
        for (std::size_t q : tracked) cue_speed = std::max(cue_speed, platforms[q].speed);
      }
      roads = RoadGrid{s.survey, s.road_spacing};
      Rng cue(seed * 13 + 17);
      for (const Vec2& p : vehiclePositions()) {
        TargetTrack tr;
        tr.x << p.x() + cue.normal(kCueSigma), p.y() + cue.normal(kCueSigma), 0.0, 0.0;
        tr.P.diagonal() << sq(kCueSigma), sq(kCueSigma), sq(cue_speed), sq(cue_speed);
        target_tracks.push_back(tr);
      }
      target_log.resize(target_tracks.size());
      CameraSpec cam;
      cam.half_angle = 0.5 * s.camera_fov * kPi / 180.0;
      cam.detect_prob = s.detect_prob;
      cam.false_alarms = 0.0;
      cam.max_range = s.camera == "gimbal" ? s.camera_range : 0.0;
      for (int i = 0; i < n; ++i) cameras.push_back(std::make_unique<SarCamera>(cam, std::vector<Vec2>{}, seed * 1000 + 500 + static_cast<std::uint64_t>(i)));
      task.assign(un, -1);
    }
  }

  bool tracking() const { return s.mission_type == "track"; }
  bool inFormation() const { return s.mission_type == "formation"; }

  // Five times a second: each drone says where it is in the formation, and flies on from what it has heard.
  void holdFormation() {
    for (std::size_t i = 0; i < un; ++i) {
      if (!running(i)) continue;
      Mission& m = agents[i]->mission();
      FormationPilot& pilot = pilots[i];
      const Vec2 v = pilot.fly(t, kBeaconPeriod, position(i), m.steerable());
      if (!m.steerable()) {
        if (pilot.progress() > 0.0 && m.returning() && left_formation[i] == 0) events.push_back({t, static_cast<int>(i), "formation_left", ""});
        left_formation[i] = pilot.progress() > 0.0;
      } else if (pilot.finished() && (pilot.place() - position(i)).norm() < kFormed) {
        m.release();
        m.closeSurvey();
        events.push_back({t, static_cast<int>(i), "formation_complete", ""});
      } else {
        m.steer({false, Vec3::Zero(), Vec3(v.x(), v.y(), 0.0), false});
        if (pilot.count() != formation_count[i]) events.push_back({t, static_cast<int>(i), "formation", "place " + std::to_string(pilot.slot() + 1) + " of " + std::to_string(pilot.count())});
        formation_count[i] = pilot.count();
      }
      if (!spend(i, 0.0)) continue;
      for (std::size_t j = 0; j < un; ++j) {
        if (j != i && running(j) && hears(j, i, radio)) formation_mail.push_back({t + (s.comm_latency > 0.0 ? delay() : 0.0), j, pilot.message(t)});
      }
    }
    for (std::size_t q = 0; q < formation_mail.size();) {
      if (formation_mail[q].deliver_at > t) {
        ++q;
        continue;
      }
      pilots[formation_mail[q].to].hear(formation_mail[q].message);
      formation_mail[q] = formation_mail.back();
      formation_mail.pop_back();
    }
  }

  // How far the shape is from what it should be, whatever way the whole of it is off: each drone's true place
  // against the others', once the route has begun and nobody is still closing up after a loss.
  void measureFormation() {
    std::vector<std::size_t> in;
    double s0 = 0.0;
    for (std::size_t i = 0; i < un; ++i) {
      if (running(i) && agents[i]->mission().steerable()) in.push_back(i), s0 += pilots[i].progress();
    }
    if (in.size() != formed) formed = in.size(), formed_at = t;
    if (in.size() < 2 || t - formed_at < kCloseUp) return;
    s0 /= static_cast<double>(in.size());
    if (s0 <= 0.0 || pilots[in[0]].finished()) return;
    const double h = pilots[in[0]].heading(s0);
    Vec2 middle = Vec2::Zero();
    for (std::size_t i : in) middle += agents[i]->truth().p.head<2>() / static_cast<double>(in.size());
    for (std::size_t q = 0; q < in.size(); ++q) {
      const Vec2 slot = formationSlot(s.formation, pilots[in[q]].slot(), static_cast<int>(in.size()));
      const Vec2 want(std::cos(h) * slot.x() - std::sin(h) * slot.y(), std::sin(h) * slot.x() + std::cos(h) * slot.y());
      const double off = (agents[in[q]]->truth().p.head<2>() - middle - want).norm();
      formation_sum += off * off;
      ++formation_samples;
      formation_worst = std::max(formation_worst, off);
    }
  }

  // True positions of the ground vehicles a track mission follows.
  std::vector<Vec2> vehiclePositions() const {
    if (traffic) return traffic->positions();
    std::vector<Vec2> out;
    out.reserve(tracked.size());
    for (std::size_t q : tracked) out.push_back(platforms[q].p.head<2>());
    return out;
  }

  // The search radar of each red air defence (sam_radar), once a turn: it looks for every airborne
  // drone, and every drone in range of its beam hears it.
  void sweepRadars() {
    for (std::size_t q = 0; q < platforms.size(); ++q) {
      const Platform& sam = platforms[q];
      Radar& r = radars[q];
      if (sam.side != "red" || sam.spec().radar_range <= 0.0 || t < r.next) continue;
      r.next += s.sam_radar[1];
      if (s.sam_cue > 0.0 && droneSeenFromTheGround()) r.cued_until = t + kCueHold;
      const bool on = s.sam_cue > 0.0 ? t < r.cued_until
                                      : s.sam_blink.empty() || std::fmod(t, s.sam_blink[0] + s.sam_blink[1]) < s.sam_blink[0];
      const Vec3 mast = sam.p - Vec3(0.0, 0.0, kRadarMast);
      for (std::size_t i = 0; i < un; ++i) {
        LookTrack& look = r.drones[i];
        if (!on || !airborne(i)) {
          look = {};
          continue;
        }
        const Vec3 drone = agents[i]->truth().p;
        const bool clear = radioClear(agents[i]->terrain(), mast, drone, kRadarWavelength);
        const bool before = look.held;
        look.look(radar_rng.uniform() < (clear ? searchLookProb(s.sam_radar[0], mast, drone) : 0.0));
        if (look.held && !before) events.push_back({t, static_cast<int>(i), "radar_track", sam.kind + std::to_string(q + 1) + " has a track"});
        if (clear && s.threats == "emitters" && (drone - mast).norm() <= s.esm_range) hearRadar(i, q, mast - drone);
      }
    }
  }

  // gps_jammers_known = 0: each drone tells the others how loud it hears the jamming, and works out for itself where it comes from.
  void shareJamming() {
    for (std::size_t i = 0; i < un; ++i) {
      if (!running(i)) continue;
      for (const JamReading& r : agents[i]->takeJamReadings()) {
        if (!spend(i, 0.0)) continue;
        for (std::size_t j = 0; j < un; ++j) {
          if (j != i && running(j) && hears(j, i, jam_rng)) agents[j]->hearJamming(r);
        }
      }
      if (jammer_found[i] < 0.0 && agents[i]->foundJammer()) {
        jammer_found[i] = t;
        events.push_back({t, static_cast<int>(i), "jammer_found", ""});
      }
    }
  }

  bool droneSeenFromTheGround() const {
    for (const Platform& p : platforms) {
      if (p.side != "red" || p.spec().air) continue;
      const Vec3 eye = p.p - Vec3(0.0, 0.0, kRadarMast);
      for (std::size_t i = 0; i < un; ++i) {
        if (airborne(i) && (agents[i]->truth().p - eye).norm() <= s.sam_cue && radioClear(agents[i]->terrain(), eye, agents[i]->truth().p, 0.0)) return true;
      }
    }
    return false;
  }

  // Drone i hears the radar of platform q, truly at `rel` from it, and tells whoever its radio reaches.
  // shortcut: each radar is known by its signal, and a bearing arrives at once whatever comm_latency; add association and queueing if radars must be told apart or bearings age on the way.
  void hearRadar(std::size_t i, std::size_t q, const Vec3& rel) {
    const NavFilter& f = agents[i]->navigation();
    const double range = rel.norm() * std::exp(radars[q].power + radar_rng.normal(kSweepSigma)), noise = s.esm_sigma * kPi / 180.0;
    const Bearing b{position(i), std::atan2(rel.y(), rel.x()) + radar_rng.normal(noise),
                    std::hypot(noise, Mission::horizontalSigma(f.cov().block<3, 3>(0, 0)) / range), range};
    if (!emitters[i][q].heard()) events.push_back({t, static_cast<int>(i), "radar_heard", platforms[q].kind + std::to_string(q + 1)});
    emitters[i][q].hear(b, t);
    if (!spend(i, 0.0)) return;
    for (std::size_t j = 0; j < un; ++j) {
      if (j != i && running(j) && hears(j, i, radar_rng)) emitters[j][q].hear(b, t);
    }
  }

  // Red air-defence platforms: each fires at the nearest airborne drone within radar range and in
  // line of sight that has no missile on its way, at most one launch per reload. With sam_radar it
  // also needs its radar's track of the drone.
  // shortcut: the missile's flight time is set at launch from the range then; add fly-out kinematics if drones are to outrun missiles.
  void engage() {
    for (std::size_t q = 0; q < platforms.size(); ++q) {
      Platform& sam = platforms[q];
      const PlatformKind& kind = sam.spec();
      if (sam.side != "red" || sam.missiles <= 0 || t < sam.ready) continue;
      const Vec3 radar = sam.p - Vec3(0.0, 0.0, kRadarMast);
      int pick = -1;
      double range = kind.radar_range;
      for (std::size_t i = 0; i < un; ++i) {
        if (!airborne(i) || std::isfinite(impact_at[i]) || (!s.sam_radar.empty() && !radars[q].drones[i].held)) continue;
        const double d = (agents[i]->truth().p - radar).norm();
        if (d <= range && radioClear(agents[i]->terrain(), radar, agents[i]->truth().p, kRadarWavelength)) {
          range = d;
          pick = static_cast<int>(i);
        }
      }
      if (pick < 0) continue;
      --sam.missiles;
      sam.ready = t + kind.reload;
      const double flight = range / kind.missile_speed;
      impact_at[static_cast<std::size_t>(pick)] = t + flight;
      impact_pk[static_cast<std::size_t>(pick)] = kind.pk;
      std::ostringstream detail;
      detail << sam.kind << q + 1 << " launch, impact in " << std::fixed << std::setprecision(1) << flight << " s";
      events.push_back({t, pick, "missile_inbound", detail.str()});
    }
  }

  // Camera frames: each drone looks down; detections, geolocated through its own estimate and
  // carrying no identity, are associated to the shared track picture.
  void look() {
    for (std::size_t i = 0; i < un; ++i) {
      if (!airborne(i) || -agents[i]->truth().p.z() < 10.0) continue;
      cameras[i]->setTargets(vehiclePositions());
      const NavFilter& f = agents[i]->navigation();
      // A gimbal points where the drone believes its tasked vehicle is, from where it believes it is.
      Vec3 aim;
      const bool aimed = s.camera == "gimbal" && task[i] >= 0;
      if (aimed) {
        TargetTrack tr = target_tracks[static_cast<std::size_t>(task[i])];
        tr.predictTo(t, kTrackAccel);
        aim = (Vec3(tr.x(0), tr.x(1), 0.0) - f.state().p).normalized();
      }
      updateTracks(target_tracks, cameras[i]->observe(agents[i]->truth().p, agents[i]->truth().q, f.state(), f.cov(), aimed ? &aim : nullptr),
                   t, kTrackAccel, {s.association, s.detect_prob, roads.enabled() && s.road_prediction ? &roads : nullptr});
    }
  }

  // The red air defences drone i knows of, as no-fly zones: reach plus threat_margin around each,
  // where it is now, plus as far as it drives in kThreatLead, so a moving envelope does not sweep
  // over a drone waiting at its edge. With threats = emitters, those it has heard, around where it
  // thinks they are, plus how unsure it is. The signal gives the kind away, and so the reach.
  std::vector<Zone> threatZones(std::size_t i) const {
    std::vector<Zone> out;
    for (std::size_t q = 0; q < platforms.size(); ++q) {
      const Platform& p = platforms[q];
      if (p.side != "red" || p.spec().radar_range <= 0.0) continue;
      Vec2 at = p.p.head<2>(), v = p.v.head<2>();
      double unsure = 0.0;
      if (s.threats == "emitters") {
        EmitterTrack e = emitters[i][q];
        if (!e.heard() || t - e.lastHeard() > kEmitterForget) continue;
        e.predictTo(t);
        at = e.position(), v = e.velocity(), unsure = kThreatSigmas * e.sigma();
      }
      out.push_back({at, p.spec().radar_range + s.threat_margin + unsure + kThreatLead * v.norm()});
    }
    return out;
  }

  // Each drone's planner and safety monitor keep out of the known envelopes as they move.
  void briefThreats() {
    for (std::size_t i = 0; i < un; ++i) {
      if (!running(i)) continue;
      const std::vector<Zone> threats = threatZones(i);
      Scenario si = agentScenario(s, static_cast<int>(i));
      si.no_fly_zones.insert(si.no_fly_zones.end(), threats.begin(), threats.end());
      agents[i]->updateScenario(si);
    }
  }

  // Where drone i can watch `target` from without entering an envelope it knows of. A drone inside one, or at its
  // edge, first flies straight out; otherwise the target itself when it is clear of them all, else
  // the nearest point outside the envelope holding it, on the target's side.
  // shortcut: one envelope at a time; a lookout inside a second, overlapping envelope is left to the planner and safety monitor.
  Vec2 lookout(std::size_t i, const Vec2& target) const {
    const Vec2 from = position(i);
    const std::vector<Zone> zones = threatZones(i);
    for (const Zone& z : zones) {
      const Vec2 out = from - z.center;
      const double clear = z.radius + kLookoutPad;
      if (out.norm() < clear) return z.center + clear * (out.norm() > 1.0 ? Vec2(out.normalized()) : Vec2(1.0, 0.0));
    }
    for (const Zone& z : zones) {
      const Vec2 off = target - z.center;
      const double clear = z.radius + kLookoutPad;
      if (off.norm() >= clear) continue;
      const Vec2 away = off.norm() > 1.0 ? off : from - z.center;  // a target on top of the threat: watch from the drone's side
      return z.center + clear * (away.norm() > 1.0 ? Vec2(away.normalized()) : Vec2(1.0, 0.0));
    }
    return target;
  }

  // Sensor tasking, once a second: each drone flies to where its vehicle will be when it gets there.
  void taskTrackers() {
    for (TargetTrack& tr : target_tracks) {
      tr.predictTo(t, kTrackAccel);
      tr.clampTo(s.survey);
    }
    std::vector<Vec2> where(un, Vec2::Constant(1e9));  // far away: not assignable
    for (std::size_t i = 0; i < un; ++i) {
      if (running(i) && !agents[i]->mission().returning()) where[i] = position(i);
    }
    const double footprint = s.altitude * std::tan(0.5 * s.camera_fov * kPi / 180.0);
    std::vector<int> next = assignTracks(where, target_tracks, s.cruise_speed, footprint, s.tasking, task);
    for (std::size_t i = 0; i < un; ++i) {
      if (!running(i)) continue;
      if (agents[i]->mission().returning()) {
        task[i] = -1;
        continue;
      }
      // Head home in time to land before the end: cruise back, then descend at about 1 m/s.
      const double home_dist = (position(i) - Vec2(homes[i][0], homes[i][1])).norm();
      if (t >= s.duration - (home_dist / s.cruise_speed + s.altitude / 1.0 + kHomeMargin)) {
        agents[i]->mission().setWaypoints({});  // drop the tracking goal, or it is flown first
        agents[i]->mission().closeSurvey();
        tracking_until = std::min(tracking_until, t);
        continue;
      }
      if (next[i] != task[i]) events.push_back({t, static_cast<int>(i), "tasked", "vehicle " + std::to_string(next[i])});
      task[i] = next[i];
      if (task[i] < 0) continue;
      const TargetTrack& tr = target_tracks[static_cast<std::size_t>(task[i])];
      const double travel = (tr.x.head<2>() - position(i)).norm() / s.cruise_speed;
      Vec2 goal = tr.x.head<2>() + tr.x.tail<2>() * travel;
      // Arrived but the vehicle is not in view, and the track is wider than the camera sees:
      // spiral out around the prediction, as far as its 2-sigma, at about cruise speed.
      const double since = t - tr.last_seen;
      const double sigma = std::sqrt(tr.positionCov().trace());
      if (since > kStaleAfter && (goal - position(i)).norm() < 2.0 * footprint && 2.0 * sigma > footprint) {
        const double r = std::min(2.0 * sigma, 0.5 * footprint + 3.0 * (since - kStaleAfter));
        const double angle = s.cruise_speed * (since - kStaleAfter) / std::max(r, footprint);
        goal += r * Vec2(std::cos(angle), std::sin(angle));
      }
      if (s.threats != "none") goal = lookout(i, goal);
      agents[i]->mission().setWaypoints({Vec3(goal.x(), goal.y(), -agents[i]->scenario().altitude)}, {1});
    }
  }

  void setFailures() {
    for (std::size_t i = 0; i < un; ++i) fail_at[i] = std::numeric_limits<double>::infinity();
    for (const auto& [agent, at] : s.agent_failures) {
      if (agent >= 0 && agent < n) fail_at[static_cast<std::size_t>(agent)] = std::min(fail_at[static_cast<std::size_t>(agent)], at);
    }
  }

  bool running(std::size_t i) const { return alive[i] && !agents[i]->done(); }
  bool airborne(std::size_t i) const { return running(i) && agents[i]->mission().airborne(); }
  Vec2 position(std::size_t i) const { return agents[i]->navigation().state().p.head<2>(); }
  bool radioJammed(std::size_t i) const { return coveredByAny(agents[i]->truth().p.head<2>(), s.comm_jammers, t); }
  bool terrainClear(std::size_t i, std::size_t j) const {
    return !s.radio_terrain || radioClear(agents[i]->terrain(), agents[i]->truth().p, agents[j]->truth().p);
  }
  // Whether j's message reaches i this time. With link_budget: its SNR, faded per packet, must
  // clear kSnrDecodeDb, then the comm_drop loss; else range, drop, jammers and terrain as before.
  bool hears(std::size_t i, std::size_t j, Rng& rng) {
    if (!s.link_budget) {
      return (position(i) - position(j)).norm() <= s.comm_range && rng.uniform() >= s.comm_drop && !radioJammed(i) &&
             !radioJammed(j) && terrainClear(i, j);
    }
    const double snr = linkSnrDb(s.link, agents[j]->truth().p, agents[i]->truth().p,
                                 s.radio_terrain ? &agents[i]->terrain() : nullptr, s.comm_jammers, t);
    const bool ok = snr + s.link.fade_db * rng.normal() >= kSnrDecodeDb && rng.uniform() >= s.comm_drop;
    ++link_tries;
    link_heard += ok ? 1 : 0;
    return ok;
  }

  // The lane agent i is flying right now (entry reached, exit not yet), if it still owns it.
  int laneInProgress(std::size_t i) const {
    const Mission& m = agents[i]->mission();
    const std::size_t next = m.nextWaypoint();
    const auto& owned = cbba[i].path();
    for (const PlanItem& item : plan[i]) {
      if (item.exit_index == next && (next > 0 || item.started) && next < m.waypoints().size() &&
          std::find(owned.begin(), owned.end(), item.lane) != owned.end()) {
        return item.lane;
      }
    }
    return -1;
  }

  // Whether an end of the lane was skipped (a closed area, a building): it was flown past, not along.
  bool blocked(std::size_t i, const PlanItem& item) const {
    const Mission& m = agents[i]->mission();
    return item.blocked || m.skipped(item.exit_index) || (!item.started && m.skipped(item.exit_index - 1));
  }

  // The order agent i should fly its lanes in: the auction's path, with a lane already in
  // progress first (turning around mid-lane would waste it).
  std::vector<int> desiredOrder(std::size_t i) const {
    std::vector<int> order = cbba[i].path();
    const int current = laneInProgress(i);
    const auto it = std::find(order.begin(), order.end(), current);
    if (it != order.end()) std::rotate(order.begin(), it, it + 1);
    return order;
  }

  // Give agent i waypoints for its bundle, keeping a lane already in progress at the front.
  void replan(std::size_t i) {
    Mission& m = agents[i]->mission();
    const std::size_t next = m.nextWaypoint();
    std::vector<Vec3> wps;
    std::vector<char> transit;
    std::vector<PlanItem> items;
    Vec2 at = position(i);
    const int kept = laneInProgress(i);
    if (kept >= 0) {
      wps.push_back(m.waypoints()[next]);
      transit.push_back(0);
      const bool skipped = std::any_of(plan[i].begin(), plan[i].end(), [&](const PlanItem& item) { return item.lane == kept && blocked(i, item); });
      items.push_back({kept, 0, true, skipped});
      at = wps.back().head<2>();
    }
    const double z = -agents[i]->scenario().altitude;  // its own survey band
    for (const int lane : cbba[i].path()) {
      if (lane == kept) continue;
      const Lane& l = lanes[static_cast<std::size_t>(lane)];
      const auto [in, exit] = entryExit(l, at);
      wps.emplace_back(in.x(), in.y(), z);
      transit.push_back(1);
      wps.emplace_back(exit.x(), exit.y(), z);
      transit.push_back(0);
      items.push_back({lane, wps.size() - 1, false});
      at = exit;
    }
    m.setWaypoints(std::move(wps), std::move(transit));
    plan[i] = std::move(items);
    waiting[i] = 0;
    assignments.push_back({agents[i]->time(), {static_cast<int>(i), cbba[i].path()}});
  }

  std::vector<int> planLanes(std::size_t i) const {
    std::vector<int> out;
    for (const PlanItem& item : plan[i]) out.push_back(item.lane);
    return out;
  }

  // Position beacons for collision avoidance: estimates, over the same lossy radio. Each
  // vehicle keeps the last beacon it heard from every neighbour and dead-reckons it forward,
  // so one lost beacon does not make a neighbour vanish; a beacon older than kBeaconExpiry does.
  void beacons() {
    // Who sends a beacon this time. On a limited budget beacons slow to 2 Hz, so relays get a
    // share too, and one message is always kept back for the next claims.
    std::vector<char> on_air(un, 0);
    for (std::size_t j = 0; j < un; ++j) {
      const bool due = s.comm_bandwidth <= 0.0 || t >= beacon_due[j];
      on_air[j] = s.collision_avoidance && airborne(j) && due && spend(j, 1.0);  // alerts alone send nothing
      if (on_air[j]) beacon_due[j] = t + kBudgetBeaconPeriod - 1e-9;
    }
    const double expiry = kBeaconExpiry + (1.0 + kLatencyJitter) * s.comm_latency;
    for (std::size_t i = 0; i < un; ++i) {
      if (!running(i)) continue;
      std::vector<Neighbour> known;
      known.reserve(un + aircraftCount());
      for (std::size_t j = 0; j < un; ++j) {
        if (j == i) continue;
        auto& [heard_at, beacon] = last_beacon[i * un + j];
        const bool received = on_air[j] && hears(i, j, beacon_rng);
        if (received) {
          const NavFilter& f = agents[j]->navigation();
          const Mission& m = agents[j]->mission();
          // A hover leg ends in a stop at its target (a pad, say); a wing leg turns onto the next.
          const double stops_in = m.wingMode() || inFormation() ? std::numeric_limits<double>::infinity()
                                               : (m.guidance().target.head<2>() - f.state().p.head<2>()).norm() /
                                                     std::max(f.state().v.head<2>().norm(), 0.5);
          Vec3 v = f.state().v;
          if (s.avoid_predict) {  // the beacon says where it is heading: its speed, turned toward its guidance target
            const Vec2 to = m.guidance().target.head<2>() - f.state().p.head<2>();
            if (to.norm() > 1.0) v.head<2>() = v.head<2>().norm() * to.normalized();
          }
          const Neighbour nb{f.state().p, v, Mission::horizontalSigma(f.cov().block<3, 3>(0, 0)), m.givesWay(), stops_in};
          if (s.comm_latency > 0.0) {
            send({t + delay(), i, true, j, t, nb, {}});
          } else {
            heard_at = t;
            beacon = nb;
          }
        }
        // A beacon is dead-reckoned from when it was sent, not when it arrived.
        if (!airborne(j) || heard_at < 0.0 || t - heard_at > expiry) continue;
        Neighbour nb = beacon;
        const double moved = std::min(t - heard_at, nb.stops_in);
        nb.p += nb.v * moved;
        nb.stops_in -= moved;
        // An old beacon is an uncertain one: the neighbour may have turned since it was sent.
        nb.sigma = std::hypot(nb.sigma, kDeadReckonGrowth * std::max(0.0, t - heard_at - kBeaconPeriod));
        known.push_back(nb);
      }
      for (std::size_t a = 0; a < aircraftCount(); ++a) {
        if (seeIntruder(i, a)) known.push_back(intruderNeighbour(i, a));
      }
      if (!s.daa_alerts.empty()) alert(i);
      agents[i]->setNeighbours(std::move(known));
    }
  }

  // The non-cooperative intruder: where it truly is, and whether it is flying yet.
  bool intruderFlying() const { return s.intruder.size() == 6 && t >= s.intruder[5]; }
  Vec3 intruderVelocity() const { return Vec3(s.intruder[3], s.intruder[4], 0.0); }
  Vec3 intruderTruth() const {
    return Vec3(s.intruder[0], s.intruder[1], -s.intruder[2]) + intruderVelocity() * (t - s.intruder[5]);
  }
  // The air picture: aircraft 0 is the intruder (the scenario's, or a DIS federate's), then every
  // aircraft platform. All are non-cooperative: no beacon, and they never give way.
  std::size_t aircraftCount() const { return 1 + aircraft.size(); }
  bool aircraftFlying(std::size_t a) const { return a > 0 || intruderFlying(); }
  Vec3 aircraftTruth(std::size_t a) const { return a == 0 ? intruderTruth() : platforms[aircraft[a - 1]].p; }
  std::string aircraftName(std::size_t a) const {  // numbered as kestrel_dis marks it
    return a == 0 ? "intruder" : platforms[aircraft[a - 1]].kind + std::to_string(aircraft[a - 1] + 1);
  }
  Vec3 aircraftVelocity(std::size_t a) const { return a == 0 ? intruderVelocity() : platforms[aircraft[a - 1]].v; }

  // Drone i's sensor measures aircraft a's position relative to itself; placed through its own
  // navigation estimate, that updates its track of it. True while the track is fresh.
  bool seeIntruder(std::size_t i, std::size_t a) {
    IntruderTrack& it = intruder_tracks[i][a];
    const Vec3 rel = aircraftFlying(a) ? Vec3(aircraftTruth(a) - agents[i]->truth().p) : Vec3::Constant(1e9);
    Vec3 z;
    Mat2 R = Mat2::Identity() * sq(kIntruderSigma);
    double z_var = 0.0;
    bool seen = false;
    if (s.daa_sensor == "radar") {
      const auto hit = airborne(i) && aircraftFlying(a) ? radarLook(daaRadar(s), rel, yawOf(agents[i]->truth().q.toRotationMatrix()), intruder_rng) : std::nullopt;
      if (hit) {
        z = agents[i]->navigation().state().p + hit->rel;
        R = hit->cov.topLeftCorner<2, 2>();
        z_var = hit->cov(2, 2);
        seen = true;
      }
    } else if (airborne(i) && rel.norm() <= kIntruderRange) {
      z = agents[i]->navigation().state().p + rel + intruder_rng.normal3(kIntruderSigma);
      seen = true;
    }
    if (seen) {
      if (t - it.seen > kBeaconExpiry) {  // a new track: velocity unknown
        it.track = TargetTrack{};
        it.track.x << z.x(), z.y(), 0.0, 0.0;
        it.track.P.diagonal() << 0.0, 0.0, sq(50.0), sq(50.0);
        it.track.P.topLeftCorner<2, 2>() = R;
        it.track.t = t;
        it.imm.start(z.head<2>(), R, t);
        it.z = z.z();
        it.z_var = z_var;
        std::string detail = "non-cooperative aircraft " + std::to_string(std::lround(rel.norm())) + " m away";
        if (a > 0) detail += " (" + aircraftName(a) + ")";
        events.push_back({t, static_cast<int>(i), "intruder_tracked", detail});
      } else {
        if (s.air_tracker == "imm") {
          it.imm.predictTo(t);
          it.imm.update(z.head<2>(), R);
          it.track.x = it.imm.state().head<4>(), it.track.P = it.imm.covariance().topLeftCorner<4, 4>(), it.track.t = t;
        } else {
          it.track.predictTo(t, kIntruderAccel);
          it.track.update(z.head<2>(), R);
        }
        if (s.daa_sensor == "radar") {  // weigh each look by its own altitude error, which grows with range
          it.z_var += t - it.seen;      // 1 m^2/s: it may drift in altitude
          const double gain = it.z_var / (it.z_var + z_var);
          it.z += gain * (z.z() - it.z);
          it.z_var *= 1.0 - gain;
        } else {
          it.z += 0.2 * (z.z() - it.z);  // shortcut: assumes it flies level; track climb rate too if intruders change altitude
        }
      }
      it.seen = t;
    }
    return t - it.seen <= kBeaconExpiry;
  }

  Neighbour intruderNeighbour(std::size_t i, std::size_t a) {
    TargetTrack tr = intruder_tracks[i][a].track;
    double turn = 0.0;
    if (s.air_tracker == "imm") {
      ImmTrack imm = intruder_tracks[i][a].imm;
      imm.predictTo(t);
      tr.x = imm.state().head<4>(), tr.P = imm.covariance().topLeftCorner<4, 4>();
      if (imm.turning() > kTurning) turn = imm.turnRate();
    } else {
      tr.predictTo(t, kIntruderAccel);
    }
    // It never gives way: the drone takes all of the avoiding, keeping well clear if asked to.
    Neighbour nb{Vec3(tr.x(0), tr.x(1), intruder_tracks[i][a].z), Vec3(tr.x(2), tr.x(3), 0.0), std::sqrt(0.5 * tr.positionCov().trace()), false};
    nb.turn = turn;
    if (!s.well_clear.empty()) {
      const WellClear wc = wellClear(s);
      nb.radius = wc.horizontal;
      nb.height = wc.vertical;
      nb.lookahead = wc.lookahead;
    }
    return nb;
  }

  // Drone i's alert level against each aircraft it tracks, from its own estimate and track; an
  // event when the highest of them changes.
  void alert(std::size_t i) {
    const Vec3 p = agents[i]->navigation().state().p, v = agents[i]->navigation().state().v;
    std::vector<Traffic> seen;
    int top = kNoAlert;
    std::string about;
    for (std::size_t a = 0; a < aircraftCount(); ++a) {
      Encounter& e = encounters[i][a];
      int level = kNoAlert;
      double lost_in = std::numeric_limits<double>::infinity();
      const IntruderTrack& it = intruder_tracks[i][a];
      const bool sure = std::sqrt(0.5 * it.track.P.bottomRightCorner<2, 2>().trace()) < kAlertSpeedSigma;
      if (airborne(i) && t - it.seen <= kBeaconExpiry && sure) {
        const Neighbour nb = intruderNeighbour(i, a);
        seen.push_back({nb.p - p, nb.v});
        level = alertLevel(nb.p - p, nb.v - v, s.daa_alerts);
        if (level > kNoAlert) {
          const WellClear& wc = s.daa_alerts[static_cast<std::size_t>(level - 1)];
          lost_in = std::max(0.0, timesInside(nb.p - p, nb.v - v, wc.horizontal, wc.vertical, wc.tau).first);
        }
      }
      if (level >= e.level || t - e.called >= kAlertHold) e.called = t;
      else level = e.level;
      for (int l = 0; l < level; ++l) {
        if (e.raised[static_cast<std::size_t>(l)] < 0.0) e.raised[static_cast<std::size_t>(l)] = t;
      }
      e.level = level;
      if (level <= top) continue;
      top = level;
      about = aircraftName(a) + (std::isfinite(lost_in) ? ": well clear lost in " + std::to_string(std::lround(lost_in)) + " s" : "");
    }
    if (top == alert_level[i]) return;
    alert_level[i] = top;
    constexpr std::array<const char*, 4> kKinds{"alert_clear", "alert_preventive", "alert_corrective", "alert_warning"};
    events.push_back({t, static_cast<int>(i), kKinds[static_cast<std::size_t>(top)], top > kNoAlert ? about + guidance(i, p, v, seen) : ""});
  }

  // The guidance bands in words: what drone i may fly to keep well clear, or to regain it.
  std::string guidance(std::size_t i, const Vec3& p, const Vec3& v, const std::vector<Traffic>& seen) const {
    Vec3 moving = v;
    if (v.head<2>().norm() < 1.0) {  // hovering: where it could set off to
      const double yaw = yawOf(agents[i]->navigation().state().q.toRotationMatrix());
      moving.head<2>() = speed[i] * Vec2(std::cos(yaw), std::sin(yaw));
    }
    const AvoidParams limits;
    const double sink = std::min(limits.max_climb, std::max(0.0, -p.z()) / s.daa_alerts[kCorrective - 1].lookahead);  // not into the ground meanwhile
    std::string keep, regain;
    const auto say = [&](const char* name, const char* unit, Control control, double lo, double hi, double scale, int digits) {
      std::vector<Band> fly;  // a value that only raises a preventive alert keeps well clear too
      for (const Band& b : guidanceBands(control, lo, hi, control == Control::Climb ? v : moving, seen, s.daa_alerts)) {
        if (b.level >= kCorrective) continue;
        if (!fly.empty() && fly.back().hi == b.lo) fly.back().hi = b.hi;
        else fly.push_back(b);
      }
      std::ostringstream out;
      for (const Band& b : fly) {
        out << (&b == &fly.front() ? name : " or ") << std::fixed << std::setprecision(digits) << b.lo * scale << " to " << b.hi * scale;
      }
      if (!fly.empty()) (fly.front().level == kRecovery ? regain : keep) += out.str() + unit;
    };
    say("; heading ", " deg", Control::Heading, 0.0, 2.0 * kPi, 180.0 / kPi, 0);
    if (!agents[i]->mission().wingMode()) say("; speed ", " m/s", Control::Speed, 0.0, std::max(limits.max_speed, 1.2 * speed[i]), 1.0, 1);
    say("; climb ", " m/s", Control::Climb, -sink, limits.max_climb, 1.0, 1);
    return !keep.empty() ? ". To keep well clear" + keep : !regain.empty() ? ". To regain it" + regain : "";
  }

  // How the encounter between drone i and aircraft a truly went, for the scores.
  void follow(std::size_t i, std::size_t a) {
    Encounter& e = encounters[i][a];
    const Vec3 d = aircraftTruth(a) - agents[i]->truth().p, w = aircraftVelocity(a) - agents[i]->truth().v;
    bool lost = false;
    for (std::size_t l = 0; l < e.lost.size(); ++l) {
      const bool now = losesWellClear(d, w, s.daa_alerts[l]);
      e.lost[l] |= now;
      lost |= now;
    }
    if (d.norm() < e.range) {
      e.range = d.norm();
      e.t = t;
      for (std::size_t l = 0; l < e.lead.size(); ++l) e.lead[l] = e.raised[l] < 0.0 ? 0.0 : t - e.raised[l];
    } else if (e.level == kNoAlert && !lost && d.dot(w) > 0.0) {  // over once they draw apart, well clear and with no alert left
      if (e.scored()) met.push_back(score(i, a));
      e = Encounter{};
    }
  }

  SwarmResult::Encounter score(std::size_t i, std::size_t a) const {
    const Encounter& e = encounters[i][a];
    SwarmResult::Encounter out{static_cast<int>(i), aircraftName(a), e.t, e.range, {}};
    for (std::size_t l = 0; l < e.lead.size(); ++l) {
      if (e.lead[l] > 0.0 || e.lost[l]) out.lead[l] = e.lead[l];
    }
    return out;
  }

  // Radio: a message waiting to arrive, the vehicles' send budgets, and claim relaying.
  struct Packet {
    double deliver_at = 0.0;
    std::size_t to = 0;
    bool beacon = false;  // else CBBA claims
    std::size_t from = 0;  // beacon sender
    double sent_at = 0.0;
    Neighbour nb;
    CbbaAgent::Message msg;
  };

  double delay() { return s.comm_latency * (1.0 + kLatencyJitter * (2.0 * lag_rng.uniform() - 1.0)); }
  void send(Packet p) { in_flight.push_back(std::move(p)); }

  // A second's worth, and at least the two a beacon needs to leave one for the next claims.
  double mostTokens() const { return std::max(2.0, s.comm_bandwidth); }
  // s of silence before an agent is presumed lost: what it says may still be on its way.
  double lostAfter() const { return kLostAfter + (1.0 + kLatencyJitter) * s.comm_latency; }

  // Spends one message from vehicle i's budget, keeping `reserve` messages back for traffic of
  // higher priority. With no bandwidth limit every message goes.
  bool spend(std::size_t i, double reserve) {
    if (s.comm_bandwidth <= 0.0) return true;
    if (tokens[i] < 1.0 + reserve) {
      ++shed[i];
      return false;
    }
    tokens[i] -= 1.0;
    ++sent[i];
    return true;
  }

  void deliverClaims(std::size_t j, const CbbaAgent::Message& msg) {
    const auto origin = static_cast<std::size_t>(msg.from);
    double& h = heard[j * un + origin];
    if (msg.stamp >= h) {
      h = msg.stamp;
      forgotten[j * un + origin] = 0;
    }
    if (cbba[j].receive(msg)) events.push_back({t, static_cast<int>(j), "lane_lost", "outbid by agent " + std::to_string(msg.from)});
    CbbaAgent::Message& kept = relay_store[j][origin];
    if (s.comm_relay && (kept.from < 0 || msg.stamp > kept.stamp)) kept = msg;
  }

  // Vehicle i transmits claims (its own or relayed); everyone in range who hears them gets them.
  void broadcastClaims(std::size_t i, const CbbaAgent::Message& msg) {
    for (std::size_t j = 0; j < un; ++j) {
      if (j == i || !running(j) || static_cast<int>(j) == msg.from) continue;
      if (!hears(j, i, radio)) continue;
      if (s.comm_latency > 0.0) {
        send({t + delay(), j, false, i, t, {}, msg});
      } else {
        deliverClaims(j, msg);
      }
    }
  }

  void deliver() {
    std::size_t kept = 0;
    for (std::size_t q = 0; q < in_flight.size(); ++q) {
      Packet& p = in_flight[q];
      if (p.deliver_at > t) {
        if (kept != q) in_flight[kept] = std::move(p);  // never onto itself: a self-moved vector may empty
        ++kept;
        continue;
      }
      if (!running(p.to)) continue;
      if (p.beacon) {
        auto& [heard_at, beacon] = last_beacon[p.to * un + p.from];
        if (p.sent_at > heard_at) {
          heard_at = p.sent_at;
          beacon = p.nb;
        }
      } else {
        deliverClaims(p.to, p.msg);
      }
    }
    in_flight.resize(kept);
  }

  // Cooperative localization: a vehicle without a GPS fix ranges to neighbours that have one,
  // and are at least twice as certain. Information flows only from GPS-aided estimates to
  // denied ones, so it never loops back (A helps B, then B "helps" A with A's own information),
  // which is what makes naive cooperative filters overconfident. The anchor's own uncertainty
  // is folded into the range noise, and repeated ranges to one anchor are fused by covariance
  // intersection (intersectedRangeSigma), so its error is not counted once per second.
  void cooperate() {
    for (std::size_t i = 0; i < un; ++i) {
      if (!airborne(i) || agents[i]->status().gps_used) continue;
      for (std::size_t j = 0; j < un; ++j) {
        if (j == i || !airborne(j) || !agents[j]->status().gps_used) continue;
        const double d = (agents[i]->truth().p - agents[j]->truth().p).norm();
        if (d > s.coop_range || radioJammed(i) || radioJammed(j) || coop_rng.uniform() < s.comm_drop || !terrainClear(i, j)) continue;
        const NavFilter& fi = agents[i]->navigation();
        const NavFilter& fj = agents[j]->navigation();
        if (fj.cov().topLeftCorner<2, 2>().trace() >= 0.5 * fi.cov().topLeftCorner<2, 2>().trace()) continue;
        const double range = d + coop_rng.normal(s.coop_sigma);
        const Mat3 anchor_cov = fj.cov().block<3, 3>(0, 0);
        const double sigma = intersectedRangeSigma(fi.state().p, fi.cov().block<3, 3>(0, 0), fj.state().p, anchor_cov, s.coop_sigma);
        if (sigma > 0.0 && agents[i]->fuseRange(fj.state().p, anchor_cov, range, sigma)) ++fusions[i];
      }
    }
  }

  bool surveyDone() const { return std::all_of(done_by.begin(), done_by.end(), [](int by) { return by >= 0; }); }

  // A drone that has come home for want of charge gets a fresh pack and flies on, as long as there are lanes left.
  // It takes off as a new flight, with new sensor biases, from its own pad, and hears from the others what is left.
  // True while it is at that.
  // shortcut: whoever changes the pack knows whether the survey is done (it is told by the simulator, not by radio); send it over the link if ground crews get their own picture.
  bool changePack(std::size_t i) {
    if (!alive[i] || recalled[i] || !agents[i]->done() || surveyDone()) return false;
    if (!std::isfinite(swap_done[i])) {
      if (agents[i]->mission().outcome() != "rth:battery_low") return false;
      swap_done[i] = t + s.battery_swap;
      events.push_back({t, static_cast<int>(i), "battery_swap", "a fresh pack in " + std::to_string(std::lround(s.battery_swap)) + " s"});
    }
    if (t < swap_done[i]) return true;
    swap_done[i] = std::numeric_limits<double>::infinity();
    Scenario si = agentScenario(s, static_cast<int>(i));
    si.battery_start = 100.0;
    ++sorties[i];
    agents[i] = std::make_unique<AgentSim>(si, seed * 1000 + i + 1000003ULL * static_cast<std::uint64_t>(sorties[i] - 1), nullptr, nullptr, seed * 1000);
    agents[i]->launchAt(t);
    cbba[i].releaseAll();
    plan[i].clear();
    waiting[i] = 0;
    events.push_back({t, static_cast<int>(i), "relaunch", "sortie " + std::to_string(sorties[i])});
    return true;
  }

  // Landed after finishing: silent, but not lost.
  bool landedDone(std::size_t i) const { return agents[i]->done() && alive[i] && agents[i]->mission().outcome() == "completed"; }

  // The waypoints drone i has left to fly (what it broadcasts as its route).
  std::vector<Vec2> route(std::size_t i) const {
    const Mission& m = agents[i]->mission();
    std::vector<Vec2> out;
    for (std::size_t w = m.nextWaypoint(); w < m.waypoints().size(); ++w) out.emplace_back(m.waypoints()[w].head<2>());
    return out;
  }

  // Where r expects teammate j to be at time `when`: from j's last beacon, along the route j last
  // broadcast, at the speed it flies its lanes; at the end of its route it holds. Itself: along
  // its own route.
  Vec2 expected(std::size_t r, std::size_t j, double when) const {
    const auto& [at, nb] = last_beacon[r * un + j];
    const std::vector<Vec2> own = j == r ? route(r) : std::vector<Vec2>{};
    const std::vector<Vec2>& ahead = j == r ? own : relay_store[r][j].route;
    Vec2 p = j == r ? position(r) : Vec2(nb.p.head<2>());
    const Vec2 v = j == r ? Vec2(agents[r]->navigation().state().v.head<2>()) : Vec2(nb.v.head<2>());
    double left = std::max(0.0, when - (j == r ? t : at)) * speed[j];
    std::size_t w = 0;
    // The route was sent before the beacon: skip waypoints already behind the drone.
    while (w + 1 < ahead.size() && v.norm() > 1.0 && (ahead[w] - p).dot(v) < 0.0) ++w;
    for (; w < ahead.size(); ++w) {
      const double d = (ahead[w] - p).norm();
      if (d >= left) return p + (ahead[w] - p) * (left / std::max(d, 1e-9));
      left -= d;
      p = ahead[w];
    }
    return p;
  }

  // When r expects the radio link between i and the rest to break, within kPlanAhead: the
  // first time i is predicted beyond kSplitShare * comm_range of every teammate r hears, and
  // of r too on its own route. Once r holds for i, the question is whether i would be beyond
  // kRelayRelease * comm_range without it (a band between the two, so it does not flicker).
  // `hold` is then where r should be, on the line from the nearest of the others toward i:
  // midway, or if they will be too far apart for that, as far out as that teammate stays well
  // in range. Infinite if the link holds.
  double splitTime(std::size_t r, std::size_t i, Vec2& hold) const {
    const bool with_self = relay_for[r] != static_cast<int>(i);
    const int checks = static_cast<int>(kPlanAhead / kPlanStep + 1e-9);
    for (int step = 0; step <= checks; ++step) {
      const double when = t + step * kPlanStep;
      const Vec2 far = expected(r, i, when);
      double gap = std::numeric_limits<double>::infinity();
      Vec2 near = far;
      for (std::size_t j = 0; j < un; ++j) {
        if (j == r || j == i || last_beacon[r * un + j].first < 0.0 || t - heard[r * un + j] > lostAfter()) continue;
        const Vec2 q = expected(r, j, when);
        if ((q - far).norm() < gap) {
          gap = (q - far).norm();
          near = q;
        }
      }
      if (!std::isfinite(gap)) return gap;
      const double reach = with_self ? std::min(gap, (expected(r, r, when) - far).norm()) : gap;
      if (reach > (with_self ? kSplitShare : kRelayRelease) * s.comm_range) {
        hold = near + (far - near) * std::min(0.5, kRelayRelease * s.comm_range / gap);
        return when;
      }
    }
    return std::numeric_limits<double>::infinity();
  }

  // Relay repositioning (relay_hold). Each drone decides from what it has heard itself. Where
  // r should hold to relay for drone i: where the link between i and the rest is predicted to
  // break (splitTime), or, if i has fallen silent without a predicted split, between i's
  // expected position and the nearest teammate. False once the relay is not needed:
  // everything is done, i has been silent too long, or i is expected to stay within reach.
  bool relayPoint(std::size_t r, std::size_t i, Vec2& hold) const {
    const double seen = last_beacon[r * un + i].first;
    if (seen < 0.0 || landedDone(i) || cbba[r].allDone() || t - heard[r * un + i] >= kRelayGiveUp) return false;
    // In place, and nothing heard from i for lostAfter() since: i is gone, not just out of range.
    const bool in_place = relay_for[r] == static_cast<int>(i) && relay_arrived[r] >= 0.0;
    if (in_place && t - std::max(seen, relay_arrived[r]) > lostAfter()) return false;
    if (std::isfinite(splitTime(r, i, hold))) return true;
    if (t - seen <= kRelayAfter) return false;
    // Silent, though its route keeps it in reach: hold at its expected position, or as far toward it as the nearest teammate allows.
    const Vec2 far = expected(r, i, t);
    double gap = std::numeric_limits<double>::infinity();
    for (std::size_t j = 0; j < un; ++j) {
      if (j == r || j == i || last_beacon[r * un + j].first < 0.0 || t - heard[r * un + j] > lostAfter()) continue;
      const Vec2 near = expected(r, j, t);
      if ((near - far).norm() >= gap) continue;
      gap = (near - far).norm();
      hold = near + (far - near) * std::min(1.0, kRelayRelease * s.comm_range / std::max(gap, 1.0));
    }
    return std::isfinite(gap);
  }

  // A teammate holds as a relay for r: r is an end of a link being bridged, not a bridge.
  bool relayedFor(std::size_t r) const {
    for (std::size_t j = 0; j < un; ++j) {
      const CbbaAgent::Message& m = relay_store[r][j];
      if (j != r && m.from >= 0 && t - m.stamp <= lostAfter() && m.relaying == static_cast<int>(r)) return true;
    }
    return false;
  }

  // A teammate r has heard from in the last lostAfter() says it holds as a relay for i, or that
  // it gave i up with a beacon at least as new as r's last one: going too would learn nothing.
  bool announced(std::size_t r, std::size_t i, double seen) const {
    for (std::size_t j = 0; j < un; ++j) {
      const CbbaAgent::Message& m = relay_store[r][j];
      if (j == r || m.from < 0 || t - m.stamp > lostAfter()) continue;
      if (m.relaying == static_cast<int>(i) || (m.relay_ended == static_cast<int>(i) && seen <= m.ended_seen)) return true;
    }
    return false;
  }

  // The teammate r should relay for, if r is the one to go: one whose link to the rest is
  // predicted to break by the time r could get into place, or that has
  // fallen silent. Of the multirotors r still hears (itself included), the one nearest the hold
  // point goes. It finishes a lane in progress first; its other lanes stay in the auction, and
  // a teammate that can now fly them sooner outbids it.
  int relayTarget(std::size_t r) const {
    // shortcut: only multirotors relay, since a wing cannot hover; give wings a loiter orbit if a wing-only fleet needs relays.
    if (!multirotor[r] || laneInProgress(r) >= 0) return -1;
    for (std::size_t i = 0; i < un; ++i) {
      Vec2 hold;
      // Nothing heard since its last relay for i stood down: going back would learn nothing new.
      // A drone holding as a relay is where it means to be: it is not one to relay for.
      const double seen = last_beacon[r * un + i].first;
      const CbbaAgent::Message& said = relay_store[r][i];
      if (i == r || seen <= relay_ended[r * un + i] || announced(r, i, seen) || (said.relaying >= 0 && t - said.stamp <= lostAfter()) ||
          relayedFor(r) || !relayPoint(r, i, hold)) {
        continue;
      }
      // Silent on claims and beacons both: out of range, not one unlucky run of lost messages.
      const bool silent = t - heard[r * un + i] > kRelayAfter && t - seen > kRelayAfter;
      // Planned: set out once it would reach the hold point only just before the link breaks.
      if (!silent && splitTime(r, i, hold) - t > (hold - position(r)).norm() / speed[r] + kPlanMargin) continue;
      const auto mine = std::make_pair((position(r) - hold).norm(), r);
      bool nearest = true;
      for (std::size_t j = 0; j < un && nearest; ++j) {
        const auto& [at, nb] = last_beacon[r * un + j];
        if (j == r || j == i || !multirotor[j] || relay_store[r][j].returning || at < 0.0 || t - heard[r * un + j] > lostAfter()) continue;
        nearest = mine < std::make_pair((nb.p.head<2>() - hold).norm(), j);
      }
      if (nearest) return static_cast<int>(i);
    }
    return -1;
  }

  // Send relays out, move their hold points as beacons come in, and send them back to their lanes when done.
  void placeRelays() {
    for (std::size_t r = 0; r < un; ++r) {
      if (!airborne(r)) continue;
      const int was = relay_for[r];
      const bool returning = agents[r]->mission().returning();
      int target = returning ? -1 : was;
      Vec2 hold;
      if (!returning && (target < 0 || !relayPoint(r, static_cast<std::size_t>(target), hold))) {
        target = relayTarget(r);
        if (target >= 0) relayPoint(r, static_cast<std::size_t>(target), hold);
      }
      relay_for[r] = target;
      if (was >= 0 && target != was) {
        events.push_back({t, static_cast<int>(r), "relay_end", "agent " + std::to_string(was)});
        relay_ended[r * un + static_cast<std::size_t>(was)] = last_beacon[r * un + static_cast<std::size_t>(was)].first;
        last_ended[r] = was;
        replan(r);
      }
      if (target < 0) continue;
      if (target != was) {
        events.push_back({t, static_cast<int>(r), "relay", "holding between agent " + std::to_string(target) + " and the rest"});
        plan[r].clear();  // no lane is being flown while it holds
        cbba[r].releaseAll();  // nor bid for: a teammate free to fly them takes them
        relay_arrived[r] = -1.0;
      }
      if (relay_arrived[r] < 0.0 && (position(r) - hold).norm() < kRelayArrive) relay_arrived[r] = t;
      agents[r]->mission().setWaypoints({Vec3(hold.x(), hold.y(), -agents[r]->scenario().altitude)}, {1});
    }
  }

  bool step() {
    if (finished) return false;
    if (k > steps) {
      finished = true;
      return false;
    }
    t = static_cast<double>(k) * dt;
    ++k;
    for (Platform& p : platforms) {
      if (p.leader < 0) p.step(dt, agents[0]->terrain());
      else p.follow(platforms[static_cast<std::size_t>(p.leader)], dt, agents[0]->terrain());  // its leader came earlier
    }
    if (!s.sam_radar.empty()) sweepRadars();
    engage();
    // A recall is a flight command, not a failure. Continue flying, reporting
    // and broadcasting released claims so peers can take the unfinished work.
    for (const auto& [id, at] : s.agent_returns) {
      const auto i = static_cast<std::size_t>(id);
      if (at > t || recalled[i] || !running(i)) continue;
      recalled[i] = 1;
      agents[i]->mission().commandReturn();
      cbba[i].releaseAll();
      plan[i].clear();
      events.push_back({t, id, "recall", "released unfinished lanes and requested return to base"});
    }
    bool any = false;
    std::vector<Vec3> others;  // whose wake may reach the drone
    for (std::size_t i = 0; i < un; ++i) {
      if (running(i) && t >= fail_at[i]) {
        alive[i] = 0;
        events.push_back({t, static_cast<int>(i), "agent_failed", "stops flying and broadcasting"});
      }
      // One missile per vehicle: launched when it first flies into an air defense, it hits even
      // if the vehicle leaves the circle or the instructor removes the site in the meantime.
      if (!std::isfinite(impact_at[i]) && airborne(i) && coveredByAny(agents[i]->truth().p.head<2>(), s.air_defenses, t)) {
        impact_at[i] = t + kMissileFlight;
        events.push_back({t, static_cast<int>(i), "missile_inbound", "air defense launch, impact in 6 s"});
      }
      if (alive[i] && t >= impact_at[i]) {
        // An air_defenses missile always hits, without a draw, so those scenarios replay as before.
        if (impact_pk[i] < 1.0 && pk_rng.uniform() >= impact_pk[i]) {
          impact_at[i] = std::numeric_limits<double>::infinity();
          impact_pk[i] = 1.0;
          events.push_back({t, static_cast<int>(i), "missile_missed", ""});
        } else {
          alive[i] = 0;
          shot_down[i] = 1;
          events.push_back({t, static_cast<int>(i), "shot_down", "hit by air defense"});
        }
      }
      if (s.rotor_wakes && running(i)) {
        others.clear();
        for (std::size_t j = 0; j < un; ++j) {
          if (j != i && airborne(j) && !agents[j]->mission().wingMode()) others.push_back(agents[j]->truth().p);
        }
        agents[i]->setRotorWakes(others);
      }
      if (running(i)) any = agents[i]->step() || any;
      if (s.battery_swap > 0.0) any = changePack(i) || any;
    }
    if (!any) {
      finished = true;
      return false;
    }
    if (s.comm_bandwidth > 0.0) {
      for (double& tk : tokens) tk = std::min(mostTokens(), tk + s.comm_bandwidth * dt);
    }
    deliver();
    if (!s.gps_jammers_known) shareJamming();
    std::vector<Vec3>& flying = others;  // done with for this step
    flying.clear();
    for (std::size_t i = 0; i < un; ++i) {
      if (airborne(i)) flying.push_back(agents[i]->truth().p);
    }
    double closest = std::numeric_limits<double>::infinity();  // squared
    for (std::size_t i = 0; i < flying.size(); ++i) {
      for (std::size_t j = i + 1; j < flying.size(); ++j) closest = std::min(closest, (flying[i] - flying[j]).squaredNorm());
    }
    min_separation = std::min(min_separation, std::sqrt(closest));
    for (std::size_t i = 0; i < un; ++i) {
      if (!running(i)) continue;
      max_error[i] = std::max(max_error[i], (agents[i]->truth().p - agents[i]->navigation().state().p).head<2>().norm());
      bool lost = false;  // out of well clear from any aircraft
      for (std::size_t a = 0; a < aircraftCount() && airborne(i); ++a) {
        if (!aircraftFlying(a)) continue;
        intruder_miss = std::min(intruder_miss, (agents[i]->truth().p - aircraftTruth(a)).norm());
        lost = lost || (!s.well_clear.empty() &&
                        losesWellClear(aircraftTruth(a) - agents[i]->truth().p, aircraftVelocity(a) - agents[i]->truth().v, wellClear(s)));
        if (!s.daa_alerts.empty()) follow(i, a);
      }
      if (alert_level[i] > kNoAlert) alert_time[static_cast<std::size_t>(alert_level[i] - 1)] += dt;
      if (!s.well_clear.empty()) {
        if (lost) well_clear_lost += dt;
        if (lost != (out_of_well_clear[i] != 0)) events.push_back({t, static_cast<int>(i), lost ? "well_clear_lost" : "well_clear_regained", ""});
        out_of_well_clear[i] = lost;
      }
    }

    if (tracking()) {
      if (traffic) traffic->step(dt);  // platforms moved at the top of the step
      if (t >= next_camera) {
        next_camera += kCameraPeriod;
        look();
      }
    }
    if (t >= next_track) {
      next_track += 1.0;
      const std::vector<Vec2> truth = vehiclePositions();
      for (std::size_t v = 0; v < target_tracks.size(); ++v) {
        TargetTrack tr = target_tracks[v];
        tr.predictTo(t, kTrackAccel);
        const Vec2& p = truth[v];
        target_log[v].push_back({t, p.x(), p.y(), tr.x(0), tr.x(1), std::sqrt(tr.positionCov().trace())});
      }
      for (std::size_t q = 0; q < platforms.size(); ++q) {
        platform_log[q].push_back({t, platforms[q].p.x(), platforms[q].p.y(), -platforms[q].p.z()});
        for (std::size_t i = 0; i < un; ++i) {
          EmitterTrack e = emitters[i][q];
          if (!e.heard() || !running(i)) continue;
          e.predictTo(t);
          emitter_log[i][q].push_back({t, e.position().x(), e.position().y(), e.sigma()});
        }
      }
      for (std::size_t i = 0; i < un; ++i) {
        if (!running(i)) continue;
        const NavFilter& f = agents[i]->navigation();
        tracks[i].push_back({t, agents[i]->truth().p.x(), agents[i]->truth().p.y(), f.state().p.x(), f.state().p.y(),
                             Mission::horizontalSigma(f.cov().block<3, 3>(0, 0))});
      }
    }
    if ((s.collision_avoidance || !s.daa_alerts.empty()) && t >= next_beacon) {  // alerts need the tracks even if nothing is avoided
      next_beacon += kBeaconPeriod;
      beacons();
    }
    if (inFormation() && t >= next_formation) {
      next_formation += kBeaconPeriod;
      holdFormation();
    }
    if (t < next_coordination) return true;
    next_coordination += kCoordinationPeriod;
    if (inFormation()) {
      measureFormation();
      if (s.coop_localization) cooperate();
      return true;
    }
    if (s.threats != "none") briefThreats();
    if (tracking()) {
      if (s.coop_localization) cooperate();
      taskTrackers();
      return true;
    }

    // Single-aircraft plug-ins own their mission. Auction waypoints would
    // replace their search pattern and report fictitious lane completion.
    if (!s.skill.empty()) return true;
    // Credit finished lanes.
    for (std::size_t i = 0; i < un; ++i) {
      if (!running(i)) continue;
      for (const PlanItem& item : plan[i]) {
        if (agents[i]->mission().nextWaypoint() > item.exit_index && !cbba[i].done(item.lane)) {
          const auto lane = static_cast<std::size_t>(item.lane);
          const bool missed = blocked(i, item);
          cbba[i].markDone(item.lane);  // a blocked one too: nobody could fly it
          if (!missed && done_by[lane] >= 0) {
            ++duplicates;
          } else if (!missed) {
            done_by[lane] = static_cast<int>(i);
            done_at[lane] = t;
          }
          events.push_back({t, static_cast<int>(i), missed ? "lane_blocked" : "lane_done", "lane " + std::to_string(item.lane)});
        }
      }
    }
    // Broadcast over the lossy, range-limited radio; a radio jammer silences anyone inside it.
    // Then, with relaying on, pass on the newest claims heard from each teammate, once each.
    for (std::size_t i = 0; i < un; ++i) {
      if (!running(i)) continue;
      CbbaAgent::Message msg = cbba[i].message();
      msg.stamp = t;
      msg.relaying = relay_for[i];
      msg.returning = agents[i]->mission().returning();
      if (s.relay_hold) msg.route = route(i);
      msg.relay_ended = last_ended[i];
      if (last_ended[i] >= 0) msg.ended_seen = relay_ended[i * un + static_cast<std::size_t>(last_ended[i])];
      if (spend(i, 0.0)) broadcastClaims(i, msg);
      if (!s.comm_relay) continue;
      // With a limit on messages, start from another teammate each second, or the last ones are never passed on.
      const std::size_t first = s.comm_bandwidth > 0.0 ? static_cast<std::size_t>(std::lround(t)) : 0;
      for (std::size_t k = 0; k < un; ++k) {
        const std::size_t origin = (first + k) % un;
        const CbbaAgent::Message& m = relay_store[i][origin];
        if (origin == i || m.from < 0 || m.stamp <= relayed[i][origin] || t - m.stamp > lostAfter()) continue;
        if (!spend(i, 1.0)) break;
        relayed[i][origin] = m.stamp;
        broadcastClaims(i, m);
      }
    }
    // Agents that have gone quiet are presumed lost; their unfinished lanes go back to auction.
    for (std::size_t j = 0; j < un; ++j) {
      if (!running(j)) continue;
      for (std::size_t i = 0; i < un; ++i) {
        if (i == j || forgotten[j * un + i] || t - heard[j * un + i] <= lostAfter()) continue;
        // Landed after finishing: not lost. Landed early (sent home, emergency): its lanes go back.
        if (landedDone(i)) continue;
        forgotten[j * un + i] = 1;
        cbba[j].forget(static_cast<int>(i));
        events.push_back({t, static_cast<int>(j), "agent_presumed_lost", "agent " + std::to_string(i) + " silent for " + std::to_string(std::lround(lostAfter())) + " s"});
      }
    }
    if (s.coop_localization) cooperate();
    if (s.relay_hold) placeRelays();
    // Re-plan, and send home anyone who knows every lane is done.
    for (std::size_t i = 0; i < un; ++i) {
      if (!running(i)) continue;
      const int current = laneInProgress(i);
      const Mission& m = agents[i]->mission();
      cbba[i].setInProgress(current, current >= 0 ? Vec2(m.waypoints()[m.nextWaypoint()].head<2>()) : Vec2::Zero());
      // A relay gives its lanes up while it holds (released when it set out) and bids again once it stands down.
      // One on its way home takes no more work, and what it has left goes back to auction.
      if (m.returning()) {
        cbba[i].releaseAll();
        plan[i].clear();
        continue;
      }
      if (relay_for[i] < 0) cbba[i].buildBundle(position(i), t);
      if (relay_for[i] < 0 && planLanes(i) != desiredOrder(i)) replan(i);
      // Hovering where its last lane ended, an idle drone would block the others' lanes and way home.
      // Where there are few of them, it waits there, ready.
      if (un > static_cast<std::size_t>(Scenario::kMaxWings) && relay_for[i] < 0 && cbba[i].path().empty() && airborne(i) && !waiting[i]) {
        agents[i]->mission().setWaypoints({Vec3(homes[i][0], homes[i][1], -agents[i]->scenario().altitude)}, {1});
        waiting[i] = 1;
      }
      if (cbba[i].allDone()) agents[i]->mission().closeSurvey();
    }
    return true;
  }

  Scenario s;
  std::uint64_t seed;
  std::vector<Lane> lanes;
  int n;
  std::size_t un;
  Rng radio, beacon_rng, coop_rng, lag_rng, intruder_rng, pk_rng, radar_rng, jam_rng;
  std::vector<Platform> platforms;  // the scenario's, moving
  std::vector<std::size_t> tracked, aircraft;  // indices into platforms: a track mission's vehicles, and the aircraft
  std::vector<std::vector<std::array<double, 4>>> platform_log;  // t, north, east, altitude
  struct Radar {
    double next = 0.0, cued_until = 0.0;  // s
    double power = 0.0;                   // log of how much further off its strength makes it seem
    std::vector<LookTrack> drones;
  };
  std::vector<Radar> radars;                         // [platform], used by red air defences under sam_radar
  std::vector<double> jammer_found;  // s, when each drone first knew where the jammer is (< 0: not yet)
  std::vector<std::vector<EmitterTrack>> emitters;  // [drone][platform]: each drone's own picture (threats = emitters)
  std::vector<std::vector<std::vector<std::array<double, 4>>>> emitter_log;  // [drone][platform]: t, north, east, sigma
  struct IntruderTrack {
    TargetTrack track;  // horizontal
    ImmTrack imm;       // the same with air_tracker = imm, which `track` then copies
    double z = 0.0;     // altitude (NED), smoothed
    double z_var = 0.0;  // its variance, m^2 (radar only)
    double seen = -1e9;
  };
  std::vector<std::vector<IntruderTrack>> intruder_tracks;  // [drone][aircraft]: each drone's own track of each aircraft
  double intruder_miss = std::numeric_limits<double>::infinity();  // m, closest any aircraft came to a drone
  double well_clear_lost = 0.0;          // s, summed over drones, inside any aircraft's well-clear volume (truth)
  std::vector<char> out_of_well_clear;   // per drone, right now
  // One drone and one aircraft under daa_alerts, until they draw apart.
  struct Encounter {
    int level = kNoAlert;
    double called = -1e9;                          // s, when the drone's track last called for that level or a higher one
    std::array<double, 3> raised{-1.0, -1.0, -1.0};  // s, when each level or a higher one was first raised; -1: not yet
    std::array<char, 3> lost{};                    // truly entered that level's volume
    double range = std::numeric_limits<double>::infinity(), t = 0.0;  // closest approach so far (truth)
    std::array<double, 3> lead{};                  // s from `raised` to it
    bool scored() const { return lead[0] > 0.0 || lost[0]; }
  };
  std::vector<std::vector<Encounter>> encounters;  // [drone][aircraft]
  std::vector<int> alert_level;                    // per drone: the highest over all aircraft
  std::array<double, 3> alert_time{};              // s at each level, summed over drones
  std::vector<SwarmResult::Encounter> met;         // encounters that are over
  long link_tries = 0, link_heard = 0;  // swarm messages tried and delivered under link_budget
  std::vector<Packet> in_flight;
  std::vector<double> tokens, beacon_due;
  std::vector<int> sent, shed;  // messages each vehicle sent, and dropped for lack of bandwidth
  std::vector<std::vector<CbbaAgent::Message>> relay_store;  // [receiver][origin]: newest claims heard
  std::vector<std::vector<double>> relayed;  // [relayer][origin]: stamp already passed on
  std::vector<DeepPtr<AgentSim>> agents;
  std::vector<std::array<double, 2>> homes;
  std::vector<CbbaAgent> cbba;
  std::vector<char> multirotor;  // can hover in place, so can hold as a relay
  std::vector<double> speed;     // m/s each drone flies its lanes at
  std::vector<FormationPilot> pilots;  // mission_type = formation
  struct FormationMail {
    double deliver_at;
    std::size_t to;
    FormationPilot::Message message;
  };
  std::vector<FormationMail> formation_mail;
  std::vector<int> formation_count;    // drones in the shape, as each last said
  std::vector<char> left_formation;
  std::size_t formed = 0;              // drones truly in it, and since when
  double formed_at = 0.0;
  double formation_sum = 0.0, formation_worst = 0.0;  // m^2 and m off its place, over all drones and seconds
  long formation_samples = 0;
  std::vector<char> waiting;     // sent to wait over its pad, with nothing to do
  std::vector<int> sorties;      // take-offs so far
  std::vector<double> swap_done;  // s, when the pack a drone came home for is changed; infinite: it is not at that
  std::vector<int> relay_for;    // the silent teammate each drone is holding as a relay for, or -1
  std::vector<double> relay_arrived;  // when that relay reached its hold point, or -1
  std::vector<double> relay_ended;    // [relay * n + silent]: newest beacon heard when it last stood down
  std::vector<int> last_ended;        // the teammate each drone last stood down from relaying for, or -1
  std::vector<double> fail_at;
  std::vector<double> impact_at;  // s, when an air-defense missile hits each vehicle
  std::vector<double> impact_pk;  // chance that missile downs it (1 for an air_defenses zone's)
  std::vector<char> shot_down;
  std::vector<char> alive;
  std::vector<double> heard;
  std::vector<char> forgotten;
  std::vector<std::vector<PlanItem>> plan;
  std::vector<char> recalled;
  std::vector<int> done_by;
  std::vector<double> done_at;
  int duplicates = 0;
  std::vector<SwarmEvent> events;
  std::vector<std::vector<std::array<double, 6>>> tracks;  // t, north, east, est north, est east, sigma
  std::vector<std::pair<double, std::pair<int, std::vector<int>>>> assignments;
  std::vector<int> fusions;
  std::vector<std::pair<double, Neighbour>> last_beacon;  // [receiver * n + sender]: (time heard, beacon)
  DeepPtr<GroundTraffic> traffic;
  std::vector<TargetTrack> target_tracks;
  RoadGrid roads;  // road_spacing: the map the tracker predicts along
  std::vector<DeepPtr<SarCamera>> cameras;
  std::vector<int> task;  // track each drone is tasked to, -1 for none
  double tracking_until = std::numeric_limits<double>::infinity();  // when the first tracker headed home
  std::vector<std::vector<std::array<double, 6>>> target_log;  // t, true n, e, estimated n, e, sigma
  std::vector<double> max_error;
  double min_separation = std::numeric_limits<double>::infinity();
  double dt = 0.005, t = 0.0, next_coordination = 0.0, next_track = 0.0, next_beacon = 0.0, next_camera = 0.0, next_formation = 0.0;
  long k = 0, steps = 0;
  bool finished = false;
};

SwarmWorld::SwarmWorld(const Scenario& scenario, std::uint64_t seed) : im_(std::make_unique<Impl>(scenario, seed)) {}
SwarmWorld::SwarmWorld(const SwarmWorld& other) : im_(std::make_unique<Impl>(*other.im_)) {}
SwarmWorld::~SwarmWorld() = default;
bool SwarmWorld::step() { return im_->step(); }
double SwarmWorld::time() const { return im_->t; }
double SwarmWorld::nextTime() const { return static_cast<double>(im_->k) * im_->dt; }
bool SwarmWorld::finished() const { return im_->finished; }
const Scenario& SwarmWorld::scenario() const { return im_->s; }
int SwarmWorld::agents() const { return im_->n; }
const AgentSim& SwarmWorld::agent(int i) const { return *im_->agents[static_cast<std::size_t>(i)]; }
bool SwarmWorld::alive(int i) const { return im_->alive[static_cast<std::size_t>(i)] != 0; }
bool SwarmWorld::shotDown(int i) const { return im_->shot_down[static_cast<std::size_t>(i)] != 0; }
const std::vector<Lane>& SwarmWorld::lanes() const { return im_->lanes; }
double SwarmWorld::surveyTime() const {
  const auto& times = im_->done_at;
  if (!im_->s.skill.empty() || times.empty()) return -1.0;
  const auto bounds = std::minmax_element(times.begin(), times.end());
  return *bounds.first < 0.0 ? -1.0 : *bounds.second;
}
int SwarmWorld::laneDoneBy(int lane) const { return im_->done_by[static_cast<std::size_t>(lane)]; }
const std::vector<SwarmEvent>& SwarmWorld::events() const { return im_->events; }
int SwarmWorld::rangeFusions(int i) const { return im_->fusions[static_cast<std::size_t>(i)]; }

std::vector<Vec2> SwarmWorld::vehicles() const { return im_->tracking() ? im_->vehiclePositions() : std::vector<Vec2>{}; }

const std::vector<Platform>& SwarmWorld::platforms() const { return im_->platforms; }

std::vector<SwarmWorld::TrackView> SwarmWorld::tracks() const {
  std::vector<TrackView> out;
  for (TargetTrack tr : im_->target_tracks) {
    tr.predictTo(im_->t, kTrackAccel);
    out.push_back({tr.x.head<2>(), tr.x.tail<2>(), tr.positionCov()});
  }
  return out;
}

int SwarmWorld::task(int i) const { return im_->task.empty() ? -1 : im_->task[static_cast<std::size_t>(i)]; }

int SwarmWorld::laneOwner(int lane) const {
  for (std::size_t i = 0; i < im_->un; ++i) {
    const auto& path = im_->cbba[i].path();
    if (im_->running(i) && std::find(path.begin(), path.end(), lane) != path.end()) return static_cast<int>(i);
  }
  return -1;
}

void SwarmWorld::update(const Scenario& scenario) {
  im_->s = scenario;
  im_->setFailures();
  for (std::size_t i = 0; i < im_->un; ++i) {
    im_->agents[i]->updateScenario(agentScenario(scenario, static_cast<int>(i)));
  }
}

void SwarmWorld::setIntruder(std::vector<double> intruder) { im_->s.intruder = std::move(intruder); }

void SwarmWorld::placeVehicles(const std::vector<Vec2>& positions) {
  for (std::size_t v = 0; v < positions.size() && v < im_->target_tracks.size(); ++v) {
    if (!positions[v].allFinite()) continue;
    if (im_->traffic) im_->traffic->place(v, positions[v]);
    else im_->platforms[im_->tracked[v]].p.head<2>() = positions[v];  // it drives on along its route from there
    TargetTrack& tr = im_->target_tracks[v];
    if (tr.last_seen < -1e8) tr.x.head<2>() = positions[v];
  }
}

SwarmResult SwarmWorld::result() const {
  SwarmResult result;
  if (!im_->s.gps_jammers_known && !im_->s.gps_jammers.empty()) {
    result.jammer_error = result.jammer_found = 0.0;
    for (std::size_t i = 0; i < im_->un; ++i) {
      const auto& found = im_->agents[i]->foundJammer();
      if (!found) {
        result.jammer_error.reset();
        result.jammer_found.reset();
        break;
      }
      double off = std::numeric_limits<double>::infinity();
      for (const Zone& z : im_->s.gps_jammers) off = std::min(off, static_cast<double>((z.center - found->at).norm()));
      result.jammer_error = std::max(*result.jammer_error, off);
      result.jammer_found = std::max(*result.jammer_found, im_->jammer_found[i]);
    }
  }
  result.lanes = static_cast<int>(im_->lanes.size());
  result.lanes_done = static_cast<int>(std::count_if(im_->done_by.begin(), im_->done_by.end(), [](int a) { return a >= 0; }));
  result.duplicate_lanes = im_->duplicates;
  result.end_time = im_->t;
  result.min_separation = std::isfinite(im_->min_separation) ? im_->min_separation : 0.0;
  if (std::isfinite(im_->intruder_miss)) {
    result.intruder_miss = im_->intruder_miss;
    if (!im_->s.well_clear.empty()) result.well_clear_lost = im_->well_clear_lost;
  }
  result.alert_time = im_->alert_time;
  result.encounters = im_->met;
  for (std::size_t i = 0; i < im_->un; ++i) {
    for (std::size_t a = 0; a < im_->aircraftCount(); ++a) {
      if (im_->encounters[i][a].scored()) result.encounters.push_back(im_->score(i, a));
    }
  }
  if (im_->formation_samples > 0) {
    result.formation_rms = std::sqrt(im_->formation_sum / static_cast<double>(im_->formation_samples));
    result.formation_worst = im_->formation_worst;
  }
  result.link_delivery = im_->link_tries > 0 ? static_cast<double>(im_->link_heard) / static_cast<double>(im_->link_tries) : 0.0;
  result.lane_done_by = im_->done_by;
  result.lane_done_at = im_->done_at;
  for (std::size_t i = 0; i < im_->un; ++i) {
    const RunResult r = im_->agents[i]->result();
    // Home for a pack, and by the time it was changed there was nothing left to fly.
    const bool swapped_out = im_->s.battery_swap > 0.0 && r.outcome == "rth:battery_low" && im_->surveyDone();
    SwarmResult::AgentRun run{!im_->alive[i] ? (im_->shot_down[i] ? "shot_down" : "failed") : swapped_out ? "completed" : r.outcome, std::nullopt, im_->max_error[i], im_->fusions[i]};
    if (!im_->alive[i] || r.outcome == "crashed") run.failed_at = r.end_time;
    result.agents.push_back(std::move(run));
  }
  for (const auto& [t, plan] : im_->assignments) result.assignments.push_back({t, plan.first, plan.second});
  result.target_log = im_->target_log;
  result.tracking_until = std::isfinite(im_->tracking_until) ? im_->tracking_until : im_->t;
  return result;
}

void SwarmWorld::writeJson(std::ostream& o) const {
  const Impl& w = *im_;
  const SwarmResult r0 = result();
  o << std::fixed << std::setprecision(2);
  o << "{\n  \"scenario\": " << jsonString(w.s.name) << ",\n  \"agents\": " << w.n << ",\n  \"end_time\": " << w.t
    << ",\n  \"comm_drop\": " << w.s.comm_drop << ",\n  \"min_separation\": " << r0.min_separation;
  if (!w.s.intruder.empty() || !w.aircraft.empty()) {
    o << ",\n  \"intruder_miss\": ";
    if (r0.intruder_miss) o << *r0.intruder_miss;
    else o << "null";
  }
  if (!w.s.well_clear.empty()) {
    o << ",\n  \"well_clear_lost\": ";
    if (r0.well_clear_lost) o << *r0.well_clear_lost;
    else o << "null";
  }
  if (!w.s.daa_alerts.empty()) {
    o << ",\n  \"alert_time\": [" << r0.alert_time[0] << ", " << r0.alert_time[1] << ", " << r0.alert_time[2] << "],\n  \"encounters\": [";
    for (std::size_t q = 0; q < r0.encounters.size(); ++q) {
      const SwarmResult::Encounter& e = r0.encounters[q];
      o << (q ? ",\n    " : "\n    ") << "{\"agent\": " << e.agent << ", \"aircraft\": " << jsonString(e.aircraft) << ", \"t\": " << e.t
        << ", \"range\": " << e.range << ", \"lead\": [";
      for (const std::optional<double>& lead : e.lead) {
        o << (&lead == &e.lead.front() ? "" : ", ");
        if (lead) o << *lead;
        else o << "null";
      }
      o << "]}";
    }
    o << "]";
  }
  if (r0.formation_rms && r0.formation_worst) {
    o << ",\n  \"formation_rms\": " << *r0.formation_rms << ",\n  \"formation_worst\": " << *r0.formation_worst;
  }
  if (w.s.link_budget) o << ",\n  \"comm_range\": " << w.s.comm_range << ",\n  \"link_delivery\": " << r0.link_delivery;
  o << ",\n  \"lanes\": [";
  for (std::size_t j = 0; j < w.lanes.size(); ++j) {
    o << (j ? ", " : "") << "[" << w.lanes[j].a.x() << ", " << w.lanes[j].a.y() << ", " << w.lanes[j].b.x() << ", " << w.lanes[j].b.y() << "]";
  }
  o << "],\n  \"lane_done_by\": [";
  for (std::size_t j = 0; j < w.lanes.size(); ++j) o << (j ? ", " : "") << w.done_by[j];
  o << "],\n  \"lane_done_at\": [";
  for (std::size_t j = 0; j < w.lanes.size(); ++j) o << (j ? ", " : "") << w.done_at[j];
  o << "],\n  \"duplicate_lanes\": " << w.duplicates << ",\n  \"agent_runs\": [";
  for (std::size_t i = 0; i < w.un; ++i) {
    const RunResult r = w.agents[i]->result();
    o << (i ? ",\n    " : "\n    ") << "{\"id\": " << i << ", \"failed_at\": ";
    if (!w.alive[i] || r.outcome == "crashed") o << r.end_time;
    else o << "null";
    o << ", \"outcome\": " << jsonString(r0.agents[i].outcome) << ", \"end_time\": " << r.end_time
      << ", \"battery\": " << w.agents[i]->battery() << ", \"range_fusions\": " << w.fusions[i]
      << ", \"max_error\": " << w.max_error[i] << ", \"messages_sent\": " << w.sent[i]
      << ", \"messages_shed\": " << w.shed[i];
    if (w.s.battery_swap > 0.0) o << ", \"sorties\": " << w.sorties[i];
    o << ", \"track\": [";
    for (std::size_t q = 0; q < w.tracks[i].size(); ++q) {
      const auto& p = w.tracks[i][q];
      o << (q ? ", " : "") << "[" << p[0] << ", " << p[1] << ", " << p[2] << ", " << p[3] << ", " << p[4] << ", " << p[5] << "]";
    }
    o << "], \"events\": [";
    for (std::size_t q = 0; q < r.events.size(); ++q) {
      o << (q ? ", " : "") << "{\"t\": " << r.events[q].t << ", \"kind\": " << jsonString(r.events[q].kind)
        << ", \"detail\": " << jsonString(r.events[q].detail) << "}";
    }
    o << "]}";
  }
  o << "\n  ],\n  \"assignments\": [";
  for (std::size_t q = 0; q < w.assignments.size(); ++q) {
    o << (q ? ", " : "") << "[" << w.assignments[q].first << ", " << w.assignments[q].second.first << ", [";
    const auto& b = w.assignments[q].second.second;
    for (std::size_t r = 0; r < b.size(); ++r) o << (r ? ", " : "") << b[r];
    o << "]]";
  }
  o << "],\n  \"mission_type\": " << jsonString(w.s.mission_type) << ",\n  \"tracking_until\": "
    << (std::isfinite(w.tracking_until) ? w.tracking_until : w.t) << ",\n  \"targets\": [";
  for (std::size_t k = 0; k < w.target_log.size(); ++k) {
    o << (k ? ",\n    " : "\n    ") << "[";
    for (std::size_t q = 0; q < w.target_log[k].size(); ++q) {
      const auto& p = w.target_log[k][q];
      o << (q ? ", " : "") << "[" << p[0] << ", " << p[1] << ", " << p[2] << ", " << p[3] << ", " << p[4] << ", " << p[5] << "]";
    }
    o << "]";
  }
  o << "]";
  if (!w.platforms.empty()) {
    o << ",\n  \"platforms\": [";
    for (std::size_t q = 0; q < w.platforms.size(); ++q) {
      const Platform& p = w.platforms[q];
      o << (q ? ",\n    " : "\n    ") << "{\"kind\": " << jsonString(p.kind) << ", \"side\": " << jsonString(p.side)
        << ", \"missiles_left\": " << p.missiles << ", \"track\": [";
      for (std::size_t k = 0; k < w.platform_log[q].size(); ++k) {
        const auto& x = w.platform_log[q][k];
        o << (k ? ", " : "") << "[" << x[0] << ", " << x[1] << ", " << x[2] << ", " << x[3] << "]";
      }
      o << "]}";
    }
    o << "\n  ]";
  }
  if (!w.s.gps_jammers_known) {
    o << ",\n  \"jammer_picture\": [";
    const char* gap = "\n    ";
    for (std::size_t i = 0; i < w.un; ++i) {
      const auto& j = w.agents[i]->foundJammer();
      if (!j) continue;
      o << gap << "{\"agent\": " << i << ", \"found\": " << w.jammer_found[i] << ", \"at\": [" << j->at.x() << ", " << j->at.y() << "], \"sigma\": " << j->sigma
        << ", \"radius\": " << j->radius << "}";
      gap = ",\n    ";
    }
    o << "\n  ]";
  }
  if (w.s.threats == "emitters") {
    o << ",\n  \"threat_picture\": [";
    const char* gap = "\n    ";
    for (std::size_t i = 0; i < w.un; ++i) {
      for (std::size_t q = 0; q < w.platforms.size(); ++q) {
        if (w.emitter_log[i][q].empty()) continue;
        o << gap << "{\"agent\": " << i << ", \"platform\": " << q << ", \"track\": [";
        gap = ",\n    ";
        for (std::size_t k = 0; k < w.emitter_log[i][q].size(); ++k) {
          const auto& x = w.emitter_log[i][q][k];
          o << (k ? ", " : "") << "[" << x[0] << ", " << x[1] << ", " << x[2] << ", " << x[3] << "]";
        }
        o << "]}";
      }
    }
    o << "\n  ]";
  }
  o << ",\n  \"events\": [";
  for (std::size_t q = 0; q < w.events.size(); ++q) {
    o << (q ? ",\n    " : "\n    ") << "{\"t\": " << w.events[q].t << ", \"agent\": " << w.events[q].agent
      << ", \"kind\": " << jsonString(w.events[q].kind) << ", \"detail\": " << jsonString(w.events[q].detail) << "}";
  }
  o << "\n  ]\n}\n";
}

SwarmResult runSwarm(const Scenario& s, std::uint64_t seed, std::ostream* out) {
  SwarmWorld world(s, seed);
  while (world.step()) {
  }
  if (out != nullptr) world.writeJson(*out);
  return world.result();
}

}  // namespace kestrel
