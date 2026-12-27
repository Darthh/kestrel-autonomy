#include <gtest/gtest.h>

#include <algorithm>
#include <array>
#include <cmath>
#include <functional>
#include <memory>
#include <string>

#include "kestrel/math.hpp"
#include "kestrel/patrol.hpp"

using namespace kestrel;
using namespace kestrel::patrol;

namespace {

constexpr double kStep = 0.1;

void run(Patrol& p, double seconds, const std::function<bool()>& until = [] { return false; }) {
  for (int k = 0; k < seconds / kStep && !until(); ++k) p.step(kStep);
}
std::unique_ptr<Patrol> airborne(std::uint32_t seed) {
  auto p = std::make_unique<Patrol>(seed);
  run(*p, 5);
  p->launch();
  run(*p, 40, [&] { return p->phase == Phase::Flying; });
  return p;
}
Vessel& find(Patrol& p, Kind kind) {
  return *std::find_if(p.vessels.begin(), p.vessels.end(), [kind](const Vessel& v) { return v.kind == kind; });
}
void fly(Patrol& p, double x, double y, double z) {
  p.drone.x = x;
  p.drone.y = y;
  p.drone.z = p.drone.want_z = z;
}
bool heard(const Patrol& p, const std::string& text) {
  return std::any_of(p.radio.begin(), p.radio.end(), [&](const Line& l) { return l.text.find(text) != std::string::npos; });
}
long held(const Patrol& p) {
  return std::count_if(p.vessels.begin(), p.vessels.end(), [](const Vessel& v) { return v.held.has_value(); });
}

// Every five seconds: fly to what sends no AIS, look at it, tell the cutter, then keep the camera on the one a boat is after.
void play(Patrol& p) {
  Track *open = nullptr, *dark = nullptr, *hunted = nullptr, *lost = nullptr;
  int smugglers = 0;
  for (Track& k : p.tracks) {
    if (k.vessel->type().smuggler) ++smugglers;
    if (k.status == Status::Unknown && k.known >= 1 && !open) open = &k;
    if (k.status == Status::Unknown && k.known < 1 && k.vessel->name.empty() && (!dark || apart(k, p.drone) < apart(*dark, p.drone))) dark = &k;
    if (k.status != Status::Suspect) continue;
    if (!hunted) hunted = &k;
    if (!lost && p.t - k.seen > 20 && p.visible(*k.vessel)) lost = &k;
  }
  if (open) p.alert(open->vessel->type().smuggler ? Alert::Suspect : Alert::Harmless, open);
  Track* far = dark ? dark : smugglers == 2 ? hunted : nullptr;
  Track* next = lost ? lost : dark ? dark : hunted;
  if (next && p.camera.lock != next) p.lock(next);
  if (far) p.selected = far;
  if (far && p.drone.autopilot != Auto::Orbit) p.steer(Auto::Orbit);
  else if (!far && p.drone.autopilot != Auto::Search) p.search(true);
  for (Track& k : p.tracks) {
    if (k.status != Status::Suspect || !k.vessel->alarmed || k.reported) continue;
    p.alert(Alert::Running, &k);
    p.alert(Alert::Helicopter, &k);
  }
}

}  // namespace

TEST(Patrol, RisesOffTheMovingDeckAndIsOnTheWingWithinHalfAMinute) {
  Patrol p(3);
  run(p, 20);
  EXPECT_EQ(p.phase, Phase::Deck);
  EXPECT_LT(apart(p.drone, p.deck()), 0.01);
  EXPECT_EQ(p.drone.pitch, kPi / 2);
  EXPECT_GT(p.cutter.x, 100);
  p.launch();
  run(p, 10);
  EXPECT_GT(p.drone.z, 20);
  EXPECT_GT(p.drone.pitch, 1.5) << "still upright";
  run(p, 20);
  EXPECT_EQ(p.phase, Phase::Flying);
  EXPECT_NEAR(p.drone.speed, kCruise, 1);
  EXPECT_LT(p.drone.pitch, 0.25);
  run(p, 180);
  EXPECT_NEAR(p.drone.z, 600, 5);
}

TEST(Patrol, CanBeWonWithTheToolsOnTheScreen) {
  for (const std::uint32_t seed : {1u, 2u, 3u, 4u, 5u, 6u, 7u, 8u, 21u, 77u, 1234u, 99999u}) {
    const auto p = airborne(seed);
    p->search(true);
    p->camera.infrared = true;
    p->camera.width = 0.03;
    for (int k = 0; k < 3 * 36000 && p->phase != Phase::Over; ++k) {
      p->step(kStep);
      if (k % 50 == 0) play(*p);
    }
    EXPECT_EQ(p->phase, Phase::Over) << "patrol " << seed;
    EXPECT_EQ(held(*p), 2) << "patrol " << seed << ": " << p->radio.back().text;
    EXPECT_EQ(p->tally.innocent, 0);
    EXPECT_LT(p->t, 2.5 * 3600);
    const auto rows = p->score();
    ASSERT_EQ(rows.size(), 7u);
    EXPECT_EQ(rows[0].label, "Smuggling boats stopped: 2 of 2");
    EXPECT_EQ(rows[0].points, 600);
    p->goOn();
    EXPECT_EQ(p->phase, Phase::Flying);
    run(*p, 30);
    EXPECT_EQ(p->phase, Phase::Flying) << "the night goes on after the debrief";
  }
}

