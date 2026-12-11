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

double CbbaAgent::score(const Vec2& position, const std::vector<int>& path, double now) const {
  Vec2 at = position;
  double t = now, total = 0.0;
  for (const int j : path) {
    const auto [in, out] = entryExit(lanes_[static_cast<std::size_t>(j)], at);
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
      const auto [in, out] = entryExit(lanes_[static_cast<std::size_t>(j)], at);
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
      for (std::size_t pos = 0; pos <= path_.size(); ++pos) {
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

SwarmResult runSwarm(const Scenario& s, std::uint64_t seed, std::ostream* out) {
  const std::vector<Lane> lanes = surveyLanes(s);
  const int n = s.agents;
  const auto un = static_cast<std::size_t>(n);
  Rng radio(seed * 7919 + 1);

  std::vector<std::unique_ptr<AgentSim>> agents;
  std::vector<CbbaAgent> cbba;
  for (int i = 0; i < n; ++i) {
    Scenario si = s;
    si.home = {0.0, (i - 0.5 * (n - 1)) * kPadSpacing};
    agents.push_back(std::make_unique<AgentSim>(si, seed * 1000 + static_cast<std::uint64_t>(i)));
    cbba.emplace_back(i, lanes, s.cruise_speed);
  }
  std::vector<double> fail_at(un, std::numeric_limits<double>::infinity());
  for (const auto& [agent, t] : s.agent_failures) {
    if (agent >= 0 && agent < n) fail_at[static_cast<std::size_t>(agent)] = t;
  }

  struct SwarmEvent {
    double t;
    int agent;
    std::string kind, detail;
  };
  struct PlanItem {
    int lane;
    std::size_t exit_index;  // index of the lane's exit in the agent's waypoint list
  };
  std::vector<char> alive(un, 1);
  std::vector<double> heard(un * un, 0.0);
  std::vector<char> forgotten(un * un, 0);
  std::vector<std::vector<PlanItem>> plan(un);
  std::vector<int> done_by(lanes.size(), -1);
  std::vector<double> done_at(lanes.size(), -1.0);
  int duplicates = 0;
  std::vector<SwarmEvent> events;
  std::vector<std::vector<std::array<double, 3>>> tracks(un);
  std::vector<std::pair<double, std::pair<int, std::vector<int>>>> assignments;

  const auto running = [&](std::size_t i) { return alive[i] && !agents[i]->done(); };
  const auto position = [&](std::size_t i) -> Vec2 { return agents[i]->navigation().state().p.head<2>(); };

  // Give agent i waypoints for its bundle, keeping a lane already in progress at the front.
  const auto replan = [&](std::size_t i) {
    Mission& m = agents[i]->mission();
    const std::size_t next = m.nextWaypoint();
    std::vector<Vec3> wps;
    std::vector<PlanItem> items;
    Vec2 at = position(i);
    int kept = -1;
    for (const PlanItem& item : plan[i]) {
      const auto& owned_path = cbba[i].path();
      const bool owned = std::find(owned_path.begin(), owned_path.end(), item.lane) != owned_path.end();
      if (item.exit_index == next && next > 0 && next < m.waypoints().size() && owned) {
        kept = item.lane;
        wps.push_back(m.waypoints()[next]);
        items.push_back({item.lane, 0});
        at = wps.back().head<2>();
      }
    }
    for (const int lane : cbba[i].path()) {
      if (lane == kept) continue;
      const Lane& l = lanes[static_cast<std::size_t>(lane)];
      const auto [in, exit] = entryExit(l, at);
      wps.emplace_back(in.x(), in.y(), l.a.z());
      wps.emplace_back(exit.x(), exit.y(), l.a.z());
      items.push_back({lane, wps.size() - 1});
      at = exit;
    }
    m.setWaypoints(std::move(wps));
    plan[i] = std::move(items);
    assignments.push_back({agents[i]->time(), {static_cast<int>(i), cbba[i].path()}});
  };
  const auto planLanes = [&](std::size_t i) {
    std::vector<int> lanes_in_plan;
    for (const PlanItem& item : plan[i]) lanes_in_plan.push_back(item.lane);
    return lanes_in_plan;
  };

  const double dt = 1.0 / s.sensors.imu_rate;
  const long steps = std::lround(s.duration / dt);
  double next_coordination = 0.0, next_track = 0.0, t = 0.0;
  for (long k = 0; k <= steps; ++k) {
    t = static_cast<double>(k) * dt;
    bool any = false;
    for (std::size_t i = 0; i < un; ++i) {
      if (alive[i] && t >= fail_at[i]) {
        alive[i] = 0;
        events.push_back({t, static_cast<int>(i), "agent_failed", "stops flying and broadcasting"});
      }
      if (running(i)) any = agents[i]->step() || any;
    }
    if (!any) break;

    if (t >= next_track) {
      next_track += 1.0;
      for (std::size_t i = 0; i < un; ++i) {
        if (running(i)) tracks[i].push_back({t, agents[i]->truth().p.x(), agents[i]->truth().p.y()});
      }
    }
    if (t < next_coordination) continue;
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
    // Broadcast over the lossy, range-limited radio.
    for (std::size_t i = 0; i < un; ++i) {
      if (!running(i)) continue;
      const CbbaAgent::Message msg = cbba[i].message();
      for (std::size_t j = 0; j < un; ++j) {
        if (j == i || !running(j)) continue;
        if ((position(i) - position(j)).norm() > s.comm_range || radio.uniform() < s.comm_drop) continue;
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
    // Re-plan, and send home anyone who knows every lane is done.
    for (std::size_t i = 0; i < un; ++i) {
      if (!running(i)) continue;
      cbba[i].buildBundle(position(i), t);
      if (planLanes(i) != cbba[i].path()) replan(i);
      if (cbba[i].allDone()) agents[i]->mission().closeSurvey();
    }
  }

  SwarmResult result;
  result.lanes = static_cast<int>(lanes.size());
  result.lanes_done = static_cast<int>(std::count_if(done_by.begin(), done_by.end(), [](int a) { return a >= 0; }));
  result.duplicate_lanes = duplicates;
  result.end_time = t;

  if (out != nullptr) {
    std::ostream& o = *out;
    o << std::fixed << std::setprecision(2);
    o << "{\n  \"scenario\": " << quoted(s.name) << ",\n  \"agents\": " << n << ",\n  \"end_time\": " << t
      << ",\n  \"comm_drop\": " << s.comm_drop << ",\n  \"lanes\": [";
    for (std::size_t j = 0; j < lanes.size(); ++j) {
      o << (j ? ", " : "") << "[" << lanes[j].a.x() << ", " << lanes[j].a.y() << ", " << lanes[j].b.x() << ", " << lanes[j].b.y() << "]";
    }
    o << "],\n  \"lane_done_by\": [";
    for (std::size_t j = 0; j < lanes.size(); ++j) o << (j ? ", " : "") << done_by[j];
    o << "],\n  \"lane_done_at\": [";
    for (std::size_t j = 0; j < lanes.size(); ++j) o << (j ? ", " : "") << done_at[j];
    o << "],\n  \"duplicate_lanes\": " << duplicates << ",\n  \"agent_runs\": [";
    for (std::size_t i = 0; i < un; ++i) {
      const RunResult r = agents[i]->result();
      o << (i ? ",\n    " : "\n    ") << "{\"id\": " << i << ", \"failed_at\": ";
      if (std::isfinite(fail_at[i]) && fail_at[i] <= t) o << fail_at[i]; else o << "null";
      o << ", \"outcome\": " << quoted(alive[i] ? r.outcome : "failed") << ", \"end_time\": " << r.end_time
        << ", \"battery\": " << agents[i]->battery() << ", \"track\": [";
      for (std::size_t q = 0; q < tracks[i].size(); ++q) {
        o << (q ? ", " : "") << "[" << tracks[i][q][0] << ", " << tracks[i][q][1] << ", " << tracks[i][q][2] << "]";
      }
      o << "]}";
    }
    o << "\n  ],\n  \"assignments\": [";
    for (std::size_t q = 0; q < assignments.size(); ++q) {
      o << (q ? ", " : "") << "[" << assignments[q].first << ", " << assignments[q].second.first << ", [";
      const auto& b = assignments[q].second.second;
      for (std::size_t r = 0; r < b.size(); ++r) o << (r ? ", " : "") << b[r];
      o << "]]";
    }
    o << "],\n  \"events\": [";
    for (std::size_t q = 0; q < events.size(); ++q) {
      o << (q ? ",\n    " : "\n    ") << "{\"t\": " << events[q].t << ", \"agent\": " << events[q].agent
        << ", \"kind\": " << quoted(events[q].kind) << ", \"detail\": " << quoted(events[q].detail) << "}";
    }
    o << "\n  ]\n}\n";
  }
  return result;
}

}  // namespace kestrel
