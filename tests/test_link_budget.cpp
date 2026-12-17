#include <gtest/gtest.h>

#include <cmath>

#include "kestrel/link_budget.hpp"
#include "kestrel/terrain.hpp"

using namespace kestrel;

TEST(LinkBudget, FreeSpacePathLoss) {
  LinkSpec spec;
  spec.exponent = 2.0;
  EXPECT_NEAR(pathLossDb(spec, 1000.0), 100.05, 0.01);  // Friis at 2.4 GHz, 1 km
  EXPECT_NEAR(noiseFloorDbm(), -98.0, 0.01);            // 10 MHz, 6 dB noise figure
}

TEST(LinkBudget, HalfDeliveryRangeIsWhereSnrMeetsTheDecodeThreshold) {
  const LinkSpec spec;
  const double r = halfDeliveryRange(spec);
  EXPECT_NEAR(linkSnrDb(spec, Vec3::Zero(), Vec3(r, 0, 0), nullptr, {}, 0.0), kSnrDecodeDb, 1e-9);
}

TEST(LinkBudget, JammerRadiusDoublesTheNoise) {
  const LinkSpec spec;
  Zone jammer;
  jammer.center = Vec2(0, 0);
  jammer.radius = 500.0;
  const Vec3 a(-200, 0, -40), b(500, 0, -40);  // receiver on the jammer's edge
  const double clear = linkSnrDb(spec, a, b, nullptr, {}, 0.0);
  EXPECT_NEAR(clear - linkSnrDb(spec, a, b, nullptr, {jammer}, 0.0), 3.01, 0.01);
  jammer.active_from = 10.0;  // not on yet
  EXPECT_DOUBLE_EQ(linkSnrDb(spec, a, b, nullptr, {jammer}, 0.0), clear);
}

TEST(LinkBudget, KnifeEdgeDiffraction) {
  const Terrain flat;
  // High above flat ground the Fresnel zone is clear; a path grazing the ground loses 6 dB.
  EXPECT_DOUBLE_EQ(diffractionLossDb(flat, Vec3(0, 0, -100), Vec3(1000, 0, -100), 0.125), 0.0);
  EXPECT_NEAR(diffractionLossDb(flat, Vec3(0, 0, 0), Vec3(1000, 0, 0), 0.125), 6.03, 0.01);
}

TEST(LinkBudget, VideoNeedsMoreSnrForMoreRate) {
  LinkSpec spec;
  spec.video_mbps = 8.0;
  EXPECT_NEAR(videoSnrDb(spec), 10.0 * std::log10(3.0), 1e-9);  // 8 Mb/s = 0.4 x 10 MHz x log2(4)
  spec.video_mbps = 12.0;
  EXPECT_GT(videoSnrDb(spec), 10.0 * std::log10(3.0));
}
