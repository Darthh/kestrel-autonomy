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

#include "kestrel/rng.hpp"
#include "kestrel/simulation.hpp"

namespace kestrel {
namespace {

constexpr double kReward = 1000.0;
constexpr double kDiscount = 0.995;          // per second of flight before the lane is finished
constexpr double kCoordinationPeriod = 1.0;  // s between broadcasts
constexpr double kLostAfter = 10.0;          // s of silence before an agent is presumed lost
constexpr double kPadSpacing = 30.0;         // m between launch pads
constexpr double kOutbidMargin = 1.05;       // a bid must beat the holder's by 5 % to take a lane
constexpr double kBeaconPeriod = 0.2;        // s between position beacons (collision avoidance)
constexpr double kBeaconExpiry = 2.0;        // s after which a neighbour's last beacon is forgotten

// (entry, exit): enter at the end nearer `from`.
std::pair<Vec2, Vec2> entryExit(const Lane& lane, const Vec2& from) {
  const Vec2 a = lane.a.head<2>(), b = lane.b.head<2>();
  return (a - from).norm() <= (b - from).norm() ? std::make_pair(a, b) : std::make_pair(b, a);
}

std::string quoted(const std::string& s) {
  std::string out = "\"";
  for (const char c : s) {
    if (c == '"' || c == '\\') out += '\\';
    if (static_cast<unsigned char>(c) >= 0x20) out += c;
  }
  return out + "\"";
}

}  // namespace

std::vector<Lane> surveyLanes(const Scenario& s) {
  const auto [n0, e0, n1, e1] = s.survey;
  const int rows = static_cast<int>(std::floor(std::abs(e1 - e0) / s.survey_spacing + 1e-9)) + 1;
  const double step = e1 >= e0 ? s.survey_spacing : -s.survey_spacing;
  std::vector<Lane> lanes;
  for (int r = 0; r < rows; ++r) {
    const double e = e0 + r * step;
    lanes.push_back({Vec3(n0, e, -s.altitude), Vec3(n1, e, -s.altitude)});
  }
  return lanes;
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

double CbbaAgent::score(const Vec2& position, const std::vector<int>& path, double now) const {
  Vec2 at = position;
  double t = now, total = 0.0;
  for (const int j : path) {
    const auto [in, out] = legOf(j, at);
    t += ((in - at).norm() + (out - in).norm()) / speed_;
    total += kReward * std::pow(kDiscount, t);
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
      bid_[static_cast<std::size_t>(j)] = kReward * std::pow(kDiscount, t);
      at = out;
    }
  }
  bool grew = false;
  while (bundle_.size() < max_bundle_) {
    const double base = score(position, path_, now);
    int best = -1;
    std::size_t best_pos = 0;
    double best_gain = 0.0;
    for (std::size_t j = 0; j < lanes_.size(); ++j) {
      if (done_[j] || winner_[j] == id_) continue;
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
  for (std::size_t j = 0; j < done_.size(); ++j) done_[j] = done_[j] || m.done[j];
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
  };

  Impl(const Scenario& scenario, std::uint64_t seed_)
      : s(scenario), seed(seed_), lanes(surveyLanes(scenario)), n(scenario.agents), un(static_cast<std::size_t>(n)),
        radio(seed_ * 7919 + 1), beacon_rng(seed_ * 104729 + 3), coop_rng(seed_ * 15485863 + 5) {
    for (int i = 0; i < n; ++i) {
      Scenario si = s;
      si.home = {0.0, (i - 0.5 * (n - 1)) * kPadSpacing};
      homes.push_back(si.home);
      agents.push_back(std::make_unique<AgentSim>(si, seed * 1000 + static_cast<std::uint64_t>(i)));
      cbba.emplace_back(i, lanes, s.cruise_speed);
    }
    fail_at.assign(un, std::numeric_limits<double>::infinity());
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
    dt = 1.0 / s.sensors.imu_rate;
    steps = std::lround(s.duration / dt);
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
      items.push_back({kept, 0, true});
      at = wps.back().head<2>();
    }
    for (const int lane : cbba[i].path()) {
      if (lane == kept) continue;
      const Lane& l = lanes[static_cast<std::size_t>(lane)];
      const auto [in, exit] = entryExit(l, at);
      wps.emplace_back(in.x(), in.y(), l.a.z());
      transit.push_back(1);
      wps.emplace_back(exit.x(), exit.y(), l.a.z());
      transit.push_back(0);
      items.push_back({lane, wps.size() - 1, false});
      at = exit;
    }
    m.setWaypoints(std::move(wps), std::move(transit));
    plan[i] = std::move(items);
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
    for (std::size_t i = 0; i < un; ++i) {
      if (!running(i)) continue;
      std::vector<Neighbour> known;
      for (std::size_t j = 0; j < un; ++j) {
        if (j == i) continue;
        auto& [heard_at, beacon] = last_beacon[i * un + j];
        const bool received = airborne(j) && (position(i) - position(j)).norm() <= s.comm_range &&
                              beacon_rng.uniform() >= s.comm_drop && !radioJammed(i) && !radioJammed(j);
        if (received) {
          const NavFilter& f = agents[j]->navigation();
          heard_at = t;
          beacon = {f.state().p.head<2>(), f.state().v.head<2>(), Mission::horizontalSigma(f.cov().block<3, 3>(0, 0))};
        }
        if (!airborne(j) || heard_at < 0.0 || t - heard_at > kBeaconExpiry) continue;
        Neighbour nb = beacon;
        nb.p += nb.v * (t - heard_at);
        known.push_back(nb);
      }
      agents[i]->setNeighbours(std::move(known));
    }
  }

  // Cooperative localization: a vehicle without a GPS fix ranges to neighbours that have one,
  // and are at least twice as certain. Information flows only from GPS-aided estimates to
  // denied ones, so it never loops back (A helps B, then B "helps" A with A's own information),
  // which is what makes naive cooperative filters overconfident. The anchor's own uncertainty
  // is folded into the range noise.
  void cooperate() {
    for (std::size_t i = 0; i < un; ++i) {
      if (!airborne(i) || agents[i]->status().gps_used) continue;
      for (std::size_t j = 0; j < un; ++j) {
        if (j == i || !airborne(j) || !agents[j]->status().gps_used) continue;
        const double d = (agents[i]->truth().p - agents[j]->truth().p).norm();
        if (d > s.coop_range || radioJammed(i) || radioJammed(j) || coop_rng.uniform() < s.comm_drop) continue;
        const NavFilter& fi = agents[i]->navigation();
        const NavFilter& fj = agents[j]->navigation();
        if (fj.cov().topLeftCorner<2, 2>().trace() >= 0.5 * fi.cov().topLeftCorner<2, 2>().trace()) continue;
        const double range = d + coop_rng.normal(s.coop_sigma);
        if (agents[i]->fuseRange(fj.state().p, fj.cov().block<3, 3>(0, 0), range, s.coop_sigma)) ++fusions[i];
      }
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
    bool any = false;
    for (std::size_t i = 0; i < un; ++i) {
      if (alive[i] && t >= fail_at[i]) {
        alive[i] = 0;
        events.push_back({t, static_cast<int>(i), "agent_failed", "stops flying and broadcasting"});
      }
      if (running(i)) any = agents[i]->step() || any;
    }
    if (!any) {
      finished = true;
      return false;
    }
    for (std::size_t i = 0; i < un; ++i) {
      if (!running(i)) continue;
      max_error[i] = std::max(max_error[i], (agents[i]->truth().p - agents[i]->navigation().state().p).head<2>().norm());
      for (std::size_t j = i + 1; j < un; ++j) {
        if (airborne(i) && airborne(j)) min_separation = std::min(min_separation, (agents[i]->truth().p - agents[j]->truth().p).norm());
      }
    }

    if (t >= next_track) {
      next_track += 1.0;
      for (std::size_t i = 0; i < un; ++i) {
        if (!running(i)) continue;
        const NavFilter& f = agents[i]->navigation();
        tracks[i].push_back({t, agents[i]->truth().p.x(), agents[i]->truth().p.y(), f.state().p.x(), f.state().p.y(),
                             Mission::horizontalSigma(f.cov().block<3, 3>(0, 0))});
      }
    }
    if (s.collision_avoidance && t >= next_beacon) {
      next_beacon += kBeaconPeriod;
      beacons();
    }
    if (t < next_coordination) return true;
    next_coordination += kCoordinationPeriod;

    // Credit finished lanes.
    for (std::size_t i = 0; i < un; ++i) {
      if (!running(i)) continue;
      for (const PlanItem& item : plan[i]) {
        if (agents[i]->mission().nextWaypoint() > item.exit_index && !cbba[i].done(item.lane)) {
          cbba[i].markDone(item.lane);
          const auto lane = static_cast<std::size_t>(item.lane);
          if (done_by[lane] >= 0) {
            ++duplicates;
          } else {
            done_by[lane] = static_cast<int>(i);
            done_at[lane] = t;
          }
          events.push_back({t, static_cast<int>(i), "lane_done", "lane " + std::to_string(item.lane)});
        }
      }
    }
    // Broadcast over the lossy, range-limited radio; a radio jammer silences anyone inside it.
    for (std::size_t i = 0; i < un; ++i) {
      if (!running(i)) continue;
      const CbbaAgent::Message msg = cbba[i].message();
      for (std::size_t j = 0; j < un; ++j) {
        if (j == i || !running(j)) continue;
        if ((position(i) - position(j)).norm() > s.comm_range || radio.uniform() < s.comm_drop) continue;
        if (radioJammed(i) || radioJammed(j)) continue;
        heard[j * un + i] = t;
        forgotten[j * un + i] = 0;
        if (cbba[j].receive(msg)) events.push_back({t, static_cast<int>(j), "lane_lost", "outbid by agent " + std::to_string(i)});
      }
    }
    // Agents that have gone quiet are presumed lost; their unfinished lanes go back to auction.
    for (std::size_t j = 0; j < un; ++j) {
      if (!running(j)) continue;
      for (std::size_t i = 0; i < un; ++i) {
        if (i == j || forgotten[j * un + i] || t - heard[j * un + i] <= kLostAfter) continue;
        if (agents[i]->done() && alive[i]) continue;  // landed after finishing: not lost
        forgotten[j * un + i] = 1;
        cbba[j].forget(static_cast<int>(i));
        events.push_back({t, static_cast<int>(j), "agent_presumed_lost", "agent " + std::to_string(i) + " silent for 10 s"});
      }
    }
    if (s.coop_localization) cooperate();
    // Re-plan, and send home anyone who knows every lane is done.
    for (std::size_t i = 0; i < un; ++i) {
      if (!running(i)) continue;
      const int current = laneInProgress(i);
      const Mission& m = agents[i]->mission();
      cbba[i].setInProgress(current, current >= 0 ? Vec2(m.waypoints()[m.nextWaypoint()].head<2>()) : Vec2::Zero());
      cbba[i].buildBundle(position(i), t);
      if (planLanes(i) != desiredOrder(i)) replan(i);
      if (cbba[i].allDone()) agents[i]->mission().closeSurvey();
    }
    return true;
  }

  Scenario s;
  std::uint64_t seed;
  std::vector<Lane> lanes;
  int n;
  std::size_t un;
  Rng radio, beacon_rng, coop_rng;
  std::vector<std::unique_ptr<AgentSim>> agents;
  std::vector<std::array<double, 2>> homes;
  std::vector<CbbaAgent> cbba;
  std::vector<double> fail_at;
  std::vector<char> alive;
  std::vector<double> heard;
  std::vector<char> forgotten;
  std::vector<std::vector<PlanItem>> plan;
  std::vector<int> done_by;
  std::vector<double> done_at;
  int duplicates = 0;
  std::vector<SwarmEvent> events;
  std::vector<std::vector<std::array<double, 6>>> tracks;  // t, north, east, est north, est east, sigma
  std::vector<std::pair<double, std::pair<int, std::vector<int>>>> assignments;
  std::vector<int> fusions;
  std::vector<std::pair<double, Neighbour>> last_beacon;  // [receiver * n + sender]: (time heard, beacon)
  std::vector<double> max_error;
  double min_separation = std::numeric_limits<double>::infinity();
  double dt = 0.005, t = 0.0, next_coordination = 0.0, next_track = 0.0, next_beacon = 0.0;
  long k = 0, steps = 0;
  bool finished = false;
};

SwarmWorld::SwarmWorld(const Scenario& scenario, std::uint64_t seed) : im_(std::make_unique<Impl>(scenario, seed)) {}
SwarmWorld::~SwarmWorld() = default;
bool SwarmWorld::step() { return im_->step(); }
double SwarmWorld::time() const { return im_->t; }
const Scenario& SwarmWorld::scenario() const { return im_->s; }
int SwarmWorld::agents() const { return im_->n; }
const AgentSim& SwarmWorld::agent(int i) const { return *im_->agents[static_cast<std::size_t>(i)]; }
bool SwarmWorld::alive(int i) const { return im_->alive[static_cast<std::size_t>(i)] != 0; }
const std::vector<Lane>& SwarmWorld::lanes() const { return im_->lanes; }
int SwarmWorld::laneDoneBy(int lane) const { return im_->done_by[static_cast<std::size_t>(lane)]; }
const std::vector<SwarmEvent>& SwarmWorld::events() const { return im_->events; }
int SwarmWorld::rangeFusions(int i) const { return im_->fusions[static_cast<std::size_t>(i)]; }
double SwarmWorld::maxError(int i) const { return im_->max_error[static_cast<std::size_t>(i)]; }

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
    Scenario si = scenario;
    si.home = im_->homes[i];
    im_->agents[i]->updateScenario(si);
  }
}

