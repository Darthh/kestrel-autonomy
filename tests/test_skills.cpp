#include <gtest/gtest.h>

#include <cmath>
#include <stdexcept>

#include "kestrel/autonomy_api.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/simulation.hpp"

using namespace kestrel;

namespace {

// Flies a view toward each Goto target at `speed`, as a perfect vehicle would.
api::VehicleView fly(api::Skill& skill, api::VehicleView v, double seconds, double speed, std::vector<Vec3>* path = nullptr) {
  for (double end = v.t + seconds; v.t < end; v.t += 0.1) {
    const api::Request r = skill.tick(v);
    if (r.kind == api::Request::Kind::Done) break;
    const Vec3 to = r.target - v.position;
    v.position += to.norm() > speed * 0.1 ? Vec3(to.normalized() * speed * 0.1) : to;
    if (path != nullptr) path->push_back(v.position);
  }
  return v;
}

// A plug-in written against the public interface that asks for an impossible target.
class NanSkill : public api::Skill {
 public:
  api::Request tick(const api::VehicleView&) override {
    api::Request r;
    r.kind = api::Request::Kind::Goto;
    r.target = Vec3::Constant(std::nan(""));
    r.status = "asking for NaN";
    return r;
  }
};

}  // namespace

TEST(Skills, TheRegistryChecksNamesArgumentsAndApiVersion) {
  EXPECT_THROW(api::makeSkill("no_such_skill", {}), std::invalid_argument);
  EXPECT_THROW(api::makeSkill("orbit", {1.0, 2.0}), std::invalid_argument);
  EXPECT_THROW(api::makeSkill("orbit", {0.0, 0.0, 50.0, std::nan("")}), std::invalid_argument);
  const api::Factory nan_factory = [](const std::vector<double>&) { return std::make_unique<NanSkill>(); };
  EXPECT_FALSE(api::registerSkill("orbit", nan_factory));                       // name taken
  EXPECT_FALSE(api::registerSkill("future", nan_factory, api::kVersion + 1));   // built for another API
  EXPECT_TRUE(api::registerSkill("test_nan", nan_factory));
  EXPECT_NE(api::makeSkill("test_nan", {}), nullptr);
}

TEST(Skills, ExpandingSquareGrowsAroundTheDriftingDatum) {
  auto skill = api::makeSkill("expanding_square", {100.0, 200.0, 50.0, 4.0, 0.5, 0.0});
  api::VehicleView v;
  std::vector<Vec3> corners;
  // Teleport to each requested point and record it: the pattern, with the datum drifting north.
  for (int i = 0; i < 6; ++i) {
    const api::Request r = skill->tick(v);
    if (r.kind == api::Request::Kind::Done) break;
    corners.push_back(r.target);
    v.position = r.target;
    skill->tick(v);
    v.t += 10.0;
  }
  ASSERT_EQ(corners.size(), 5u);  // datum + four legs
  EXPECT_NEAR((corners[0].head<2>() - Vec2(100.0, 200.0)).norm(), 0.0, 1e-9);
  // Legs of 1, 1, 2, 2 spacings: north, east, south, west, plus 0.5 m/s x 10 s of drift each.
  const Vec2 legs[] = {{50.0, 0.0}, {0.0, 50.0}, {-100.0, 0.0}, {0.0, -100.0}};
  for (int i = 0; i < 4; ++i) {
    const Vec2 step = (corners[static_cast<std::size_t>(i + 1)] - corners[static_cast<std::size_t>(i)]).head<2>();
    EXPECT_NEAR((step - legs[i] - Vec2(5.0, 0.0)).norm(), 0.0, 1e-9) << "leg " << i;
  }
  EXPECT_EQ(skill->tick(v).kind, api::Request::Kind::Done);
}

TEST(Skills, OrbitHoldsItsRadiusForItsTimeThenHandsBack) {
  auto skill = api::makeSkill("orbit", {300.0, 0.0, 80.0, 60.0});
  api::VehicleView v;
  v.position = Vec3(0.0, 0.0, -40.0);
  std::vector<Vec3> path;
  v = fly(*skill, v, 200.0, 10.0, &path);
  EXPECT_EQ(skill->tick(v).kind, api::Request::Kind::Done);
  EXPECT_LT(v.t, 200.0);
  double worst = 0.0;
  for (std::size_t i = path.size() / 2; i < path.size(); ++i) {
    worst = std::max(worst, std::abs((path[i].head<2>() - Vec2(300.0, 0.0)).norm() - 80.0));
  }
  EXPECT_LT(worst, 10.0);
}

TEST(Skills, ABadRequestFromAPlugInIsRefusedAndTheVehicleHolds) {
  api::registerSkill("test_nan", [](const std::vector<double>&) { return std::make_unique<NanSkill>(); });
  Config c;
  c.set("skill=test_nan");
  c.set("duration=60");
  const RunResult r = runScenario(Scenario::fromConfig(c), 1);
  bool refused = false;
  for (const Event& e : r.events) refused |= e.kind == "skill_request_refused";
  EXPECT_TRUE(refused);
  EXPECT_LT(r.final_position.head<2>().norm(), 5.0);  // held over the pad instead of flying off
}
