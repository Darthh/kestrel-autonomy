// Kestrel as the pilot of another autopilot: who is in charge, and when it goes quiet.
#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <set>
#include <string>
#include <vector>

#include "kestrel/companion.hpp"

using namespace kestrel;
namespace mav = kestrel::mavlink;

namespace {

const std::string kPlan = "survey = 30 -30 130 30\nsurvey_spacing = 30\naltitude = 25\ncruise_speed = 8\nfence_radius = 400\n";
constexpr std::uint32_t kOffboard = 6u << 16, kPosctl = 3u << 16, kAutoLand = 4u << 16 | 6u << 24;
constexpr std::uint16_t kAskForMessage = 511;

// PX4 as a point that flies the velocities it is sent, on a clock the test turns.
struct FakePx4 {
  explicit FakePx4(const std::string& plan = kPlan, const std::array<std::uint8_t, 32>* key = nullptr)
      : craft(plan, [this](const std::vector<std::uint8_t>& b) { receive(b); }, [this](const std::string& s) { said.push_back(s); }, 1, key) {}

  double t = 0.0;
  Vec3 p{0.0, 0.0, -20.0}, v = Vec3::Zero();
  std::uint32_t mode = kPosctl;
  bool armed = true;
  int deaf = 0;  // landing orders that get lost on the way
  double every = 0.0;  // s between positions, until a request for more arrives
  int unheard = 0;     // requests for more positions that get lost on the way
  std::uint8_t type = 2;  // MAV_TYPE
  float sigma = 0.4f;
  std::int8_t battery = 90;
  std::set<std::uint32_t> silent;
  double next_position = 0.0;
  std::vector<Vec3> sent, track;
  std::set<std::uint16_t> commands;
  std::vector<std::string> said;
  mav::Parser parser;
  Companion craft;

  void receive(const std::vector<std::uint8_t>& b) {
    parser.feed(b.data(), b.size());
    while (const auto f = parser.next()) {
      if (const auto s = mav::decode<mav::SetPositionTargetLocalNed>(*f)) {
        EXPECT_EQ(s->coordinate_frame, 1);
        EXPECT_EQ(s->type_mask & 0b111111, 0b000111);  // a velocity, nothing else
        const Vec3 wanted(s->vx, s->vy, s->vz);
        EXPECT_TRUE(wanted.allFinite() && wanted.head<2>().norm() < 12.0 && std::abs(wanted.z()) < 5.0) << wanted.transpose();
        sent.push_back(wanted);
        if (mode == kOffboard) v = wanted;
      } else if (const auto c = mav::decode<mav::CommandLong>(*f)) {
        commands.insert(c->command);
        if (c->command == mav::kNavLand && deaf-- <= 0) mode = kAutoLand, v = Vec3(0.0, 0.0, 1.5);
        if (c->command == kAskForMessage && c->param1 == float(mav::LocalPositionNed::kId) && unheard-- <= 0) every = 0.0;
      }
    }
  }
  template <class M>
  bool tell(M m, std::uint8_t component = 1) {
    mav::Writer w;
    m.fields(w);
    return silent.count(M::kId) == 0 && craft.take({0, 1, component, M::kId, w.out, {}}, t);
  }
  void tick(double dt = 0.05) {
    t += dt;
    p += v * dt;
    p.z() = std::min(0.0, p.z());
    if (p.z() >= 0.0 && mode == kAutoLand) armed = false;
    track.push_back(p);
    mav::Heartbeat h;
    h.custom_mode = mode, h.type = type, h.autopilot = 12, h.base_mode = armed ? 128 : 0;
    tell(h);
    mav::LocalPositionNed l;
    l.x = static_cast<float>(p.x()), l.y = static_cast<float>(p.y()), l.z = static_cast<float>(p.z());
    l.vx = static_cast<float>(v.x()), l.vy = static_cast<float>(v.y()), l.vz = static_cast<float>(v.z());
    if (t >= next_position) tell(l), next_position = t + every;
    mav::SysStatus s;
    s.battery_remaining = battery;
    tell(s);
    mav::GpsRawInt g;
    g.fix_type = 3;
    tell(g);
    mav::EstimatorStatus e;
    e.pos_horiz_accuracy = sigma;
    tell(e);
  }
  // False once the companion says the flight is over.
  bool fly(double seconds) {
    for (const double end = t + seconds; t < end - 1e-9;) {
      tick();
      if (!craft.step(t)) return false;
    }
    return true;
  }
  // A person takes over, flies at `velocity` for a while, stops and hands back.
  void personFlies(const Vec3& velocity, double seconds) {
    mode = kPosctl, v = velocity;
    fly(seconds);
    v = Vec3::Zero();
    mode = kOffboard;
  }
  bool heard(const std::string& words) const {
    return std::any_of(said.begin(), said.end(), [&](const std::string& s) { return s.find(words) != std::string::npos; });
  }
  bool complains(const std::string& words) const {
    const auto wrong = craft.checks(t);
    return std::any_of(wrong.begin(), wrong.end(), [&](const std::string& s) { return s.find(words) != std::string::npos; });
  }
  bool onlyStandsStill() const {
    return std::all_of(sent.begin(), sent.end(), [](const Vec3& w) { return w.isZero(); });
  }
  double closest(double north, double east) const {
    double least = 1e9;
    for (const Vec3& at : track) least = std::min(least, std::hypot(at.x() - north, at.y() - east));
    return least;
  }
};

}  // namespace

