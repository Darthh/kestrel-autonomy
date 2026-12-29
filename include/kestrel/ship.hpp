#pragma once

#include <array>
#include <cstdint>
#include <deque>

#include "kestrel/nav.hpp"

namespace kestrel {

// The landing deck's state, as the ship's own navigation system broadcasts it.
struct DeckState {
  double t = 0.0;
  Vec2 position = Vec2::Zero();  // north, east of the landing spot
  Vec2 velocity = Vec2::Zero();
  double heave = 0.0;            // m, up
  double heave_rate = 0.0;       // m/s, up
  double roll = 0.0, pitch = 0.0;  // rad
};

// A ship steaming at constant speed and heading, its deck heaving, rolling and pitching in a
// seaway. Each motion is a sum of 24 waves with random frequencies across a band (periods of
// 6 to 14 s) and random phases, so quiet spells come and go irregularly, as on a real ship.
// Amplitudes grow with the sea state (0 to 6).
class Ship {
 public:
  Ship(const Vec2& start, double speed, double heading_deg, double sea_state, std::uint64_t seed,
       double turn_rate_deg_s = 0.0);
  DeckState at(double t) const;

 private:
  struct Wave {
    double omega = 0.0, phase = 0.0, amp = 0.0;
  };
  static constexpr int kWaves = 24;
  Vec2 start_, velocity_;
  double speed_ = 0.0, heading_rad_ = 0.0, turn_rate_rad_s_ = 0.0;
  std::array<Wave, kWaves> heave_{}, roll_{}, pitch_{};
};

// Predicts deck motion a few seconds ahead from what the ship has broadcast: an autoregressive
// model per motion (roll, pitch, heave rate), fitted by least squares to the last two minutes
// sampled every half second, then run forward. The vehicle starts its final descent only when
// the whole descent fits in a predicted quiet spell, and waves off if the deck moves more than
// predicted on the way down.
class DeckPredictor {
 public:
  void add(const DeckState& s);
  bool ready() const;  // enough history to predict from
  struct Motion {
    double roll = 0.0, pitch = 0.0, heave_rate = 0.0;  // largest magnitudes
  };
  Motion worstAhead(double t, double horizon) const;

 private:
  static constexpr int kOrder = 16;
  using Coeffs = Eigen::Matrix<double, kOrder, 1>;
  struct Sample {
    double t, roll, pitch, heave_rate;
  };
  std::deque<Sample> history_;  // every kStep seconds
};

}  // namespace kestrel
