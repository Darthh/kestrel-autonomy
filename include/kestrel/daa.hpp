#pragma once

#include <optional>

#include "kestrel/math.hpp"
#include "kestrel/rng.hpp"

namespace kestrel {

// Airborne detect-and-avoid radar for a non-cooperative intruder, fixed to the airframe's
// heading: a forward sector (110 deg either side, 15 deg up and down, like a small-UAS DAA
// panel radar), errors in range, azimuth and elevation (so the error across the line of
// sight grows with range), and a detection chance that falls with range.
// shortcut: stabilised in pitch and roll and no false tracks or clutter; model a body-fixed
// antenna and a multi-target tracker if a scenario needs either.
struct RadarSpec {
  double half_azimuth = 110.0 * kPi / 180.0;   // rad either side of the nose
  double half_elevation = 15.0 * kPi / 180.0;  // rad above and below the horizon
  double range = 2000.0;                       // m at which one look detects the intruder half the time
  double range_sigma = 5.0;                    // m
  double azimuth_sigma = 0.5 * kPi / 180.0;    // rad
  double elevation_sigma = 1.0 * kPi / 180.0;  // rad
};

struct RadarDetection {
  Vec3 rel;  // measured position of the intruder relative to the drone, NED
  Mat3 cov;  // its covariance, NED
};

// Chance one look detects the intruder at `range`: Swerling 1 (a fluctuating target),
// Pd = Pfa^(1 / (1 + SNR)) with false-alarm probability 1e-6 and SNR falling as range^-4,
// scaled so Pd is 0.5 at spec.range (0.96 at half of it, 0.002 at twice it).
double radarDetectProb(const RadarSpec& spec, double range);

// One look at an intruder truly at `rel` (NED, relative to the drone) from a drone heading
// `yaw`: nothing if it is outside the field of view or missed, else a noisy measurement.
std::optional<RadarDetection> radarLook(const RadarSpec& spec, const Vec3& rel, double yaw, Rng& rng);

// Well clear from a non-cooperative intruder. Defaults are the small-UAS well clear of
// ASTM F3442/F3442M-20: 2000 ft horizontally, 250 ft vertically, no time term. DO-365's
// larger-aircraft values are 4000 ft, 450 ft and a 35 s modified tau.
struct WellClear {
  double horizontal = 609.6;  // m (DMOD and HMD threshold)
  double vertical = 76.2;     // m (ZTHR)
  double tau = 0.0;           // s, modified tau threshold (TAUMOD); 0 = none
  // s the avoidance looks ahead to stay out of the volume.
  // shortcut: one fixed lookahead, no DAIDALUS alert levels or bands; add them if a scenario grades alerting.
  double lookahead = 60.0;
};

// True while the intruder at relative position `d` and velocity `w` (intruder minus drone,
// NED) is inside the well-clear volume. DAIDALUS's definition (DO-365 Appendix C): horizontal
// distance within DMOD, or closing with modified tau (DMOD^2 - r^2) / (r . r') within TAUMOD,
// either with the horizontal miss distance at closest approach within DMOD; and the vertical
// separation within ZTHR.
bool losesWellClear(const Vec3& d, const Vec3& w, const WellClear& wc);

}  // namespace kestrel