TEST(Companion, WaitsForThePilotFliesThePlanAndLands) {
  FakePx4 px4;
  px4.fly(0.5);
  EXPECT_EQ(px4.craft.missing(px4.t), "");
  EXPECT_TRUE(px4.craft.checks(px4.t).empty());
  EXPECT_NE(px4.craft.summary(px4.t).find("6 waypoints"), std::string::npos);
  px4.fly(5.0);
  EXPECT_FALSE(px4.sent.empty());
  EXPECT_TRUE(px4.onlyStandsStill());  // before the pilot hands over
  px4.mode = kOffboard;
  EXPECT_FALSE(px4.fly(240.0));
  EXPECT_TRUE(px4.craft.done() && !px4.armed);
  EXPECT_NE(px4.said.back().find("the plan is complete"), std::string::npos);
  EXPECT_LT(px4.p.head<2>().norm(), 1.5);  // it stopped over the pad before ordering the landing
  // It asked for telemetry and a landing. It never armed, took off or changed mode.
  EXPECT_EQ(px4.commands, (std::set<std::uint16_t>{kAskForMessage, mav::kNavLand}));
}

TEST(Companion, RoutesRoundAClosedArea) {
  FakePx4 px4(kPlan + "no_fly_zones = 80 0 12\n");
  px4.mode = kOffboard;
  EXPECT_FALSE(px4.fly(300.0));
  EXPECT_NE(px4.said.back().find("the plan is complete"), std::string::npos);
  EXPECT_GT(std::max_element(px4.track.begin(), px4.track.end(), [](const Vec3& a, const Vec3& b) { return a.x() < b.x(); })->x(), 120.0);
  EXPECT_GT(px4.closest(80.0, 0.0), 12.0);
}

TEST(Companion, ThePilotTakesOverAtAnyTime) {
  FakePx4 px4;
  px4.fly(0.5);
  px4.mode = kOffboard;
  px4.fly(15.0);
  EXPECT_TRUE(std::any_of(px4.sent.begin(), px4.sent.end(), [](const Vec3& w) { return w.head<2>().norm() > 4.0; }));
  px4.mode = kPosctl;
  px4.v = Vec3::Zero();
  px4.sent.clear();
  px4.commands.clear();
  px4.fly(20.0);
  EXPECT_TRUE(px4.onlyStandsStill());
  EXPECT_TRUE(px4.commands.empty());
  EXPECT_TRUE(px4.heard("The pilot has control"));
  px4.mode = kOffboard;
  EXPECT_FALSE(px4.fly(240.0));  // and carries on when handed back
  EXPECT_NE(px4.said.back().find("complete"), std::string::npos);
}

