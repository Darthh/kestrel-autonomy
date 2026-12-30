#pragma once

#include <vector>

#include "kestrel/nav.hpp"
#include "kestrel/planner.hpp"

namespace kestrel {

class Terrain;

// A radio link budget: received power from log-distance path loss and knife-edge diffraction
// over the terrain, against thermal noise plus any jammers, gives a signal-to-noise ratio (SNR).
// A packet arrives when its SNR, with log-normal fading drawn per packet, clears kSnrDecodeDb.
// Opt-in with the scenario key link_budget; without it the radio is the range-and-drop model.
struct LinkSpec {
  double tx_dbm = 20.0;      // transmit power plus both antennas' gains (100 mW, 0 dBi)
  double freq_mhz = 2400.0;
  double exponent = 2.5;     // path-loss exponent beyond 1 m: 2 in free space, more near the ground
  double fade_db = 3.0;      // per-packet fading, standard deviation
  double video_mbps = 0.0;   // downlink video rate the C2 link must carry; 0 = no video
};

constexpr double kLinkBandwidthMhz = 10.0;
constexpr double kNoiseFigureDb = 6.0;
constexpr double kSnrDecodeDb = 0.0;   // SNR at which half the packets arrive (robust low-rate modem)
constexpr double kVideoEfficiency = 0.4;  // share of the Shannon capacity a video modem achieves
constexpr double kGroundGainDb = 10.0;    // the ground station's mast antenna, over the vehicle's

double noiseFloorDbm();
double pathLossDb(const LinkSpec& spec, double distance);

// The loss over one edge, by how far it stands into the way: `v` is its height over the line of sight in units of the Fresnel zone.
double knifeEdgeLossDb(double v);

// Loss over the terrain's worst obstacle between a and b (NED, m) as a single knife edge
// (ITU-R P.526), 0 when the first Fresnel zone is clear. shortcut: one edge, no Deygout or
// vegetation; add more edges if long links over several ridges matter.
double diffractionLossDb(const Terrain& terrain, const Vec3& a, const Vec3& b, double wavelength);

// Power at `rx` from the active jammers, mW. A jammer's radius is where it raises the noise
// floor by 3 dB, so inside it a link needs a strong signal to burn through, and outside fades.
double jammingMw(const LinkSpec& spec, const Vec2& rx, const std::vector<Zone>& jammers, double t);

// Mean SNR (dB) of a link from a to b: `terrain` adds diffraction when given, `gain_db` antenna gain.
double linkSnrDb(const LinkSpec& spec, const Vec3& a, const Vec3& b, const Terrain* terrain,
                 const std::vector<Zone>& jammers, double t, double gain_db = 0.0);

// Distance at which a clear, unjammed link has SNR kSnrDecodeDb (half the packets arrive).
double halfDeliveryRange(const LinkSpec& spec);

// SNR (dB) the video downlink needs to carry spec.video_mbps.
double videoSnrDb(const LinkSpec& spec);

}  // namespace kestrel
