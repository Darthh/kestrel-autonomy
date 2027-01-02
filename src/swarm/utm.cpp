#include "kestrel/utm.hpp"

#include <algorithm>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <map>
#include <sstream>
#include <stdexcept>

namespace kestrel {
namespace {

constexpr double kEarthRadius = 6378137.0;  // m, WGS-84 equatorial
constexpr double kDeg = kPi / 180.0;

std::vector<std::string> splitCsv(std::string line) {
  line.erase(line.find_last_not_of("\r\n") + 1);
  std::vector<std::string> out;
  std::stringstream ss(line);
  std::string cell;
  while (std::getline(ss, cell, ',')) {
    cell.erase(0, cell.find_first_not_of(" \t"));
    cell.erase(cell.find_last_not_of(" \t") + 1);
    out.push_back(cell);
  }
  if (!line.empty() && line.back() == ',') out.emplace_back();  // getline drops an empty last field
  return out;
}

double roundTo(double x, double step) { return std::round(x / step) * step; }

// Interval of tau in [0, len] where |d0 + dv tau| < r (horizontal); empty: lo > hi.
std::pair<double, double> horizontalWindow(const Vec2& d0, const Vec2& dv, double r, double len) {
  const double a = dv.squaredNorm(), b = 2.0 * d0.dot(dv), c = d0.squaredNorm() - r * r;
  if (a < 1e-12) return c < 0.0 ? std::make_pair(0.0, len) : std::make_pair(1.0, 0.0);
  const double disc = b * b - 4.0 * a * c;
  if (disc <= 0.0) return {1.0, 0.0};
  const double root = std::sqrt(disc);
  return {std::max(0.0, (-b - root) / (2.0 * a)), std::min(len, (-b + root) / (2.0 * a))};
}

std::pair<double, double> verticalWindow(double dz0, double dvz, double h, double len) {
  if (std::abs(dvz) < 1e-12) return std::abs(dz0) < h ? std::make_pair(0.0, len) : std::make_pair(1.0, 0.0);
  const double t1 = (-h - dz0) / dvz, t2 = (h - dz0) / dvz;
  return {std::max(0.0, std::min(t1, t2)), std::min(len, std::max(t1, t2))};
}

Intent::Point at(const Intent::Point& a, const Intent::Point& b, double t) {
  const double f = b.t > a.t ? (t - a.t) / (b.t - a.t) : 0.0;
  return {t, a.p + (b.p - a.p) * f};
}

Intent shifted(const Intent& in, double dt) {
  Intent out = in;
  for (auto& q : out.path) q.t += dt;
  return out;
}

}  // namespace

Vec3 GeoOrigin::toNed(double lat_deg, double lon_deg, double alt_msl) const {
  return {(lat_deg - lat) * kDeg * kEarthRadius, (lon_deg - lon) * kDeg * kEarthRadius * std::cos(lat * kDeg),
          -(alt_msl - alt)};
}

std::array<double, 3> GeoOrigin::toGeo(const Vec3& ned) const {
  return {lat + ned.x() / kEarthRadius / kDeg, lon + ned.y() / (kEarthRadius * std::cos(lat * kDeg)) / kDeg, alt - ned.z()};
}

AdsbTraffic AdsbTraffic::read(std::istream& csv, const GeoOrigin& origin) {
  std::string line;
  if (!std::getline(csv, line)) throw std::runtime_error("ADS-B traffic: empty file");
  const auto header = splitCsv(line);
  auto column = [&](const std::string& name) {
    const auto it = std::find(header.begin(), header.end(), name);
    if (it == header.end()) throw std::runtime_error("ADS-B traffic: missing column '" + name + "'");
    return static_cast<std::size_t>(it - header.begin());
  };
  const std::size_t ct = column("time"), cid = column("icao24"), clat = column("lat"), clon = column("lon"),
                    calt = column("geoaltitude"), cv = column("velocity"), chd = column("heading"), cvr = column("vertrate");
  const auto callsign = std::find(header.begin(), header.end(), "callsign");
  AdsbTraffic traffic;
  std::map<std::string, std::size_t> index;
  int row = 1;
  while (std::getline(csv, line)) {
    ++row;
    if (line.find_first_not_of(" \t\r") == std::string::npos) continue;
    const auto cells = splitCsv(line);
    if (cells.size() < header.size()) throw std::runtime_error("ADS-B traffic: row " + std::to_string(row) + " is short");
    // OpenSky leaves a field empty when it has no value; such a row is skipped.
    if (cells[clat].empty() || cells[clon].empty() || cells[calt].empty() || cells[cv].empty() || cells[chd].empty()) continue;
    Sample s;
    try {
      s.t = std::stod(cells[ct]);
      s.p = origin.toNed(std::stod(cells[clat]), std::stod(cells[clon]), std::stod(cells[calt]));
      const double speed = std::stod(cells[cv]), heading = std::stod(cells[chd]) * kDeg;
      const double climb = cells[cvr].empty() ? 0.0 : std::stod(cells[cvr]);
      s.v = Vec3(speed * std::cos(heading), speed * std::sin(heading), -climb);
      if (!std::isfinite(s.t) || !s.p.allFinite() || !s.v.allFinite()) throw std::invalid_argument("not finite");  // stod reads "nan"
    } catch (const std::logic_error&) {
      throw std::runtime_error("ADS-B traffic: row " + std::to_string(row) + " has a non-number");
    }
    auto [it, fresh] = index.emplace(cells[cid], traffic.aircraft_.size());
    if (fresh) traffic.aircraft_.push_back({cells[cid], callsign != header.end() ? cells[callsign - header.begin()] : "", {}});
    auto& samples = traffic.aircraft_[it->second].samples;
    if (!samples.empty() && s.t <= samples.back().t) throw std::runtime_error("ADS-B traffic: times of " + cells[cid] + " must increase");
    samples.push_back(s);
  }
  return traffic;
}

AdsbTraffic AdsbTraffic::load(const std::string& path, const GeoOrigin& origin) {
  std::ifstream in(path);
  if (!in) throw std::runtime_error("cannot read ADS-B traffic file '" + path + "'");
  return read(in, origin);
}

bool AdsbTraffic::state(std::size_t k, double t, Vec3& p, Vec3& v) const {
  const auto& s = aircraft_[k].samples;
  if (s.empty() || t < s.front().t || t > s.back().t) return false;
  const auto hi = std::lower_bound(s.begin(), s.end(), t, [](const Sample& a, double x) { return a.t < x; });
  if (hi == s.begin()) {
    p = hi->p;
    v = hi->v;
    return true;
  }
  const auto lo = hi - 1;
  const double f = (t - lo->t) / (hi->t - lo->t);
  p = lo->p + (hi->p - lo->p) * f;
  v = lo->v + (hi->v - lo->v) * f;
  return true;
}

void AdsbReceiver::receive(double t, const Vec3& own, const AdsbTraffic& traffic) {
  heard_.resize(traffic.aircraft().size());
  for (std::size_t k = 0; k < heard_.size(); ++k) {
    Vec3 p, v;
    if (!traffic.state(k, t, p, v) || (p - own).norm() > p_.range) continue;
    // Draw the noise whether or not the message gets through, so a drop changes nothing else.
    const bool lost = rng_.uniform() < p_.drop;
    Vec3 z = p + Vec3(rng_.normal(p_.sigma), rng_.normal(p_.sigma), 0.0);
    z.z() = roundTo(p.z(), kAltitudeStep);
    const Vec3 zv = v + rng_.normal3(kVelocitySigma);
    if (lost) {
      ++dropped_;
      continue;
    }
    ++received_;
    heard_[k] = {t, z, zv};
  }
}

std::vector<Neighbour> AdsbReceiver::neighbours(double t) const {
  std::vector<Neighbour> out;
  for (const Heard& h : heard_) {
    if (h.t < 0.0 || t - h.t > kExpiry) continue;
    const double age = t - h.t;
    out.push_back({h.p + h.v * age, h.v, std::hypot(p_.sigma, kGrowth * age), false});
  }
  return out;
}

int horizontalAccuracy(double r) {
  const double limits[] = {1.0, 3.0, 10.0, 30.0, 92.6, 185.2, 555.6, 926.0, 1852.0, 3704.0, 7408.0, 18520.0};
  for (int k = 0; k < 12; ++k) {
    if (r < limits[k]) return 12 - k;
  }
  return 0;
}

int verticalAccuracy(double r) {
  const double limits[] = {1.0, 3.0, 10.0, 25.0, 45.0, 150.0};
  for (int k = 0; k < 6; ++k) {
    if (r < limits[k]) return 6 - k;
  }
  return 0;
}

int speedAccuracy(double r) {
  const double limits[] = {0.3, 1.0, 3.0, 10.0};
  for (int k = 0; k < 4; ++k) {
    if (r < limits[k]) return 4 - k;
  }
  return 0;
}

RemoteIdMessage remoteId(double t, const std::string& uas_id, const std::string& operator_id, const GeoOrigin& origin,
                         const Vec3& home, const Vec3& pos, const Vec3& vel, double h_sigma, double v_sigma,
                         double speed_sigma, bool airborne) {
  RemoteIdMessage m;
  m.t = t;
  m.uas_id = uas_id;
  m.operator_id = operator_id;
  m.status = airborne ? 2 : 1;
  const auto geo = origin.toGeo(pos);
  m.lat = roundTo(geo[0], 1e-7);
  m.lon = roundTo(geo[1], 1e-7);
  m.geodetic_alt = roundTo(geo[2], 0.5);
  m.height = roundTo(home.z() - pos.z(), 0.5);
  const double speed = std::hypot(vel.x(), vel.y());
  m.track = (static_cast<int>(std::lround(std::atan2(vel.y(), vel.x()) / kDeg)) + 360) % 360;
  m.speed = std::min(roundTo(speed, 0.25), 254.25);
  m.vertical_speed = std::clamp(roundTo(-vel.z(), 0.5), -62.0, 62.0);
  // 95 % bounds: 2.45 sigma for a 2-D circular error, 1.96 sigma along one axis.
  m.h_accuracy = horizontalAccuracy(2.45 * h_sigma);
  m.v_accuracy = verticalAccuracy(1.96 * v_sigma);
  m.speed_accuracy = speedAccuracy(2.45 * speed_sigma);
  m.timestamp = static_cast<int>(std::fmod(std::floor(t * 10.0), 36000.0));
  const auto op = origin.toGeo(home);
  m.operator_lat = roundTo(op[0], 1e-7);
  m.operator_lon = roundTo(op[1], 1e-7);
  return m;
}

void writeRemoteIdCsv(std::ostream& o, const std::vector<RemoteIdMessage>& messages) {
  o << "t,uas_id,ua_type,status,lat,lon,geodetic_alt,height,track,speed,vertical_speed,h_accuracy,v_accuracy,"
       "speed_accuracy,timestamp,operator_lat,operator_lon,operator_id,truth_error\n";
  for (const auto& m : messages) {
    o << std::fixed << std::setprecision(1) << m.t << "," << m.uas_id << "," << m.ua_type << "," << m.status << ","
      << std::setprecision(7) << m.lat << "," << m.lon << "," << std::setprecision(1) << m.geodetic_alt << "," << m.height
      << "," << m.track << "," << std::setprecision(2) << m.speed << "," << std::setprecision(1) << m.vertical_speed << ","
      << m.h_accuracy << "," << m.v_accuracy << "," << m.speed_accuracy << "," << m.timestamp << "," << std::setprecision(7)
      << m.operator_lat << "," << m.operator_lon << "," << m.operator_id << "," << std::setprecision(2) << m.truth_error << "\n";
  }
}

double firstConflict(const Intent& a, const Intent& b) {
  const double r = a.h_margin + b.h_margin, h = a.v_margin + b.v_margin;
  double first = std::numeric_limits<double>::quiet_NaN();
  for (std::size_t i = 0; i + 1 < a.path.size(); ++i) {
    for (std::size_t j = 0; j + 1 < b.path.size(); ++j) {
      const double t0 = std::max(a.path[i].t, b.path[j].t), t1 = std::min(a.path[i + 1].t, b.path[j + 1].t);
      if (t1 < t0 || (!std::isnan(first) && t0 >= first)) continue;
      const auto pa = at(a.path[i], a.path[i + 1], t0), pb = at(b.path[j], b.path[j + 1], t0);
      const auto qa = at(a.path[i], a.path[i + 1], t1), qb = at(b.path[j], b.path[j + 1], t1);
      const double len = t1 - t0;
      const Vec3 d0 = pb.p - pa.p;
      const Vec3 dv = len > 0.0 ? Vec3(((qb.p - qa.p) - d0) / len) : Vec3::Zero();
      const auto hw = horizontalWindow(d0.head<2>(), dv.head<2>(), r, len);
      const auto vw = verticalWindow(d0.z(), dv.z(), h, len);
      const double lo = std::max(hw.first, vw.first), hi = std::min(hw.second, vw.second);
      if (lo <= hi && (std::isnan(first) || t0 + lo < first)) first = t0 + lo;
    }
  }
  return first;
}

double firstConflict(const Intent& a, const Intent& b, double time_buffer) {
  double first = std::numeric_limits<double>::quiet_NaN();
  const int steps = static_cast<int>(std::ceil(time_buffer / 5.0));
  for (int k = -steps; k <= steps; ++k) {
    const double dt = steps > 0 ? time_buffer * k / steps : 0.0;
    const double c = firstConflict(a, shifted(b, dt));
    if (!std::isnan(c) && (std::isnan(first) || c < first)) first = c;
  }
  return first;
}

std::vector<Deconfliction> deconflict(const std::vector<double>& filed_altitudes, const PlanFn& plan,
                                      const std::vector<Intent>& traffic, const DeconflictParams& p) {
  std::vector<Deconfliction> out(filed_altitudes.size());
  std::vector<Intent> approved;
  auto conflicts = [&](const Intent& mine) {
    int n = 0;
    for (const Intent& other : approved) n += std::isnan(firstConflict(other, mine, p.time_buffer)) ? 0 : 1;
    for (const Intent& other : traffic) n += std::isnan(firstConflict(other, mine, p.time_buffer)) ? 0 : 1;
    return n;
  };
  const int layers = static_cast<int>(std::floor((p.max_alt - p.min_alt) / p.layer));
  for (std::size_t i = 0; i < out.size(); ++i) {
    Deconfliction& d = out[i];
    d.altitude = filed_altitudes[i];
    const Intent filed = plan(i, d.altitude, 0.0);
    d.conflicts = conflicts(filed);
    if (d.conflicts == 0) {
      approved.push_back(filed);
      continue;
    }
    d.approved = false;
    const int delays = static_cast<int>(std::floor(p.max_delay / p.delay_step + 1e-9));
    for (int n = 0; n <= delays && !d.approved; ++n) {
      const double delay = n * p.delay_step;
      for (int k = 0; k <= 2 * layers && !d.approved; ++k) {
        const int step = (k + 1) / 2;  // 0, +1, -1, +2, -2, ... layers from the filed height
        const double alt = filed_altitudes[i] + p.layer * step * (k % 2 ? 1.0 : -1.0);
        if ((k == 0 && delay == 0.0) || alt < p.min_alt - 1e-9 || alt > p.max_alt + 1e-9) continue;
        Intent mine = plan(i, alt, delay);
        if (conflicts(mine) == 0) {
          d.delay = delay;
          d.altitude = alt;
          d.changed = true;
          d.approved = true;
          approved.push_back(std::move(mine));
        }
      }
    }
    if (!d.approved) d.altitude = filed_altitudes[i];
  }
  return out;
}

}  // namespace kestrel
