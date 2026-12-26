#include <gtest/gtest.h>
#include "kestrel/trainer.hpp"

using namespace kestrel;

TEST(Trainer, X8LoadsFromFlightTestProfile) {
  TrainerSpec spec;
  spec.profile = "skywalker_x8";
  Trainer plane(spec);
  // Løw-Hansen et al. (2026), clean trim in Table 13, evaluated at sea level.
  constexpr double rad = kPi / 180, alpha = 1.26 * rad;
  plane.reset({0, 0, -100, 18, 0, 0, 0, alpha});
  const auto trim = plane.loads({508.0 / 800, 0, .14 / 15});
  const double qs = .5 * 1.225 * 18 * 18 * .75;
  EXPECT_NEAR(trim.lift / qs, .1523 + 4.3993 * alpha - .5011 * .14 * rad, 1e-10);
  EXPECT_NEAR(trim.thrust, 6.3, .15);
  EXPECT_NEAR(trim.drag, trim.thrust, .15);
  EXPECT_FALSE(trim.table_limited);
  EXPECT_GT(plane.loads({0, .15}).angular.x(), plane.loads({}).angular.x());
  EXPECT_GT(plane.loads({0, 0, .15}).angular.y(), plane.loads({}).angular.y());
  EXPECT_EQ(plane.loads({}).thrust, 0.0);
  EXPECT_THROW(plane.loads({0, 0, 0, .1}), std::invalid_argument);
  EXPECT_THROW(plane.loads({0, 0, 0, 0, .1}), std::invalid_argument);

  // Sideslip and differential elevon deflection at off-grid angles.
  const double beta = 3.17 * rad;
  plane.reset({0, 0, -100, 18 * std::cos(beta), 18 * std::sin(beta)});
  EXPECT_NEAR(plane.loads({0, .23}).side / qs, -.0085 - .27 * beta + .0832 * .23 * 15 * rad, 1e-10);
  plane.reset({0, 0, -100, 18, 0, 0, 0, -15 * rad});
  EXPECT_TRUE(plane.loads({}).table_limited);
  EXPECT_TRUE(std::isfinite(plane.loads({}).lift));
}

TEST(Trainer, LiftSurfacesStallAndAssistance) {
  Trainer a;
  a.reset({0, 0, -50, 20});
  EXPECT_GT(a.loads({}).lift, 0);
  EXPECT_LT(a.loads({}).acceleration.x(), 0);
  EXPECT_GT(a.loads({0, 1}).angular.x(), 0);
  EXPECT_GT(a.loads({0, 0, 1}).angular.y(), 0);
  EXPECT_GT(a.loads({0, 0, 0, 1}).angular.z(), 0);
  EXPECT_GT(a.loads({0, 0, 0, 0, 1}).lift, a.loads({}).lift);
  a.reset({0, 0, -50, 20, 2, 0, 0, 0.31});
  EXPECT_TRUE(a.loads({}).stalled);
  EXPECT_GT(a.loads({}).beta, 0);
  EXPECT_THROW(a.advance({0,0,0,0,0,0,1}, 0.1), std::invalid_argument);
  TrainerSpec spec;
  spec.lift_rotors = true;
  Trainer hybrid(spec);
  hybrid.reset({0,0,-50});
  hybrid.advance({0,0,0,0,0,0,8*kGravity/125}, 1);
  EXPECT_NEAR(hybrid.state()[2], -50, 1e-6);
}

TEST(Trainer, BrakingRolloutAndHardLanding) {
  auto land = [](double friction) {
    TrainerSpec spec;
    spec.friction = friction;
    Trainer plane(spec);
    plane.reset({0,0,-0.32,10,0,0.3});
    plane.advance({0,0,0,0,0,1}, 9);
    EXPECT_GE(plane.landing().touchdowns, 1);
    EXPECT_GT(plane.landing().rollout, 0);
    return plane.landing().rollout;
  };
  EXPECT_GT(land(0.2), land(0.55));
  Trainer plane;
  plane.reset({0,0,-0.5,0,0,3});
  plane.advance({}, 1);
  EXPECT_TRUE(plane.landing().hard);
  EXPECT_GT(plane.landing().peak_load, 2);
}