TEST(Patrol, ASuspectReportedWhileBothBoatsAreOutGetsTheFirstThatIsFree) {
  const auto p = airborne(5);
  p->camera.infrared = true;
  const auto report = [&](Kind kind) {
    Vessel& v = find(*p, kind);
    fly(*p, v.x + 1500, v.y, 900);
    run(*p, 60, [&] { return p->trackOf(v) != nullptr; });
    p->alert(Alert::Suspect, p->trackOf(v));
    return p->trackOf(v);
  };
  Track *liner = report(Kind::Longliner), *panga = report(Kind::Panga), *skiff = report(Kind::Skiff);
  ASSERT_TRUE(liner && panga && skiff);
  const auto sent = [&] { return std::any_of(p->units.begin(), p->units.end(), [&](const Unit& u) { return u.goal == skiff; }); };
  p->alert(Alert::Helicopter, liner);
  EXPECT_FALSE(sent());
  p->lock(skiff);
  p->steer(Auto::Orbit);
  run(*p, 5400, sent);
  EXPECT_TRUE(sent());
  run(*p, 5400, [&] { return p->tally.innocent == 2; });
  run(*p, 600);
  EXPECT_EQ(p->tally.innocent, 2) << "each innocent boat counts once, though the helicopter and a boat went to one of them";
  EXPECT_EQ(liner->status, Status::Cleared);
  EXPECT_EQ(panga->status, Status::Cleared);
}

TEST(Patrol, ABoardingEndsWhenTheHelicopterStopsTheSkiff) {
  const auto p = airborne(3);
  Vessel& v = find(*p, Kind::Skiff);
  Track& track = p->fix(v, "Test");
  track.status = Status::Suspect;
  Unit& boat = p->units[0];
  boat.x = v.x;
  boat.y = v.y;
  boat.state = UnitState::Alongside;
  boat.goal = &track;
  run(*p, 30);
  EXPECT_GT(v.speed, 8);
  EXPECT_FALSE(v.held) << "it still runs";
  v.disabled = true;
  run(*p, 60);
  EXPECT_TRUE(v.held);
}

TEST(Patrol, AWrongAlertCostsATrip) {
  const auto p = airborne(2);
  Vessel& fisher = find(*p, Kind::Longliner);
  p->alert(Alert::Suspect, p->trackOf(fisher));
  EXPECT_EQ(std::count_if(p->units.begin(), p->units.end(), [](const Unit& u) { return u.state == UnitState::Going; }), 1);
  run(*p, 5400, [&] { return p->tally.innocent > 0; });
  EXPECT_EQ(p->tally.innocent, 1);
  EXPECT_EQ(p->trackOf(fisher)->status, Status::Cleared);
}

TEST(Patrol, ABoatWithoutAFreshPositionAsksForAPing) {
  const auto p = airborne(4);
  p->camera.infrared = true;
  Vessel& skiff = find(*p, Kind::Skiff);
  fly(*p, skiff.x + 2000, skiff.y, 900);
  run(*p, 4);
  Track* track = p->trackOf(skiff);
  ASSERT_TRUE(track);
  p->alert(Alert::Suspect, track);
  // The drone leaves, and the skiff turns away unseen.
  fly(*p, skiff.x + 40000, skiff.y, 900);
  skiff.course = wrapPi(skiff.course + 1.5);
  const auto asked = [&] { return std::any_of(p->units.begin(), p->units.end(), [](const Unit& u) { return u.asked; }); };
  run(*p, 3600, [&] { return heard(*p, "Ping it again"); });
  EXPECT_TRUE(asked());
  EXPECT_NE(p->advice().find("cannot find " + track->id), std::string::npos);
  // Whoever is called back no longer asks for anything.
  fly(*p, skiff.x + 1500, skiff.y, 900);
  p->lock(track);
  run(*p, 1);
  const Ping* mark = p->ping();
  ASSERT_TRUE(mark);
  EXPECT_EQ(mark->label, track->id);
  run(*p, 1);
  EXPECT_FALSE(asked());
}

TEST(Patrol, CallingBackABoatThatIsLostLeavesTheAdviceWhole) {
  const auto p = airborne(4);
  Track& track = p->fix(find(*p, Kind::Skiff), "Test");
  p->alert(Alert::Suspect, &track);
  p->units[0].asked = p->units[1].asked = true;
  p->alert(Alert::Harmless, &track);
  EXPECT_EQ(p->advice().find("cannot find"), std::string::npos);
}

