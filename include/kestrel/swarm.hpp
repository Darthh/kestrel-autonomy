#pragma once

#include <array>
#include <cstdint>
#include <memory>
#include <optional>
#include <ostream>
#include <string>
#include <unordered_map>
#include <vector>

#include "kestrel/nav.hpp"
#include "kestrel/scenario.hpp"

namespace kestrel {

// Consensus-based bundle algorithm (Choi, Brunet & How, 2009), simplified for a broadcast
// radio. Each agent greedily adds the lane with the best marginal score, inserted at its
// best place in the flight path; scores are time-discounted (sum of R * lambda^t, which
// keeps marginal gains diminishing so the auction converges). It merges its neighbours'
// broadcasts. An agent is the only authority on its own claims, so
// no stale second-hand claims circulate; done flags only ever turn on. A higher bid wins a
// conflict (ties go to the lower id), and losing a lane releases every lane bid after it,
// because those bids assumed it. Lanes held by an agent that has gone quiet are released
// after a timeout, which is how a lost vehicle's work is re-auctioned.
class CbbaAgent {
 public:
  struct Message {
    int from = -1;      // the agent whose claims these are (a relay forwards them unchanged)
    std::vector<int> winner;
    std::vector<double> bid;
    std::vector<char> done;
    double stamp = 0.0;  // when the agent sent them: late or relayed copies may arrive out of order
    // Relay announcements, which the auction ignores: the silent teammate the sender holds as a
    // relay for (-1 for none), the last one it stood down from, and the newest beacon it had
    // heard from that one when it did, so others do not fly out for the same teammate.
    int relaying = -1;
    int relay_ended = -1;
    double ended_seen = -1.0;
    bool returning = false;   // on its way home: it does not go out as a relay either
    std::vector<Vec2> route;  // the waypoints the sender has left to fly, so others can predict where it will be
  };

  CbbaAgent(int id, std::vector<Lane> lanes, double speed, std::size_t max_bundle = 4);

  // Bids are R * lambda^(absolute completion time): a bid made later is comparable with an
  // older one, so a lane changes hands only if the newcomer would really finish it sooner.
  bool buildBundle(const Vec2& position, double now);  // true if the bundle grew
  // The lane being flown right now and its exit, or -1: it is scored on the distance left,
  // not as if the vehicle had to start it again, and nothing is inserted ahead of it.
  void setInProgress(int lane, const Vec2& exit);
  Message message() const;
  // True if this agent lost a lane it had claimed. Claims older than the newest already heard
  // from the same agent are ignored (their done flags still count: those only ever turn on).
  bool receive(const Message& m);
  void markDone(int lane);
  void forget(int agent);  // agent presumed lost: its unfinished lanes become free
  void releaseAll() { releaseFrom(0); }  // gives up every lane it holds (it is off relaying, say)

  // Waypoints along the path, each lane entered at the end nearer the previous point.
  std::vector<Vec3> waypoints(const Vec2& position) const;
  const std::vector<int>& bundle() const { return bundle_; }  // order the lanes were won
  const std::vector<int>& path() const { return path_; }      // order they will be flown
  bool allDone() const;
  int winner(int lane) const { return winner_[static_cast<std::size_t>(lane)]; }
  bool done(int lane) const { return done_[static_cast<std::size_t>(lane)] != 0; }

 private:
  // Time-discounted value of flying `path` from `position`: sum of R * lambda^(finish time).
  double reward(int j) const;
  double score(const Vec2& position, const std::vector<int>& path, double now) const;
  std::pair<Vec2, Vec2> legOf(int lane, const Vec2& at) const;  // (entry, exit) from `at`
  void releaseFrom(std::size_t index);

