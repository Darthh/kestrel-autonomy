#include <gtest/gtest.h>

#include "kestrel/vehicle.hpp"

using namespace kestrel;

TEST(Battery, AWarmPackGivesUpEveryPercentItIsCharged) {
  Battery b;
  for (int k = 0; k < 1000; ++k) b.step(0.10, 0.1);  // 100 s of hover
  EXPECT_NEAR(b.usable(), 90.0, 1e-9);
  EXPECT_GT(b.temperature(), 20.0);  // I^2 R heating
  EXPECT_LT(b.voltage(0.20), b.voltage(0.10));  // sags more under more load
  EXPECT_LT(b.voltage(0.10), b.voltage(0.0));
}

TEST(Battery, AColdPackLocksChargeAwayUntilItWarms) {
  BatterySpec cold;
  cold.ambient = -10.0;
  Battery b(cold);
  const double at_start = b.usable();
  EXPECT_LT(at_start, 80.0);  // less capacity, and the hover sag reaches the cut-off sooner
  for (int k = 0; k < 3000; ++k) b.step(0.10, 0.1);  // 300 s of hover heats it
  EXPECT_GT(b.temperature(), 0.0);
  EXPECT_LT(b.charge() - b.usable(), 100.0 - at_start);  // less locked away than at take-off
}
