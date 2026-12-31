#include "kestrel/live.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <set>
#include <sstream>
#include <stdexcept>

#include "kestrel/json.hpp"
#include "kestrel/mission.hpp"
#include "kestrel/simulation.hpp"

namespace kestrel {
namespace {

const std::set<std::string> kZoneKeys = {"gps_jammers", "gps_spoofers", "comm_jammers", "no_fly_zones", "air_defenses"};
const std::set<std::string> kWindowKeys = {"gps_outages", "vo_outages", "link_losses"};

std::string num(double x, int digits = 3) {
  char buf[48];
  std::snprintf(buf, sizeof buf, "%.*f", digits, x);
  return buf;
}

// Each zone: [north, east, radius, from, until or null, command index or -1 for the scenario's own].
void zonesJson(std::ostringstream& o, const char* name, const std::vector<Zone>& zones, std::size_t base) {
  o << "\"" << name << "\":[";
  for (std::size_t i = 0; i < zones.size(); ++i) {
    const Zone& z = zones[i];
    o << (i ? "," : "") << "[" << num(z.center.x(), 1) << "," << num(z.center.y(), 1) << "," << num(z.radius, 1) << ","
      << num(z.active_from, 2) << "," << (std::isfinite(z.active_until) ? num(z.active_until, 2) : std::string("null")) << ","
      << (i >= base ? static_cast<long>(i - base) : -1L) << "]";
  }
  o << "]";
}

}  // namespace

LiveSession::LiveSession(std::string config_text, std::uint64_t seed) : base_(std::move(config_text)), seed_(seed) {
  world_ = std::make_unique<SwarmWorld>(Scenario::fromConfig(Config::parse(base_, "live")), seed_);
  sent_agent_.assign(static_cast<std::size_t>(world_->agents()), {0, 0});
  sent_world_.assign(1, 0);
}

LiveSession::~LiveSession() = default;

double LiveSession::time() const { return world_->nextTime(); }
bool LiveSession::finished() const { return world_->finished(); }

void LiveSession::advance(double seconds) {
  const double until = world_->nextTime() + seconds;
  while (world_->nextTime() < until - 1e-9) {
    checkpoint();
    if (!world_->step()) break;
  }
}

void LiveSession::checkpoint() {
  constexpr std::size_t kMaxCheckpoints = 16;  // about 1-2 MB each for three drones
  const double t = world_->nextTime();
  if (!checkpointing_ || t < next_checkpoint_ - 1e-9) return;
  try {
    checkpoints_.push_back({t, std::make_unique<SwarmWorld>(*world_)});
  } catch (const std::logic_error&) {
    checkpointing_ = false;  // rewinds replay from the start instead
    checkpoints_.clear();
    return;
  }
  if (checkpoints_.size() > kMaxCheckpoints) {  // keep every other one, twice as far apart
    std::vector<Checkpoint> kept;
    for (std::size_t i = 1; i < checkpoints_.size(); i += 2) kept.push_back(std::move(checkpoints_[i]));
    checkpoints_ = std::move(kept);
    checkpoint_every_ *= 2.0;
  }
  next_checkpoint_ = t + checkpoint_every_;
}

Config LiveSession::config(double before) const {
  Config c = Config::parse(base_, "live");
  std::vector<std::string> keys;
  for (const Command& cmd : commands_) {
    if (cmd.t >= before) continue;
    if (std::find(keys.begin(), keys.end(), cmd.key) == keys.end()) keys.push_back(cmd.key);
  }
  for (const std::string& key : keys) {
    std::string items = c.text(key, "");
    if (items == "none") items.clear();
    for (const Command& cmd : commands_) {
      if (cmd.key != key || cmd.t >= before) continue;
      std::string item = cmd.item;
      if (cmd.until >= 0.0 && cmd.until < before) item += "-" + num(cmd.until);
      items += (items.empty() ? "" : ", ") + item;
    }
    c.set(key + "=" + (items.empty() ? std::string("none") : items));
  }
  return c;
}

void LiveSession::apply() { world_->update(Scenario::fromConfig(config(1e18))); }

double LiveSession::stamp() const { return world_->nextTime() + 0.5 / world_->scenario().sensors.imu_rate; }

void LiveSession::push(const std::string& key, std::string item) {
  commands_.push_back({stamp(), key, std::move(item)});
  try {
    apply();
  } catch (...) {
    commands_.pop_back();  // an invalid command leaves the run as it was
    throw;
  }
}

void LiveSession::addZone(const std::string& key, double north, double east, double radius) {
  if (!kZoneKeys.count(key)) throw std::runtime_error("not a zone key: " + key);
  if (!(radius > 0.0)) throw std::runtime_error("radius must be positive");
  push(key, num(north, 1) + " " + num(east, 1) + " " + num(radius, 1) + "@" + num(stamp()));
}

void LiveSession::endZone(const std::string& key, int index) {
  int seen = 0;
  for (Command& cmd : commands_) {
    if (cmd.key != key || seen++ != index) continue;
    if (cmd.until >= 0.0) return;
    cmd.until = std::max(stamp(), cmd.t + 0.005);
    apply();
    return;
  }
  throw std::runtime_error("no such zone");
}

void LiveSession::recallAgent(int agent) {
  if (agent < 0 || agent >= world_->agents()) throw std::runtime_error("no such drone");
  const AgentSim& a = world_->agent(agent);
  if (!world_->alive(agent) || a.done() || !a.status().link || !a.mission().airborne())
    throw std::runtime_error("recall requires a connected airborne aircraft");
  push("agent_returns", std::to_string(agent) + "@" + num(stamp()));
}

void LiveSession::failAgent(int agent) {
  if (agent < 0 || agent >= world_->agents()) throw std::runtime_error("no such drone");
  push("agent_failures", std::to_string(agent) + "@" + num(stamp()));
}

void LiveSession::outage(const std::string& key, double seconds) {
  if (!kWindowKeys.count(key)) throw std::runtime_error("not an outage key: " + key);
  const double t = stamp();
  push(key, num(t) + "-" + num(t + std::max(seconds, 0.1)));
}

void LiveSession::setWind(double speed, double from_deg) {
  push("wind_changes", num(speed, 2) + " " + num(from_deg, 1) + "@" + num(stamp()));
}

double LiveSession::rewind(double target) {
  std::vector<Command> kept;
  for (Command cmd : commands_) {
    if (cmd.t >= target) continue;
    if (cmd.until >= target) cmd.until = -1.0;
    kept.push_back(cmd);
  }
  commands_ = kept;
  // A checkpoint at or before the target knew every command kept (they were made before it)
  // and none of the dropped ones had taken effect yet, so handing it the kept commands puts it
  // exactly where a replay from the start would be.
  while (!checkpoints_.empty() && checkpoints_.back().t > target + 1e-9) checkpoints_.pop_back();
  if (checkpoints_.empty()) {
    world_ = std::make_unique<SwarmWorld>(Scenario::fromConfig(config(1e18)), seed_);
  } else {
    world_ = std::make_unique<SwarmWorld>(*checkpoints_.back().world);
    apply();
  }
  const double from = world_->nextTime();
  next_checkpoint_ = from + checkpoint_every_;
  sent_agent_.assign(static_cast<std::size_t>(world_->agents()), {0, 0});
  sent_world_.assign(1, 0);
  advance(target - from);
  return from;
}

std::string LiveSession::exportConfig(double at) const {
  // Include commands issued on the selected frame, stamped half a step after time().
  const double before = at < 0 ? 1e18 : at + 1.0 / world_->scenario().sensors.imu_rate;
  std::ostringstream o;
  o << "# Exported from the Kestrel live ground station at t = " << num(at < 0 ? world_->time() : at, 1) << " s, seed " << seed_ << ".\n"
    << "# Replay: kestrel_swarm this.cfg --seed " << seed_ << "\n";
  const Config c = config(before);  // keep it alive: entries() returns a reference into it
  for (const auto& [key, value] : c.entries()) o << key << " = " << value << "\n";
  return o.str();
}

std::string LiveSession::tree(int agent) const {
  if (agent < 0 || agent >= world_->agents()) throw std::runtime_error("no such drone");
  return bt::describe(world_->agent(agent).mission().tree());
}

std::string LiveSession::layers() const {
  const Scenario& s = world_->scenario();
  const Scenario b = Scenario::fromConfig(Config::parse(base_, "live"));  // the scenario's own zones come first
  std::ostringstream o;
  o << "{\"fence\":" << num(s.fence_radius, 1) << ",\"survey\":[" << num(s.survey[0], 1) << "," << num(s.survey[1], 1) << ","
    << num(s.survey[2], 1) << "," << num(s.survey[3], 1) << "],\"mission\":" << jsonString(s.mission_type) << ",\"agents\":" << s.agents
    << ",\"duration\":" << num(s.duration, 1) << ",\"airframe\":" << jsonString(s.airframe) << ",\"limits\":{\"nav_sigma_max\":"
    << num(s.nav_sigma_max, 2) << ",\"battery_reserve\":" << num(s.battery_reserve, 1) << ",\"battery_critical\":"
    << num(s.battery_critical, 1) << ",\"link_timeout\":" << num(s.link_timeout, 1) << ",\"avoid_radius\":" << num(s.avoid_radius, 1)
    << ",\"comm_range\":" << num(s.comm_range, 1) << ",\"cruise_speed\":" << num(s.cruise_speed, 1) << ",\"wing_speed\":" << num(s.wing_speed, 1) << ",\"altitude\":"
    << num(s.altitude, 1) << "},";
  if (s.sar_targets > 0)
    o << "\"rescue_drift\":[" << num(s.target_drift[0]) << "," << num(s.target_drift[1]) << "],\"rescue_spread\":"
      << num(walkNoise(s.target_walk)) << ",";
  zonesJson(o, "no_fly_zones", s.no_fly_zones, b.no_fly_zones.size());
  o << ",";
  zonesJson(o, "gps_jammers", s.gps_jammers, b.gps_jammers.size());
  o << ",";
  zonesJson(o, "gps_spoofers", s.gps_spoofers, b.gps_spoofers.size());
  o << ",";
  zonesJson(o, "comm_jammers", s.comm_jammers, b.comm_jammers.size());
  o << ",";
  zonesJson(o, "air_defenses", s.air_defenses, b.air_defenses.size());
  o << ",\"airframes\":[";  // each drone's own type, for a mixed fleet
  for (int i = 0; i < world_->agents(); ++i) o << (i ? "," : "") << jsonString(world_->agent(i).scenario().airframe);
  o << "],\"lanes\":[";
  const auto& lanes = world_->lanes();
  for (std::size_t j = 0; s.skill.empty() && j < lanes.size(); ++j) {
    o << (j ? "," : "") << "[" << num(lanes[j].a.x(), 1) << "," << num(lanes[j].a.y(), 1) << "," << num(lanes[j].b.x(), 1) << ","
      << num(lanes[j].b.y(), 1) << "]";
  }
  o << "]}";
  return o.str();
}

std::string LiveSession::state() const {
  const SwarmWorld& w = *world_;
  std::ostringstream o;
  o << "{\"t\":" << num(w.time(), 2) << ",\"finished\":" << (w.finished() ? "true" : "false") << ",\"agents\":[";
  for (int i = 0; i < w.agents(); ++i) {
    const AgentSim& a = w.agent(i);
    const TruthState& x = a.truth();
    const NavFilter& f = a.navigation();
    const NavState& e = f.state();
    const MatN& P = f.cov();
    const AgentStatus st = a.status();
    const Mission& m = a.mission();
    std::string outcome = !w.alive(i) ? (w.shotDown(i) ? "shot_down" : "failed") : ((a.done() || w.finished()) ? a.outcome() : "flying");
    o << (i ? "," : "") << "{\"id\":" << i << ",\"alive\":" << (w.alive(i) && outcome != "crashed" ? 1 : 0) << ",\"outcome\":" << jsonString(outcome)
      << ",\"p\":[" << num(x.p.x(), 2) << "," << num(x.p.y(), 2) << "," << num(-x.p.z(), 1) << "],\"v\":[" << num(x.v.x(), 2) << ","
      << num(x.v.y(), 2) << "],\"e\":[" << num(e.p.x(), 2) << "," << num(e.p.y(), 2) << "],\"P\":[" << num(P(0, 0), 3) << ","
      << num(P(0, 1), 3) << "," << num(P(1, 1), 3) << "],\"err\":" << num((x.p - e.p).head<2>().norm(), 2)
      << ",\"sigma\":" << num(Mission::horizontalSigma(P.block<3, 3>(0, 0)), 2) << ",\"battery\":" << num(a.battery(), 1)
      << ",\"returnMargin\":" << num(20 * m.contingencyFeatures()[1], 2)
      << ",\"finishMargin\":" << num(20 * m.contingencyFeatures()[5], 2)
      << ",\"behavior\":" << jsonString(m.activePath()) << ",\"wing\":" << (st.wing ? 1 : 0) << ",\"gps\":" << (st.gps ? 1 : 0)
      << ",\"gps_used\":" << (st.gps_used ? 1 : 0) << ",\"vo\":" << (st.vo ? 1 : 0) << ",\"link\":" << (st.link ? 1 : 0)
      << ",\"safety\":" << (st.safety ? 1 : 0) << ",\"avoiding\":" << (st.avoiding ? 1 : 0) << ",\"spoof\":" << num(st.spoof, 1)
      << ",\"gps_checked\":" << (st.gps_checked ? 1 : 0)
      << ",\"fusions\":" << w.rangeFusions(i) << ",\"task\":" << w.task(i)
      << ",\"surveyAlt\":" << num(a.scenario().altitude, 1) << ",\"airframe\":" << jsonString(a.scenario().airframe) << ",\"alt\":" << num(-e.p.z(), 2)
      << ",\"velocity\":[" << num(e.v.x()) << "," << num(e.v.y()) << "," << num(-e.v.z()) << "]"
      << ",\"wind\":[" << num(e.wind.x()) << "," << num(e.wind.y()) << "]"
      << ",\"accel\":[" << num(st.accel.x()) << "," << num(st.accel.y()) << "," << num(st.accel.z()) << "]"
      << ",\"gyro\":[" << num(st.gyro.x(), 5) << "," << num(st.gyro.y(), 5) << "," << num(st.gyro.z(), 5) << "]"
      << ",\"goal\":";
    if (m.guidance().mode == GuidanceMode::Idle) {
      o << "null";
    } else {
      o << "[" << num(m.guidance().target.x(), 1) << "," << num(m.guidance().target.y(), 1) << "]";
    }
    if (!m.route().empty()) {  // the detour points still ahead, then where they lead
      o << ",\"route\":[";
      for (const Vec3& q : m.route()) {
        const Vec3 p = m.inNed(q);
        o << "[" << num(p.x(), 1) << "," << num(p.y(), 1) << "," << num(-p.z(), 1) << "],";
      }
      const Vec3 end = m.inNed(m.routeEnd());
      o << "[" << num(end.x(), 1) << "," << num(end.y(), 1) << "," << num(-end.z(), 1) << "]]";
    }
    o << ",\"imu_ok\":" << st.imu_ok << ",\"baro_ok\":" << st.baro_ok << ",\"mag_ok\":" << st.mag_ok
      << ",\"attitude\":[" << num(e.q.w(), 5) << "," << num(e.q.x(), 5) << "," << num(e.q.y(), 5) << "," << num(e.q.z(), 5) << "]";
    if (a.scenario().ship) {
      const auto d = a.deck();
      const auto touch = a.result().touchdown;
      o << ",\"deck\":{\"n\":" << num(d.position.x()) << ",\"e\":" << num(d.position.y()) << ",\"heave\":" << num(d.heave)
        << ",\"roll\":" << num(d.roll * 180 / kPi) << ",\"pitch\":" << num(d.pitch * 180 / kPi)
        << ",\"speed\":" << num(d.heave_rate) << "}";
      if (touch.t >= 0) {
        o << ",\"touchdown\":{\"t\":" << num(touch.t) << ",\"onDeck\":" << (touch.on_deck ? "true" : "false")
          << ",\"offset\":" << num(touch.deck_offset) << ",\"speed\":" << num(touch.rel_speed)
          << ",\"tilt\":" << num(touch.tilt * 180 / kPi) << "}";
      }
    }
    if (a.scenario().sar_targets > 0) {
      const auto rescue = a.result();
      o << ",\"observations\":[";
      bool comma = false;
      const auto append = [&](const std::vector<Track>& tracks, const char* sensor) {
        for (const Track& tr : tracks) {
          o << (comma ? "," : "") << "{\"id\":" << tr.id << ",\"sensor\":\"" << sensor
            << "\",\"n\":" << num(tr.x.x()) << ",\"e\":" << num(tr.x.y()) << ",\"hits\":" << tr.hits
            << ",\"time\":" << num(tr.confirmed_at) << ",\"last\":" << num(tr.last)
            << ",\"at\":" << num(rescue.end_time) << ",\"cov\":[" << num(tr.P(0, 0), 6)
            << "," << num(tr.P(0, 1), 6) << "," << num(tr.P(1, 1), 6) << "]}";
          comma = true;
        }
      };
      append(rescue.sar_tracks, "optical");
      append(rescue.sar_thermal_tracks, "thermal");
      o << "]";
    }
    o << "}";
  }
  o << "],\"lanes\":[";
  for (int j = 0; w.scenario().skill.empty() && j < static_cast<int>(w.lanes().size()); ++j)
    o << (j ? "," : "") << "[" << w.laneOwner(j) << "," << w.laneDoneBy(j) << "]";
  const double surveyed = w.surveyTime();
  o << "],\"surveyed\":" << (surveyed < 0.0 ? "null" : num(surveyed, 2)) << ",\"vehicles\":[";
  const auto vehicles = w.vehicles();
  for (std::size_t k = 0; k < vehicles.size(); ++k) o << (k ? "," : "") << "[" << num(vehicles[k].x(), 1) << "," << num(vehicles[k].y(), 1) << "]";
  o << "],\"tracks\":[";
  const auto tracks = w.tracks();
  for (std::size_t k = 0; k < tracks.size(); ++k) {
    const auto& tr = tracks[k];
    o << (k ? "," : "") << "[" << num(tr.position.x(), 1) << "," << num(tr.position.y(), 1) << "," << num(tr.cov(0, 0), 1) << ","
      << num(tr.cov(0, 1), 1) << "," << num(tr.cov(1, 1), 1) << "]";
  }
  // New events since the last call: the world's, then each vehicle's own.
  o << "],\"events\":[";
  bool first = true;
  const auto& world_events = w.events();
  for (std::size_t q = sent_world_[0]; q < world_events.size(); ++q) {
    const SwarmEvent& ev = world_events[q];
    if (ev.kind == "lane_lost") continue;  // chatty: the auction's normal give and take
    o << (first ? "" : ",") << "[" << num(ev.t, 1) << "," << ev.agent << "," << jsonString(ev.kind) << "," << jsonString(ev.detail) << "]";
    first = false;
  }
  sent_world_[0] = world_events.size();
  for (int i = 0; i < w.agents(); ++i) {
    // Count what was sent from each list: a timestamp cut-off would drop a new event that
    // shares its time with one already sent.
    auto& sent = sent_agent_[static_cast<std::size_t>(i)];
    const AgentSim& a = w.agent(i);
    std::vector<Event> fresh;
    const std::vector<Event>* lists[2] = {&a.mission().events(), &a.sensorEvents()};
    for (std::size_t k = 0; k < 2; ++k) {
      const std::size_t from = std::min(sent[k], lists[k]->size());
      fresh.insert(fresh.end(), lists[k]->begin() + static_cast<std::ptrdiff_t>(from), lists[k]->end());
      sent[k] = lists[k]->size();
    }
    std::stable_sort(fresh.begin(), fresh.end(), [](const Event& x, const Event& y) { return x.t < y.t; });
    for (const Event& ev : fresh) {
      if (ev.kind == "waypoint" || ev.kind == "avoidance_clear") continue;
      o << (first ? "" : ",") << "[" << num(ev.t, 1) << "," << i << "," << jsonString(ev.kind) << "," << jsonString(ev.detail) << "]";
      first = false;
    }
  }
  o << "]}";
  return o.str();
}

}  // namespace kestrel
