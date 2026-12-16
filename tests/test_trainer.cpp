#include <gtest/gtest.h>
#include "kestrel/trainer.hpp"

using namespace kestrel;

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