TEST(Patrol, InfraredFindsADarkHullAndFlyingTooLowIsHeard) {
  const auto p = airborne(5);
  Vessel& lpv = find(*p, Kind::Lpv);
  fly(*p, lpv.x + 5000, lpv.y, 900);
  EXPECT_FALSE(p->visible(lpv));
  p->camera.infrared = true;
  EXPECT_TRUE(p->visible(lpv));
  EXPECT_FALSE(p->trackOf(lpv));
  p->camera.on = true;
  p->camera.az = bearing(p->drone, lpv);
  p->camera.el = -std::atan2(900, 5000);
  p->camera.width = 0.03;
  run(*p, 4);
  const Track* track = p->trackOf(lpv);
  ASSERT_TRUE(track);
  EXPECT_EQ(track->source, "Camera");
  EXPECT_EQ(track->known, 1);
  EXPECT_FALSE(lpv.alarmed);
  fly(*p, lpv.x, lpv.y, 300);
  run(*p, 1);
  EXPECT_TRUE(lpv.alarmed);
  EXPECT_EQ(p->tally.heard, 1);
}

TEST(Patrol, LandsOnTheMovingDeckFromAnywhereAndTakesOffAgain) {
  for (const int seed : {1, 2, 3, 4, 5, 6}) {
    const auto p = airborne(static_cast<std::uint32_t>(seed));
    // Some way off, to all sides, high and low, with the cutter on another course each time.
    p->drone.heading = seed;
    p->drone.want_z = std::array{200, 600, 1500}[static_cast<std::size_t>(seed % 3)];
    p->cutter.heading = seed * 2;
    run(*p, 60 * seed);
    p->land();
    EXPECT_EQ(p->drone.autopilot, Auto::Land);
    double hardest = 0, before = p->drone.z;
    run(*p, 1500, [&] {
      if (p->phase == Phase::Landing) hardest = p->drone.z - Patrol::kStands < 0.5 ? (before - p->drone.z) / kStep : 0;
      before = p->drone.z;
      return p->phase == Phase::Deck || p->phase == Phase::Crashed;
    });
    EXPECT_EQ(p->phase, Phase::Deck) << "patrol " << seed << ": " << p->wreck.why;
    EXPECT_GT(hardest, 0);
    EXPECT_LT(hardest, 1.6) << "patrol " << seed;
    EXPECT_LT(apart(p->drone, p->deck()), 0.01);
    EXPECT_EQ(p->drone.pitch, kPi / 2);
    EXPECT_EQ(p->drone.airborne, 0);
    p->launch();
    run(*p, 40, [&] { return p->phase == Phase::Flying; });
    EXPECT_EQ(p->phase, Phase::Flying);
  }
}

TEST(Patrol, InTheSeaIsACrashAndThePatrolGoesOn) {
  const auto p = airborne(4);
  const auto down = [&](double seconds, const std::function<bool()>& until) {
    for (int k = 0; k < seconds / kStep && !until(); ++k) p->step(kStep, {0, -1, 0});
  };
  p->drone.want_z = p->drone.z = 400;
  // The key alone stops at the floor for as long as the drone is above it.
  down(20, [] { return false; });
  EXPECT_EQ(p->drone.want_z, kFloor);
  EXPECT_EQ(p->phase, Phase::Flying);
  down(200, [&] { return p->phase == Phase::Crashed; });
  EXPECT_EQ(p->wreck.why, "Lost in the water");
  const double at = p->t, boat = p->vessels[0].x;
  run(*p, 4.8);
  EXPECT_EQ(p->phase, Phase::Crashed);
  EXPECT_NE(p->vessels[0].x, boat) << "the boats sail on";
  run(*p, 0.4);
  EXPECT_EQ(p->phase, Phase::Launch);
  EXPECT_LT(p->t - at, 5.5);
  EXPECT_LT(apart(p->drone, p->deck()), 1);
  run(*p, 40);
  EXPECT_EQ(p->phase, Phase::Flying);
  // And a ship is no better.
  fly(*p, p->cutter.x, p->cutter.y, 12);
  p->step(kStep);
  EXPECT_EQ(p->wreck.why, "Hit the cutter");
}

TEST(Patrol, BoatsSteerAheadOfWhatTheyChaseAndPositionsReadAsDegreesAndMinutes) {
  Mover to;
  to.y = 10000;
  to.heading = kPi / 2;
  to.speed = 10;
  const Point at = lead({}, to, 20);
  EXPECT_NEAR(std::hypot(at.x, at.y), 20 * at.x / 10, 1);
  to.speed = 30;
  const Point fallback = lead({}, to, 20);
  EXPECT_EQ(fallback.x, 0);
  EXPECT_EQ(fallback.y, 10000);
  EXPECT_EQ(position({}), "01°31.2′N 091°02.4′W");
  EXPECT_EQ(compass(-kPi / 2), "270°");
  EXPECT_EQ(compass(2 * kPi - 0.001), "000°");
}