TEST(Companion, OrdersTheLandingAgainWhenTheOrderIsLost) {
  FakePx4 px4;
  px4.deaf = 2;
  px4.mode = kOffboard;
  EXPECT_FALSE(px4.fly(240.0));
  EXPECT_TRUE(px4.heard("ordering it again"));
  EXPECT_NE(px4.said.back().find("the plan is complete"), std::string::npos);
  EXPECT_LT(px4.p.head<2>().norm(), 1.5);
}

TEST(Companion, DoesNotOrderALandingAPersonHasInterrupted) {
  FakePx4 px4;
  px4.mode = kOffboard;
  while (px4.mode != kAutoLand) ASSERT_TRUE(px4.fly(0.05) && px4.t < 240.0);
  px4.commands.clear();
  px4.mode = kPosctl, px4.v = Vec3::Zero();
  px4.fly(20.0);
  EXPECT_TRUE(px4.commands.empty());
  EXPECT_LT(px4.p.z(), -5.0);
}

TEST(Companion, LandsOnThePadHoweverFarItWasMovedDuringTheLanding) {
  // Taken over while it settles over the pad, and once the autopilot is already landing; near, and past what it can
  // cover while it settles, with a closed area in between.
  for (const bool ordered : {false, true}) {
    for (const double away : {60.0, 200.0}) {
      FakePx4 px4(kPlan + "no_fly_zones = 0 -45 10\n");
      px4.mode = kOffboard;
      while (ordered ? px4.mode != kAutoLand : !px4.heard("survey_complete") || px4.p.head<2>().norm() > 3.0) ASSERT_TRUE(px4.fly(0.05) && px4.t < 240.0);
      px4.personFlies(Vec3(0.0, -10.0, 0.0), away / 10.0);
      ASSERT_LT(px4.p.y(), 10.0 - away);
      px4.track.clear();
      EXPECT_FALSE(px4.fly(240.0));
      EXPECT_LT(px4.p.head<2>().norm(), 1.5) << ordered << ' ' << away;
      EXPECT_GT(px4.closest(0.0, -45.0), 10.0);
      EXPECT_NE(px4.said.back().find("the plan is complete"), std::string::npos);
    }
  }
}

TEST(Companion, GoesBackToTheLastWaypointToLandThere) {
  FakePx4 px4("waypoints = 60 0 25, 60 40 25\nmission_end = land\naltitude = 25\nfence_radius = 400\n");
  px4.mode = kOffboard;
  while (px4.mode != kAutoLand) ASSERT_TRUE(px4.fly(0.05) && px4.t < 240.0);
  px4.personFlies(Vec3(-10.0, 0.0, 0.0), 5.0);
  EXPECT_FALSE(px4.fly(120.0));
  EXPECT_LT((px4.p.head<2>() - Vec2(60.0, 40.0)).norm(), 6.0);
}

TEST(Companion, HandedBackDuringTheLastLandingItStillComesHomeOnALowBattery) {
  // The plan ends 600 m out. A person brings the aircraft nearly home, with too little left to fly out again.
  FakePx4 px4("waypoints = 600 0 25\nmission_end = land\naltitude = 25\nfence_radius = 800\n");
  px4.mode = kOffboard;
  while (px4.mode != kAutoLand) ASSERT_TRUE(px4.fly(0.05) && px4.t < 240.0);
  px4.personFlies(Vec3(-10.0, 0.0, 0.0), 58.0);
  ASSERT_LT(px4.p.head<2>().norm(), 30.0);
  px4.battery = 14;
  px4.track.clear();
  EXPECT_FALSE(px4.fly(240.0));
  EXPECT_LT(px4.p.head<2>().norm(), 5.0);
  EXPECT_LT(std::max_element(px4.track.begin(), px4.track.end(), [](const Vec3& a, const Vec3& b) { return a.x() < b.x(); })->x(), 100.0);
}