SwarmResult SwarmWorld::result() const {
  SwarmResult result;
  result.lanes = static_cast<int>(im_->lanes.size());
  result.lanes_done = static_cast<int>(std::count_if(im_->done_by.begin(), im_->done_by.end(), [](int a) { return a >= 0; }));
  result.duplicate_lanes = im_->duplicates;
  result.end_time = im_->t;
  result.min_separation = std::isfinite(im_->min_separation) ? im_->min_separation : 0.0;
  return result;
}

void SwarmWorld::writeJson(std::ostream& o) const {
  const Impl& w = *im_;
  const SwarmResult r0 = result();
  o << std::fixed << std::setprecision(2);
  o << "{\n  \"scenario\": " << quoted(w.s.name) << ",\n  \"agents\": " << w.n << ",\n  \"end_time\": " << w.t
    << ",\n  \"comm_drop\": " << w.s.comm_drop << ",\n  \"min_separation\": " << r0.min_separation << ",\n  \"lanes\": [";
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
    if (std::isfinite(w.fail_at[i]) && w.fail_at[i] <= w.t) o << w.fail_at[i]; else o << "null";
    o << ", \"outcome\": " << quoted(w.alive[i] ? r.outcome : "failed") << ", \"end_time\": " << r.end_time
      << ", \"battery\": " << w.agents[i]->battery() << ", \"range_fusions\": " << w.fusions[i]
      << ", \"max_error\": " << w.max_error[i] << ", \"track\": [";
    for (std::size_t q = 0; q < w.tracks[i].size(); ++q) {
      const auto& p = w.tracks[i][q];
      o << (q ? ", " : "") << "[" << p[0] << ", " << p[1] << ", " << p[2] << ", " << p[3] << ", " << p[4] << ", " << p[5] << "]";
    }
    o << "], \"events\": [";
    for (std::size_t q = 0; q < r.events.size(); ++q) {
      o << (q ? ", " : "") << "{\"t\": " << r.events[q].t << ", \"kind\": " << quoted(r.events[q].kind)
        << ", \"detail\": " << quoted(r.events[q].detail) << "}";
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
  o << "],\n  \"events\": [";
  for (std::size_t q = 0; q < w.events.size(); ++q) {
    o << (q ? ",\n    " : "\n    ") << "{\"t\": " << w.events[q].t << ", \"agent\": " << w.events[q].agent
      << ", \"kind\": " << quoted(w.events[q].kind) << ", \"detail\": " << quoted(w.events[q].detail) << "}";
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
