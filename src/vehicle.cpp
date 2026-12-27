#include "kestrel/vehicle.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>

#include "kestrel/nav.hpp"

namespace kestrel {
namespace {

constexpr double kAccelLag = 0.25;               // s
constexpr double kYawRate = 45.0 * kPi / 180.0;  // rad/s
constexpr double kHeadingSpeed = 2.0;            // m/s before yaw follows the velocity
constexpr double kWingStall = 12.0;              // m/s
constexpr double kTailsitterRate = 120.0 * kPi / 180.0;  // rad/s, fastest attitude change (transitions)
constexpr double kAxialDrag = 0.5;  // 1/s: vertical acceleration per m/s of vertical air through the rotors
constexpr double kAirLag = 0.1;          // s, low-pass on the accelerometer that tells the controller what the air does
constexpr double kTensionLag = 0.1;     // s, low-pass on the hook's load cell
constexpr double kLoadDragArea = 0.02;  // m^2, drag coefficient times frontal area of the slung load (a small parcel)

// Wing flight: nose along the velocity, lift (and so the specific force) in the body x-z
// plane, which is a coordinated turn with no sideslip.
Mat3 wingAttitude(const Vec3& velocity, const Vec3& specific_force, double yaw) {
  const Vec3 xb = velocity.norm() > 1.0 ? Vec3(velocity.normalized()) : Vec3(std::cos(yaw), std::sin(yaw), 0.0);
  const Vec3 zb = -(specific_force - specific_force.dot(xb) * xb).normalized();
  Mat3 R;
  R.col(0) = xb;
  R.col(1) = zb.cross(xb);
  R.col(2) = zb;
  return R;
}

// Body axes from the thrust direction (thrust acts along -z body) and a yaw angle.
Mat3 attitudeFrom(const Vec3& thrust, double yaw) {
  const Vec3 zb = -thrust.normalized();
  const Vec3 heading(std::cos(yaw), std::sin(yaw), 0.0);
  const Vec3 yb = zb.cross(heading).normalized();
  Mat3 R;
  R.col(0) = yb.cross(zb);
  R.col(1) = yb;
  R.col(2) = zb;
  return R;
}

// Tail-sitter hover: the nose (body x) points along the thrust, and the belly (body z) faces
// the heading, so pitching the nose down toward the heading turns hover into level flight.
Mat3 tailsitterHover(const Vec3& thrust, double yaw) {
  const Vec3 xb = thrust.normalized();
  const Vec3 heading(std::cos(yaw), std::sin(yaw), 0.0);
  Vec3 zb = heading - heading.dot(xb) * xb;
  zb = zb.norm() > 1e-6 ? Vec3(zb.normalized()) : Vec3(xb.unitOrthogonal());
  Mat3 R;
  R.col(0) = xb;
  R.col(1) = zb.cross(xb);
  R.col(2) = zb;
  return R;
}

// Turns from R0 toward R1 by at most max_angle.
Mat3 rateLimited(const Mat3& R0, const Mat3& R1, double max_angle) {
  const Vec3 step = logRot(R0.transpose() * R1);
  return step.norm() <= max_angle ? R1 : Mat3(R0 * expRot(step * (max_angle / step.norm())));
}

constexpr double kCellEmpty = 3.5, kCellFull = 4.2, kCellCutoff = 3.3;  // V, open-circuit and cut-off
constexpr double kHoverSag = 0.08;     // V per cell at hover load and 25 C
constexpr double kHoverHeating = 0.02;  // C/s at hover load and 25 C: about 12 C above the air when settled
constexpr double kPackCooling = 600.0;  // s, time constant toward the air

}  // namespace

double Battery::resistanceScale() const { return std::exp((25.0 - temp_) / 30.0); }  // x3.2 at -10 C

double Battery::current(double load) const { return spec_.drain_hover > 0.0 ? load / spec_.drain_hover : 0.0; }

double Battery::voltage(double load) const {
  const double ocv = kCellEmpty + (kCellFull - kCellEmpty) * std::clamp(charge_ / 100.0, 0.0, 1.0);
  return ocv - kHoverSag * resistanceScale() * current(load);
}

void Battery::step(double load, double dt) {
  charge_ = std::max(0.0, charge_ - load * dt);
  const double i = current(load);
  temp_ += (kHoverHeating * i * i * resistanceScale() - (temp_ - spec_.ambient) / kPackCooling) * dt;
}

double Battery::usable() const {
  const double capacity = 1.0 - 0.008 * std::max(0.0, 15.0 - temp_) - 0.01 * std::max(0.0, temp_ - 50.0);
  // The charge at which the voltage at hover load reaches the cut-off.
  const double sag = kHoverSag * resistanceScale();
  const double cutoff = std::clamp((kCellCutoff + sag - kCellEmpty) / (kCellFull - kCellEmpty), 0.0, 1.0);
  return std::max(0.0, charge_ - 100.0 * (1.0 - capacity) - 100.0 * cutoff);
}

void Vehicle::setTailsitter(bool tailsitter) {
  tailsitter_ = tailsitter;
  if (tailsitter_ && on_ground_) x_.q = Quat(tailsitterHover(-gravityNed(), yaw_));  // standing on its tail
}

Vec3 Vehicle::magField(double disturbance, Rng* noise) {
  const Mat3 Rz = expRot(Vec3(0.0, 0.0, disturbance));
  return x_.q.toRotationMatrix().transpose() * (Rz * magneticFieldNed()) + (noise ? noise : rng_)->normal3(spec_.mag_sigma);
}

Vehicle::Vehicle(const SensorSpec& spec, const WindSpec& wind, const Terrain& terrain, Rng& rng, const Vec2& start)
    : spec_(spec), wind_(wind), terrain_(terrain), rng_(&rng) {
  x_.p = Vec3(start.x(), start.y(), -terrain_.height(start.x(), start.y()));
  if (spec_.imuErrors()) imu_errors_.emplace(spec_, *rng_);
  turn_on_ = turnOn(spec_, *rng_);
  x_.ba = turn_on_.accel;
  x_.bg = turn_on_.gyro;
  x_.bvo = rng_->normal3(spec_.vo_bias_sigma);
  x_.vo_scale = 1.0 + rng_->normal(spec_.vo_scale_sigma);
  setMeanWind(wind_.speed, wind_.from_deg);
  x_.wind = mean_wind_;
}

void Vehicle::setShip(const Ship* ship) {
  ship_ = ship;
  if (ship_ == nullptr) return;
  const DeckState d = ship_->at(t_);
  deck_offset_ = x_.p.head<2>() - d.position;
  x_.p.z() = groundZ(x_.p.head<2>());
  x_.v << d.velocity.x(), d.velocity.y(), -d.heave_rate;
}

double Vehicle::groundZ(const Vec2& ne) const {
  if (ship_ == nullptr) return -terrain_.height(ne.x(), ne.y());
  const DeckState d = ship_->at(t_);
  return (ne - d.position).norm() <= kDeckRadius ? -d.heave : kFreeboard;
}

void Vehicle::setMeanWind(double speed, double from_deg) {
  const double toward = (from_deg + 180.0) * kPi / 180.0;
  mean_wind_ = Vec3(speed * std::cos(toward), speed * std::sin(toward), 0.0);
}

double Vehicle::rotorThrust() const {
  if (on_ground_) return 0.0;
  return wing_ ? 0.3 : (x_.a - gravityNed() - drag_).norm() / kGravity;  // on the wing, thrust only beats the drag
}

double Vehicle::supply() const {
  if (!rotor_ || !rotor_->spec().aero) return 1.0;
  // A motor's top speed goes with the voltage, and thrust with its square. thrust_to_weight is a full, warm pack's.
  return std::min(1.0, sq(battery_.voltage(load_power_) / (kCellFull - kHoverSag)));
}

Vec3 Vehicle::saturate(const Vec3& accel) const {
  // The rotors give at most thrust_to_weight g, and never pull down. Height comes first: the
  // horizontal part is cut back to what the thrust has left after the vertical part.
  const double f_max = supply() * thrust_to_weight_ * kGravity / (1.0 + payload_) * (air().density / 1.225) / loadFactor();
  Vec3 f = accel - gravityNed() - drag_;  // thrust per unit mass, which also has to beat rotor drag
  f.z() = std::clamp(f.z(), -f_max, 0.0);
  const double h = f.head<2>().norm(), h_max = std::sqrt(f_max * f_max - f.z() * f.z());
  if (h > h_max) f.head<2>() *= h_max / h;
  return f + gravityNed() + drag_;
}

void Vehicle::setRotorModel(RotorSpec spec) {
  spec.thrust_to_weight = thrust_to_weight_;
  spec.motor_tau = motor_tau_;
  spec.drag_k = spec_.drag_k;
  rotor_.emplace(spec);
  rotor_->settle(yaw_);
}

ImuSample Vehicle::stepRotors(const std::vector<double>& throttle, double dt) {
  if (!rotor_ || wing_ || tailsitter_) throw std::logic_error("stepRotors needs the rotor model in rotor-borne flight");
  direct_ = &throttle;
  const ImuSample imu = step(Vec3::Zero(), dt);
  direct_ = nullptr;
  return imu;
}

ImuSample Vehicle::step(const Vec3& accel_cmd, double dt) {
  const bool rotor_borne = rotor_ && !wing_ && !tailsitter_;
  const bool rotor_air = rotor_borne && rotor_->spec().aero;
  Vec3 demand = accel_cmd;
  double lag = kAccelLag;
  if (payload_ > 0.0 && !rotor_borne) {
    // An illustrative external load. Fixed thrust increment, longer response
    // and extra quadratic wind drag. This is not a calibrated airframe model.
    const Vec3 air = x_.v - x_.wind;
    demand = (accel_cmd - (0.002 * payload_ * air.norm()) * air) / (1.0 + payload_);
    lag *= 1.0 + payload_;
  }
  if (!wing_) demand = saturate(demand);  // on the wing, the bank and speed-change limits below apply
  if (!rotor_borne) {
    // The motors spool up and down first, then the attitude follows: two lags in series.
    motor_ += (demand - motor_) * (motor_tau_ > 0.0 ? std::min(1.0, dt / motor_tau_) : 1.0);
    x_.a += (motor_ - x_.a) * std::min(1.0, dt / lag);
    if (on_ground_ && x_.a.z() >= 0.0) x_.a.setZero();  // cannot push into the ground
  }
  const double speed = x_.v.head<2>().norm();
  if (wing_ && speed > 1.0) {
    // A wing cannot hover or turn harder than its bank limit.
    const Vec2 dir = x_.v.head<2>() / speed, lat_dir(-dir.y(), dir.x());
    double along = x_.a.head<2>().dot(dir);
    const double lat = std::clamp(x_.a.head<2>().dot(lat_dir), -wing_lateral_, wing_lateral_);
    along = std::clamp(along, -std::max(3.0, 1.25 * wing_along_), std::max(2.5, 1.25 * wing_along_));
    if (speed < kWingStall && along < 0.0) along = 0.0;
    x_.a.head<2>() = along * dir + lat * lat_dir;
  }

  const double height = std::max(0.0, groundZ(x_.p.head<2>()) - x_.p.z());
  if (wind_.dryden) {
    const Vec3 mean = mean_wind_ * windShearFactor(height);
    const Vec3 past(mean.x() - x_.v.x(), mean.y() - x_.v.y(), 0.0);  // the air moving past the vehicle
    x_.wind = mean + dryden_.step(mean_wind_.norm(), height, past.norm(), past, dt, *rng_);
  } else {
    const double gust_phi = std::exp(-dt / wind_.gust_tau);
    const double gust_kick = wind_.gust * std::sqrt(1.0 - gust_phi * gust_phi);
    gust_ = gust_phi * gust_ + Vec2(rng_->normal(gust_kick), rng_->normal(gust_kick));
    x_.wind = mean_wind_ + Vec3(gust_.x(), gust_.y(), 0.0);
  }
  const Weather& weather = wind_.weather;
  if (weather.radius > 0.0 || weather.ridge > 0.0) {
    const double n = x_.p.x(), e = x_.p.y();
    const Vec2 slope(terrain_.height(n + 0.5, e) - terrain_.height(n - 0.5, e),
                     terrain_.height(n, e + 0.5) - terrain_.height(n, e - 0.5));
    x_.wind += localWind(weather, x_.p, slope, mean_wind_);
  }
  const double density = air().density;
  const double density_ratio = density / 1.225;
  const RotorSpec rs = rotor_ ? rotor_->spec() : RotorSpec{};  // wake and ground-effect geometry
  if (!wakes_.empty()) {
    for (const Vec3& other : wakes_) {
      x_.wind.z() += rotorWake(x_.p.z() - other.z(), (x_.p - other).head<2>().norm(), rs);
    }
  }

  const Vec3 v_h(x_.v.x(), x_.v.y(), 0.0);
  if (v_h.norm() > kHeadingSpeed) {
    const double err = wrapPi(std::atan2(v_h.y(), v_h.x()) - yaw_);
    yaw_ = wrapPi(yaw_ + std::clamp(err, -kYawRate * dt, kYawRate * dt));
  }

  const Mat3 R0 = x_.q.toRotationMatrix();
  Vec3 drag = Vec3::Zero();  // per unit mass, world frame
  if (!on_ground_ && !wing_) {  // rotor drag; in wing flight thrust balances airframe drag
    const Vec3 air_body = R0.transpose() * (x_.v - x_.wind);
    // The rotor disc is normal to the thrust: body z for a multirotor, body x for a tail-sitter.
    const Vec3 in_plane = tailsitter_ ? Vec3(0.0, air_body.y(), air_body.z()) : Vec3(air_body.x(), air_body.y(), 0.0);
    drag = -spec_.drag_k * density_ratio * (R0 * in_plane);
  }
  if (!rotor_air) drag_ = drag;
  if (wing_) yaw_ = std::atan2(x_.v.y(), x_.v.x());
  Mat3 R1;
  if (wing_) {
    R1 = wingAttitude(x_.v, x_.a - gravityNed(), yaw_);
  } else if (tailsitter_) {
    R1 = tailsitterHover(x_.a - gravityNed() - drag, yaw_);
  } else {
    R1 = attitudeFrom(x_.a - gravityNed() - drag, yaw_);
  }
  if (tailsitter_) R1 = rateLimited(R0, R1, kTailsitterRate * dt);

  // Disturbances the controller did not ask for: vertical air (turbulence, another rotor's
  // wake) pushing on the rotor discs, and ground effect.
  Vec3 extra = Vec3::Zero();
  const double gain = (rotor_borne ? density_ratio : 1.0) * (ground_effect_ && !on_ground_ && !wing_ ? groundEffectGain(height, rs.rotor_radius) : 1.0);
  if (rotor_borne) {
    if (rotor_air) {
      drag.setZero();  // the rotor model has it
      rotor_->setAir(x_.v - x_.wind, density, supply());
    }
    if (payload_ > 0.0) {  // the external load's extra quadratic drag, as in the simple model
      const Vec3 air = x_.v - x_.wind;
      drag -= (0.002 * payload_ * air.norm()) * air / (1.0 + payload_);
    }
    if (direct_ != nullptr) {
      rotor_->stepRotors(*direct_, 1.0 + payload_, gain, dt);
    } else {
      // With a slung load, the thrust that also carries the cable tension the hook measures.
      rotor_->step(loadFactor() * (demand - gravityNed() - drag_) / density_ratio, yaw_, 1.0 + payload_, gain, dt);
    }
    x_.a = rotor_->thrust() + gravityNed() + drag;
    if (rotor_air) {
      double asked = 0.0;  // N
      for (const double t : rotor_->modelThrust()) asked += t;
      const Vec3 felt = rotor_->thrust() + drag + rotor_->attitude().col(2) * (asked * density_ratio / (rs.mass * (1.0 + payload_)));
      drag_ += (on_ground_ ? Vec3(-drag_) : Vec3(felt - drag_)) * std::min(1.0, dt / kAirLag);
    }
    if (on_ground_ && x_.a.z() >= 0.0) {  // not enough thrust yet to lift off
      x_.a.setZero();
      yaw_ = yawOf(rotor_->attitude());
      rotor_->settle(yaw_);
    }
    R1 = rotor_->attitude();
  } else if (!wing_ && gain != 1.0) {
    extra.z() += (gain - 1.0) * (x_.a - gravityNed() - drag).z();
  }
  wing_assist_ = 0.0;
  required_lift_ = 0.0;
  if (wing_ && wing_aero_ && !on_ground_) {
    const Vec3 air = x_.v - x_.wind;
    const Vec3 wanted = x_.a - gravityNed();
    const Vec3 direction = air.normalized();
    required_lift_ = (wanted - direction * wanted.dot(direction)).norm();
    const WingForces wf = wingForces(wing_spec_, air, x_.a - gravityNed(), density);
    wing_assist_ = wf.lift_deficit.norm();
    x_.a = wf.specific_force + wf.lift_deficit + gravityNed();  // the rotors make up the lift
    const Mat3 Rw = wingAttitude(air.norm() > 1.0 ? air : x_.v, x_.a - gravityNed(), yaw_);
    R1 = Rw * expRot(Vec3(0.0, std::clamp(wf.alpha, -0.3, 0.35), 0.0));  // nose up by the angle of attack
  }
  if (!on_ground_ && !wing_ && !rotor_air) extra.z() += kAxialDrag * x_.wind.z();
  const Vec3 v0 = x_.v;

  const Vec3 a_total = x_.a + extra;
  x_.p += x_.v * dt + 0.5 * a_total * dt * dt;
  x_.v += a_total * dt;
  const double speed_h = std::hypot(x_.v.x(), x_.v.y());
  if (speed_h > max_speed_) x_.v.head<2>() *= max_speed_ / speed_h;  // drag-limited top speed
  if (load_.mass > 0.0) stepLoad(dt, density);
  // Normalised, or the tail-sitter's R0 -> R1 -> q chain lets the rounding grow until the truth
  // attitude jumps without the gyro seeing it.
  x_.q = Quat(R1).normalized();
  t_ += dt;
  if (ship_ != nullptr && on_ground_ && deck_offset_.norm() <= kDeckRadius) {
    // Standing on the deck: carried along with it until thrust lifts the vehicle off.
    const DeckState d = ship_->at(t_);
    x_.p.head<2>() = d.position + deck_offset_;
    if (x_.a.z() >= 0.0) {  // not lifting off: it stays on the deck as the deck drops away
      x_.p.z() = -d.heave;
      x_.v << d.velocity.x(), d.velocity.y(), -d.heave_rate;
    }
  }
  const double ground_z = groundZ(x_.p.head<2>());
  if (x_.p.z() >= ground_z) {  // touchdown, or still on the ground
    if (!on_ground_) {
      touchdown_ = {t_, false, 0.0, x_.v.z(), 0.0};
      if (ship_ != nullptr) {
        const DeckState d = ship_->at(t_);
        touchdown_.on_deck = ground_z < kFreeboard;
        touchdown_.deck_offset = (x_.p.head<2>() - d.position).norm();
        touchdown_.rel_speed = x_.v.z() + d.heave_rate;  // NED down: the deck comes up at heave_rate
        touchdown_.tilt = std::max(std::abs(d.roll), std::abs(d.pitch));
        deck_offset_ = x_.p.head<2>() - d.position;
      }
    }
    x_.p.z() = ground_z;
    if (ship_ != nullptr && ground_z < kFreeboard) {
      const DeckState d = ship_->at(t_);
      x_.v << d.velocity.x(), d.velocity.y(), -d.heave_rate;
    } else {
      x_.v.setZero();
    }
    x_.a.setZero();
    on_ground_ = true;
  } else {
    on_ground_ = false;
  }

  // Measure the acceleration that actually happened, so touchdown shows up as a shock.
  const Vec3 a_eff = (x_.v - v0) / dt;
  ideal_imu_.accel = R0.transpose() * (a_eff - gravityNed());
  ideal_imu_.gyro = logRot(R0.transpose() * R1) / dt;
  ImuSample imu = measureImu(spec_, turn_on_, ideal_imu_, x_.ba, x_.bg, dt, *rng_);
  if (imu_errors_) imu = imu_errors_->apply(imu, rotorThrust(), dt);
  const double phi = std::exp(-dt / spec_.vo_bias_tau);
  x_.bvo = phi * x_.bvo + rng_->normal3(spec_.vo_bias_sigma * std::sqrt(1.0 - phi * phi));

  // Power draw. Wing flight is far cheaper than hovering: lift comes from the wing, not the rotors.
  double load = 0.0;
  if (!on_ground_) {
    const BatterySpec& b = battery_.spec();
    const double v2 = x_.v.squaredNorm();
    load = wing_ ? (b.drain_wing >= 0.0 ? b.drain_wing : 0.35 * b.drain_hover + 0.00005 * v2) : b.drain_hover + b.drain_speed2 * v2;
    if (wing_) load += b.drain_hover * wing_assist_ / kGravity;  // rotors holding up what the wing cannot
    if (!wing_ && weather.enabled) load /= std::sqrt(density_ratio);
    load *= std::pow((1.0 + payload_) * loadFactor(), wing_ ? 1.0 : 1.5);
    if (rotor_ && rotor_air && rs.merit > 0.0) load = b.drain_hover * rotor_->power();  // which knows the load, the air and the speed
  }
  load_power_ = load;
  battery_.step(load, dt);
  return imu;
}

double SlungLoad::swing(const Vec3& hook) const {
  const Vec3 d = p - hook;
  if (!attached || d.norm() < 0.99 * length) return 0.0;
  return std::acos(std::clamp(d.z() / d.norm(), -1.0, 1.0));
}

void Vehicle::setSlungLoad(double mass, double length) {
  if (!rotor_) throw std::logic_error("a slung load needs the rotor model");
  load_ = SlungLoad{};
  airframe_mass_ = rotor_->spec().mass;
  load_.mass = mass;
  load_.length = length;
  load_.attached = mass > 0.0;
  load_.p = x_.p;
}

double Vehicle::loadFactor() const {
  if (tension_ff_ == 0.0) return 1.0;
  return 1.0 + tension_ff_ / (airframe_mass_ * (1.0 + payload_) * kGravity);
}

void Vehicle::stepLoad(double dt, double density) {
  SlungLoad& l = load_;
  const Vec3 air = l.v - x_.wind;  // the wind at the airframe, a cable length above
  l.v += (gravityNed() - (0.5 * density * kLoadDragArea / l.mass * air.norm()) * air) * dt;
  l.p += l.v * dt;
  const double ground = groundZ(l.p.head<2>());
  l.on_ground = l.p.z() >= ground;
  if (l.on_ground) {
    l.p.z() = ground;
    l.v.setZero();  // no bounce, no sliding
  }
  l.tension = 0.0;
  const Vec3 d = l.p - x_.p;
  const double stretch = d.norm() - l.length;
  if (l.attached && stretch > 0.0) {
    // Inextensible: pull the ends back to the cable length and take out their separating speed,
    // each in inverse proportion to its mass.
    const Vec3 n = d.normalized();
    const double mv = airframe_mass_ * (1.0 + payload_);
    const double wv = 1.0 / mv, wl = 1.0 / l.mass;
    x_.p += n * (stretch * wv / (wv + wl));
    l.p -= n * (stretch * wl / (wv + wl));
    const double separating = (l.v - x_.v).dot(n);
    if (separating > 0.0) {
      const double impulse = separating / (wv + wl);
      x_.v += n * (impulse * wv);
      l.v -= n * (impulse * wl);
      l.tension = impulse / dt;
      l.on_ground = false;
    }
  }
  tension_ff_ += (l.tension - tension_ff_) * std::min(1.0, dt / kTensionLag);
  if (!l.attached && l.on_ground && !l.landed) {
    l.landed = true;
    l.landed_at = l.p;
  }
}

Vec3 Vehicle::gpsPosition() {
  return x_.p + Vec3(rng_->normal(spec_.gps_sigma_h), rng_->normal(spec_.gps_sigma_h), rng_->normal(spec_.gps_sigma_v));
}

double Vehicle::baroAltitude() { return -x_.p.z() + rng_->normal(spec_.baro_sigma); }

double Vehicle::magYaw(Rng* noise) { return wrapPi(yawOf(x_.q.toRotationMatrix()) + (noise ? noise : rng_)->normal(spec_.mag_sigma)); }

Vec3 Vehicle::voVelocity() {
  return x_.vo_scale * (x_.q.toRotationMatrix().transpose() * x_.v) + x_.bvo + rng_->normal3(spec_.vo_sigma);
}

double Vehicle::laserRange() { return rangeBelow() + rng_->normal(spec_.range_sigma); }

double Vehicle::rangeBelow() const {
  double below = groundZ(x_.p.head<2>());
  if (terrain_.buildings()) below = std::min(below, -terrain_.buildings()->roof(x_.p.x(), x_.p.y()));
  return below - x_.p.z();
}

}  // namespace kestrel
