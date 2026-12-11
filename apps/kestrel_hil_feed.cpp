// kestrel_hil_feed: write a HIL sensor stream (frames.bin) and the desktop filter's
// estimates for it (reference.csv), so a device can be checked against the desktop.
//
//   kestrel_hil_feed --out runs/hil --seconds 90
//
// The vehicle flies a scripted climb and figure-eight; sensors and the 80 ms VO delay are
// the simulator's. The reference filter consumes exactly the frames the device will.
#include <cmath>
#include <deque>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <string>

#include "../firmware/device.hpp"
#include "kestrel/vehicle.hpp"

namespace fs = std::filesystem;
using namespace kestrel;
using namespace kestrel::hil;

int main(int argc, char** argv) {
  fs::path out_dir = ".";
  double seconds = 90.0;
  std::uint64_t seed = 1;
  for (int i = 1; i + 1 < argc; i += 2) {
    const std::string arg = argv[i];
    if (arg == "--out") out_dir = argv[i + 1];
    else if (arg == "--seconds") seconds = std::stod(argv[i + 1]);
    else if (arg == "--seed") seed = std::stoull(argv[i + 1]);
  }
  fs::create_directories(out_dir);
  std::ofstream frames(out_dir / "frames.bin", std::ios::binary);
  std::ofstream ref(out_dir / "reference.csv");
  ref << "t,n,e,d,vn,ve,vd,qw,qx,qy,qz,pnn,pee,pdd,tn,te,td\n" << std::setprecision(17);

  const SensorSpec spec;
  const Terrain flat;
  Rng rng(seed);
  Vehicle vehicle(spec, WindSpec{}, flat, rng);
  Eskf reference(deviceParams(), deviceStart(), deviceStartCov());
  const double dt = 1.0 / spec.imu_rate;
  const int delay = static_cast<int>(std::lround(spec.vo_delay / dt));
  std::deque<std::pair<long, Vec3>> vo_queue;
  std::uint8_t wire[kMaxEncoded + 1];
  const auto send = [&](Frame type, std::initializer_list<double> values) {
    const std::size_t n = packFrame(type, values.begin(), values.size(), wire);
    frames.write(reinterpret_cast<const char*>(wire), static_cast<std::streamsize>(n));
  };

  const long steps = std::lround(seconds / dt);
  for (long k = 0; k < steps; ++k) {
    const double t = k * dt;
    // Climb for 10 s, then a figure-eight at 40 m.
    Vec3 cmd = Vec3::Zero();
    if (t < 10.0) cmd.z() = vehicle.truth().p.z() > -40.0 ? -1.5 - vehicle.truth().v.z() : -vehicle.truth().v.z();
    else cmd = Vec3(2.0 * std::sin(0.2 * (t - 10.0)), 2.0 * std::sin(0.1 * (t - 10.0)), 2.0 * (-40.0 - vehicle.truth().p.z()) * 0.2 - vehicle.truth().v.z());
    const ImuSample imu = vehicle.step(cmd, dt);
    send(Frame::Imu, {dt, imu.accel.x(), imu.accel.y(), imu.accel.z(), imu.gyro.x(), imu.gyro.y(), imu.gyro.z()});
    reference.predict(imu.accel, imu.gyro, dt);
    const long n = k + 1;
    // The device reports right after each 20th IMU sample, before that step's updates.
    if (n % 20 == 0) {
      const NavState& x = reference.state();
      const MatN& P = reference.cov();
      const Vec3& p = vehicle.truth().p;
      ref << n * dt << ',' << x.p.x() << ',' << x.p.y() << ',' << x.p.z() << ',' << x.v.x() << ',' << x.v.y() << ',' << x.v.z()
          << ',' << x.q.w() << ',' << x.q.x() << ',' << x.q.y() << ',' << x.q.z() << ',' << P(0, 0) << ',' << P(1, 1) << ','
          << P(2, 2) << ',' << p.x() << ',' << p.y() << ',' << p.z() << '\n';
    }
    if (n % 40 == 0) {
      const Vec3 z = vehicle.gpsPosition();
      send(Frame::Gps, {z.x(), z.y(), z.z(), spec.gps_sigma_h, spec.gps_sigma_v});
      reference.update(gpsMeasurement(z, spec.gps_sigma_h, spec.gps_sigma_v));
    }
    if (n % 8 == 0) {
      const double a = vehicle.baroAltitude();
      send(Frame::Baro, {a, spec.baro_sigma});
      reference.update(baroMeasurement(a, spec.baro_sigma));
    }
    if (n % 20 == 0) {
      const double yaw = vehicle.magYaw();
      send(Frame::Mag, {yaw, spec.mag_sigma});
      reference.update(magMeasurement(yaw, spec.mag_sigma));
    }
    if (n % 10 == 0) vo_queue.emplace_back(n + delay, vehicle.voVelocity());
    while (!vo_queue.empty() && vo_queue.front().first <= n) {
      const Vec3 v = vo_queue.front().second;
      send(Frame::Vo, {v.x(), v.y(), v.z(), spec.vo_sigma, static_cast<double>(delay)});
      reference.update(voMeasurement(v, spec.vo_sigma, delay));
      vo_queue.pop_front();
    }
  }
  std::cout << "wrote " << steps << " IMU frames to " << (out_dir / "frames.bin").string() << "\n";
  return 0;
}