  int id_;
  std::vector<Lane> lanes_;
  double speed_;
  std::size_t max_bundle_;
  std::vector<int> winner_;
  std::vector<double> bid_;
  std::vector<char> done_;
  std::vector<int> bundle_;
  std::vector<int> path_;
  int progress_lane_ = -1;
  Vec2 progress_exit_ = Vec2::Zero();
  std::unordered_map<int, double> newest_;  // newest stamp heard from each agent
};

// Cooperative ranging without double counting. Ranging to the same anchor every second
// repeats the same anchor error, so the ranges are not independent. Covariance intersection
// fuses information whose correlation is unknown, and repeating the same information leaves
// the estimate where one copy put it. Applied along the line of sight: the range noise to fuse
// with (to pass to AgentSim::fuseRange, which adds the anchor's own error) so that the
// drone's variance along the line of sight lands on one range's own variance (range noise
// plus the anchor's error), never below it. 0 when it is already there: nothing to fuse.
double intersectedRangeSigma(const Vec3& own, const Mat3& own_cov, const Vec3& anchor, const Mat3& anchor_cov,
                             double sigma);

struct SwarmResult {
  int lanes = 0;
  int lanes_done = 0;
  int duplicate_lanes = 0;  // lanes flown to completion by more than one agent
  double end_time = 0.0;
  double min_separation = 0.0;  // m, closest two airborne vehicles came (truth)
  // No measurement unless an airborne vehicle and the intruder overlapped in time.
  std::optional<double> intruder_miss;    // m, closest approach (truth)
  std::optional<double> well_clear_lost;  // s inside the configured well-clear volume, summed over vehicles
  // daa_alerts: s at each alert level, summed over vehicles, and how each encounter was alerted.
  std::array<double, 3> alert_time{};
  struct Encounter {
    int agent = 0;
    std::string aircraft;
    double t = 0.0, range = 0.0;  // s and m, closest approach (truth)
    // s before it that each level, or a higher one, was raised. 0: not in time, though the
    // aircraft truly entered that level's volume. Nothing: neither raised nor needed.
    std::array<std::optional<double>, 3> lead;
  };
  std::vector<Encounter> encounters;
  std::optional<double> formation_rms, formation_worst;  // m the drones were off their places in the shape
  // gps_jammers_known = 0: how far off the worst of the drones has the jammer in the end, m, and when the last of them found it, s.
  // Nothing if any of them does not know where it is.
  std::optional<double> jammer_error, jammer_found;
  double link_delivery = 0.0;   // share of swarm messages delivered under link_budget; 0 without it
  // What the run is scored from (scoring.hpp).
  std::vector<int> lane_done_by;     // -1: unfinished
  std::vector<double> lane_done_at;  // s, < 0: unfinished
  struct AgentRun {
    std::string outcome;  // the vehicle's own, or shot_down, or failed
    std::optional<double> failed_at;  // s
    double max_error = 0.0;  // m, worst horizontal navigation error
    int range_fusions = 0;
  };
  std::vector<AgentRun> agents;
  struct Assignment {
    double t = 0.0;
    int agent = 0;
    std::vector<int> lanes;
  };
  std::vector<Assignment> assignments;  // every change of a vehicle's plan, in time order
  // Per tracked ground vehicle, once a second: t, true north and east, estimated north and east, sigma.
  std::vector<std::vector<std::array<double, 6>>> target_log;
  double tracking_until = 0.0;  // s, when the first tracker headed home, or the end
};

struct SwarmEvent {
  double t = 0.0;
  int agent = -1;
  std::string kind, detail;
};

class AgentSim;

// Several vehicles in lockstep, each with its full navigation and mission stack, sharing a
// lossy, range-limited radio. The radio can also be slow (comm_latency, with jitter, so
// messages arrive out of order) and rate-limited (comm_bandwidth messages per second per
// vehicle: own claims first, then position beacons, slowed to 2 Hz, then relays), and vehicles
// can relay each other's claims (comm_relay), so the auction still agrees when not everyone
// can hear everyone; with relay_hold a multirotor also flies out to hold as a relay for a
// teammate that has fallen silent. Lanes are auctioned with CBBA, each vehicle bidding at the
// speed its own airframe flies them; vehicles also range to each
// other (cooperative localization) and broadcast position beacons (collision avoidance).
// Steppable, so a ground station can watch and change it while it runs.
class SwarmWorld {
 public:
  SwarmWorld(const Scenario& scenario, std::uint64_t seed);
  ~SwarmWorld();
  SwarmWorld(const SwarmWorld& other);  // a deep copy (a checkpoint); see AgentSim's copy
  SwarmWorld& operator=(const SwarmWorld&) = delete;

  bool step();  // one IMU step for every vehicle; false once no vehicle is still running
  double time() const;
  double nextTime() const;  // time of the step step() will run next; commands take effect from it
  bool finished() const;
  const Scenario& scenario() const;
  int agents() const;
  const AgentSim& agent(int i) const;
  bool alive(int i) const;
  bool shotDown(int i) const;  // downed by an air defense, not a simulated failure
  const std::vector<Lane>& lanes() const;
  int laneOwner(int lane) const;   // the agent whose own plan holds it, or -1
  double surveyTime() const;  // first time all lanes were complete, or -1
  int laneDoneBy(int lane) const;  // -1 while unfinished
  const std::vector<SwarmEvent>& events() const;
  int rangeFusions(int i) const;   // ranges agent i has fused from neighbours
  // Track missions: true ground-vehicle positions, their tracks, and each drone's task.
  std::vector<Vec2> vehicles() const;
  struct TrackView {
    Vec2 position, velocity;
    Mat2 cov;
  };
  std::vector<TrackView> tracks() const;
  int task(int i) const;
  const std::vector<Platform>& platforms() const;  // the scenario's platforms where they are now

  // Replaces the scenario's event lists mid-run (failures, windows, zones, jammers, wind).
  // Everything else must be unchanged. Used by the live ground station.
  void update(const Scenario& scenario);
  // Entities from another simulation (kestrel_dis): the intruder, as the scenario key
  // (empty: none), and true positions for the first ground vehicles of a track mission. A
  // vehicle no camera has seen yet is cued where it is. A place that is not finite leaves its vehicle alone.
  void setIntruder(std::vector<double> intruder);
  void placeVehicles(const std::vector<Vec2>& positions);
  SwarmResult result() const;
  void writeJson(std::ostream& out) const;

 private:
  struct Impl;
  std::unique_ptr<Impl> im_;
};

// Runs a SwarmWorld to the end. Writes swarm.json (tracks, assignments, events) to `out` when
// it is not null.
SwarmResult runSwarm(const Scenario& scenario, std::uint64_t seed, std::ostream* out = nullptr);

}  // namespace kestrel
