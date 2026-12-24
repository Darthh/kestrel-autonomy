#pragma once

#include <optional>
#include <vector>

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
  double lookahead = 60.0;    // s the avoidance looks ahead to stay out of it, or an alert level is raised before losing it
};

// True while the intruder at relative position `d` and velocity `w` (intruder minus drone,
// NED) is inside the well-clear volume. DAIDALUS's definition (DO-365 Appendix C): horizontal
// distance within DMOD, or closing with modified tau (DMOD^2 - r^2) / (r . r') within TAUMOD,
// either with the horizontal miss distance at closest approach within DMOD; and the vertical
// separation within ZTHR.
bool losesWellClear(const Vec3& d, const Vec3& w, const WellClear& wc);

// Graded alerts, as in RTCA DO-365 and NASA's DAIDALUS (written from their published definitions,
// not from DAIDALUS's code: Narkawicz, Munoz and Dutle, "Sensor Uncertainty Mitigation and Dynamic
// Well Clear Volumes in DAIDALUS", DASC 2018). An alerter is an ordered set of volumes, least
// severe first, each no larger and looking no further ahead than the one before: preventive (keep
// your altitude and watch), corrective (manoeuvre soon) and warning (manoeuvre now).
enum AlertLevel { kNoAlert, kPreventive, kCorrective, kWarning };
using Alerter = std::vector<WellClear>;  // [level - 1]: the volume, and as `lookahead` how early to alert

// DO-365's en-route values: 4000 ft, 450 ft (preventive 700 ft) and a 35 s modified tau, alerting 55,
// 55 and 25 s before well clear is lost (DOT/FAA/AM-21/17, Table 1; NASA/TM-2016-219366).
Alerter do365Alerter();

// The highest level whose volume the intruder is in, or enters within that level's look-ahead if
// both keep their velocities. `d` and `w` as for losesWellClear.
int alertLevel(const Vec3& d, const Vec3& w, const Alerter& alerter);

// Guidance bands: what each value of one of the drone's own controls, the others kept, would lead
// to. They split [lo, hi] in order, neighbours with different levels. A band's level is the
// highest alert any aircraft would then raise: below kCorrective it keeps well clear. If every
// value leads to corrective or worse, well clear is lost or about to be, and the values that
// regain it soonest get kRecovery instead: of those that stay out of a near mid-air collision
// (500 ft and 100 ft) with every aircraft or, if none does, of those that pass furthest off.
enum class Control { Heading, Speed, Climb };  // rad from north, horizontal m/s, m/s up
constexpr int kRecovery = -1;
struct Band {
  double lo, hi;
  int level;
};
struct Traffic {
  Vec3 d, v;  // an aircraft's position relative to the drone, and its velocity, NED
};
// `own` is the drone's velocity; its horizontal part must not be zero for Heading and Speed.
std::vector<Band> guidanceBands(Control control, double lo, double hi, const Vec3& own, const std::vector<Traffic>& traffic,
                                const Alerter& alerter);

}  // namespace kestrel