TEST(Companion, HandedBackItFliesEveryWaypointThatIsLeft) {
  // A minimum-snap trajectory runs on a clock, which must not run on in a person's hands.
  for (const char* trajectory : {"waypoints", "minsnap", "flythrough"}) {
    FakePx4 px4(kPlan + "trajectory = " + trajectory + '\n');
    px4.mode = kOffboard;
    px4.fly(14.0);
    px4.personFlies(Vec3::Zero(), 60.0);
    px4.track.clear();
    EXPECT_FALSE(px4.fly(300.0));
    EXPECT_NE(px4.said.back().find("the plan is complete"), std::string::npos);
    for (const Vec2& w : {Vec2(130, -30), Vec2(130, 0), Vec2(30, 0), Vec2(30, 30), Vec2(130, 30)}) EXPECT_LT(px4.closest(w.x(), w.y()), 4.5) << trajectory << ' ' << w.transpose();
  }
}

TEST(Companion, HandedBackBehindAClosedAreaItFindsANewWayRound) {
  FakePx4 px4("waypoints = 100 0 25, 140 0 25\naltitude = 25\ncruise_speed = 8\nfence_radius = 400\nno_fly_zones = 50 0 15\n");
  px4.mode = kOffboard;
  while (px4.p.x() < 85.0) ASSERT_TRUE(px4.fly(0.05) && px4.t < 60.0);
  px4.mode = kPosctl;
  px4.p = Vec3(20.0, 0.0, -25.0);
  px4.personFlies(Vec3::Zero(), 5.0);
  px4.track.clear();
  EXPECT_FALSE(px4.fly(240.0));
  EXPECT_NE(px4.said.back().find("the plan is complete"), std::string::npos);
  EXPECT_GT(px4.closest(50.0, 0.0), 15.0);
}

TEST(Companion, HandedBackCloseToAClosedAreaItLeavesAndCarriesOn) {
  // 1 to 13 m from the edge, on every side. With a building on the map, however far away, routes are planned in 3-D.
  for (const double out : {11.0, 14.0, 17.0, 20.0, 23.0, -11.0, -17.0, -23.0}) {
    const std::string map = out < 0.0 ? "buildings = 0 20 4  300 300  320 300  320 320  300 320\n" : "";
    for (double around = 0.0; around < 2.0 * kPi; around += 0.5) {
      FakePx4 px4(kPlan + "no_fly_zones = 0 -45 10\n" + map);
      px4.mode = kOffboard;
      px4.fly(20.0);
      px4.mode = kPosctl;
      px4.p = Vec3(out * std::cos(around), -45.0 + out * std::sin(around), -25.0);
      px4.personFlies(Vec3::Zero(), 3.0);
      px4.track.clear();
      EXPECT_FALSE(px4.fly(240.0)) << out << ' ' << around;
      EXPECT_NE(px4.said.back().find("the plan is complete"), std::string::npos) << out << ' ' << around;
      EXPECT_GT(px4.closest(0.0, -45.0), 10.0) << out << ' ' << around;
    }
  }
}

TEST(Companion, APersonsTimeIsNotTheSafetyMonitorsTime) {
  FakePx4 px4(kPlan + "no_fly_zones = 80 0 12\n");
  px4.mode = kOffboard;
  px4.fly(4.0);
  px4.mode = kPosctl;
  px4.fly(1.0);
  // Handed over heading straight at the closed area, and taken back while the monitor brakes.
  px4.p = Vec3(58.0, 0.0, -25.0), px4.v = Vec3(7.0, 0.0, 0.0);
  px4.mode = kOffboard;
  while (px4.v.x() > 6.0) ASSERT_TRUE(px4.fly(0.05) && px4.t < 30.0);
  px4.personFlies(Vec3(-2.0, 0.0, 0.0), 20.0);
  EXPECT_FALSE(px4.fly(240.0));
  EXPECT_FALSE(px4.heard("safety_blocked"));
  EXPECT_NE(px4.said.back().find("the plan is complete"), std::string::npos);
}

TEST(Companion, AClosedAreaOpensAndClosesOnTimeWhileAPersonFlies) {
  // Closed from 40 s after the start. The person holds it until 50 s.
  FakePx4 px4("waypoints = 100 0 25\naltitude = 25\ncruise_speed = 8\nfence_radius = 400\nno_fly_zones = 50 0 15 @40\n");
  px4.mode = kOffboard;
  px4.fly(5.0);
  px4.personFlies(Vec3::Zero(), 45.0);
  px4.track.clear();
  EXPECT_FALSE(px4.fly(240.0));
  EXPECT_GT(px4.closest(50.0, 0.0), 15.0);
}

TEST(Companion, GoesQuietWhenTheAircraftStopsReporting) {
  const std::pair<std::uint32_t, std::string> cases[] = {{mav::LocalPositionNed::kId, "position"}, {mav::SysStatus::kId, "battery level"},
                                                         {mav::EstimatorStatus::kId, "position accuracy"}, {mav::Heartbeat::kId, "heartbeat"}};
  for (const auto& [message, what] : cases) {
    FakePx4 px4;
    px4.mode = kOffboard;
    px4.fly(12.0);
    px4.silent.insert(message);
    px4.fly(6.0);
    px4.sent.clear();
    px4.fly(5.0);
    EXPECT_TRUE(px4.sent.empty()) << what;
    EXPECT_TRUE(px4.heard("No " + what + " ")) << what;
  }
}

TEST(Companion, AsksAgainForTelemetryThatDoesNotCome) {
  FakePx4 px4;
  px4.fly(0.5);
  px4.commands.clear();
  px4.craft.heartbeat(px4.t);
  EXPECT_TRUE(px4.commands.empty());
  px4.silent.insert(mav::SysStatus::kId);
  px4.fly(6.0);
  px4.craft.heartbeat(px4.t);
  EXPECT_EQ(px4.commands, std::set<std::uint16_t>{kAskForMessage});
}

TEST(Companion, AsksAgainForPositionsThatComeTooSlowly) {
  // Once a second is no use for flying, and says that the request for 30 was lost.
  FakePx4 px4;
  px4.every = 1.0, px4.unheard = 2;
  px4.mode = kOffboard;
  EXPECT_FALSE(px4.fly(240.0));
  EXPECT_LE(std::count_if(px4.said.begin(), px4.said.end(), [](const std::string& s) { return s.find("going quiet") != std::string::npos; }), 2);
  EXPECT_NE(px4.said.back().find("the plan is complete"), std::string::npos);
}

TEST(Companion, FliesOnlyRotorcraft) {
  for (const auto& [type, flies] : {std::pair{1, false}, {2, true}, {10, false}, {13, true}, {14, true}, {22, false}}) {
    FakePx4 px4;
    px4.type = static_cast<std::uint8_t>(type);
    px4.fly(0.5);
    EXPECT_EQ(px4.craft.checks(px4.t).empty(), flies) << type;
    EXPECT_EQ(px4.complains("not a rotorcraft"), !flies) << type;
  }
}

TEST(Companion, DoesNotTrustAnUnknownAccuracyOrAnotherComputerAboard) {
  for (const float unknown : {std::nanf(""), 2e4f}) {
    FakePx4 px4;
    px4.sigma = unknown;
    px4.fly(0.5);
    EXPECT_TRUE(px4.complains("how good its position"));
    px4.mode = kOffboard;
    px4.sent.clear();
    px4.fly(3.0);
    EXPECT_TRUE(px4.sent.empty());
  }
  FakePx4 px4;
  px4.sigma = 12.0f;
  px4.fly(0.5);
  EXPECT_TRUE(px4.complains("only good to 12.0 m"));
  const Vec3 before = px4.craft.position();
  mav::LocalPositionNed other;
  other.x = 500.0f;
  EXPECT_FALSE(px4.tell(other, 154));
  EXPECT_EQ(px4.craft.position(), before);
}

TEST(Companion, WithASigningKeyItIgnoresUnsignedAndForgedFrames) {
  std::array<std::uint8_t, 32> key{}, wrong{};
  key.fill(7);
  FakePx4 px4(kPlan, &key);
  px4.mode = kOffboard;
  px4.fly(2.0);  // everything unsigned
  EXPECT_FALSE(px4.craft.known());
  EXPECT_TRUE(px4.sent.empty() && px4.commands.empty());
  mav::Heartbeat h;
  h.type = 2, h.autopilot = 12;
  for (const auto& [used, accepted] : {std::pair{&wrong, false}, std::pair{&key, true}}) {
    mav::Signing signing;
    signing.key = *used;
    signing.timestamp = mav::signingTime();
    const auto bytes = mav::encode(h, 0, 1, 1, &signing);
    mav::Parser p;
    p.feed(bytes.data(), bytes.size());
    EXPECT_EQ(px4.craft.take(p.next().value(), px4.t), accepted);
  }
  EXPECT_TRUE(px4.craft.known());
}

TEST(Companion, ALowBatteryBringsItHome) {
  FakePx4 px4;
  px4.mode = kOffboard;
  px4.fly(20.0);
  px4.battery = 9;
  EXPECT_FALSE(px4.fly(120.0));
  EXPECT_NE(px4.said.back().find("not finished"), std::string::npos);
  EXPECT_LT(px4.p.head<2>().norm(), 5.0);
}

TEST(Companion, AnEmergencyLandsWhereItIsAndNeverCrossesAClosedAreaToGetHome) {
  // A closed area stands between the end of the first lane and home.
  FakePx4 px4(kPlan + "no_fly_zones = 60 -20 14\n");
  px4.p.z() = -25.0;
  px4.fly(0.5);
  px4.mode = kOffboard;
  while (px4.t < 60.0 && px4.p.x() <= 110.0) ASSERT_TRUE(px4.fly(0.05));
  ASSERT_GT(px4.p.x(), 110.0);
  const Vec3 at = px4.p;
  px4.track.clear();
  px4.battery = 3;  // below battery_critical: land now, here
  EXPECT_FALSE(px4.fly(90.0));
  EXPECT_LT((px4.p - at).head<2>().norm(), 12.0);
  EXPECT_GT(px4.closest(60.0, -20.0), 14.0);
  EXPECT_TRUE(px4.heard("battery_critical"));
}

TEST(Companion, APlanThatEndsInALandingLandsThere) {
  FakePx4 px4("waypoints = 60 0 25, 60 40 25\nmission_end = land\naltitude = 25\nfence_radius = 400\n");
  px4.mode = kOffboard;
  px4.fly(150.0);
  EXPECT_TRUE(px4.craft.done());
  EXPECT_LT((px4.p.head<2>() - Vec2(60.0, 40.0)).norm(), 6.0);  // a waypoint counts as reached within 4 m
}

TEST(Companion, RefusesPlansARealAircraftShouldNotFly) {
  for (const char* bad : {"safety_monitor = 0\n", "airframe = vtol\n", "agents = 3\n", "home = 0 200\n"}) EXPECT_THROW(FakePx4{kPlan + bad}, std::invalid_argument) << bad;
  FakePx4 far("survey = 30 -30 130 30\nsurvey_spacing = 30\naltitude = 25\nfence_radius = 100\n");
  far.tick();
  EXPECT_TRUE(far.complains("past the 100 m fence"));
}

TEST(Companion, OnlyThisComputerCountsAsAPrivateLink) {
  for (const char* a : {"/dev/ttyUSB0", "COM7", "udpin:127.0.0.1:14540", "udp:127.8.1.2:14550", "tcp:LocalHost:5760", "udpout:127.0.0.1:14550"})
    EXPECT_TRUE(parseLinkAddress(a).local()) << a;
  for (const char* a : {"udpin:0.0.0.0:14540", "udpout:10.127.0.1:14550", "tcp:localhost.example.com:5760", "udp:127.0.0.1.example.com:14550", "udpin:127.1:14550"})
    EXPECT_FALSE(parseLinkAddress(a).local()) << a;
  for (const char* a : {"", "192.168.1.127:14550", "mcast:", "udpbcast:127.0.0.1:14550", "wsserver:127.0.0.1:80", "udpin:14550", "udpin::14550", "tcp:localhost:99999", "tcp:localhost:"})
    EXPECT_THROW(parseLinkAddress(a), std::invalid_argument) << a;
}
