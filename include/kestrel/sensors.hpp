#pragma once

namespace kestrel {

// Sensor error model. The simulator draws truth errors from it and the filters are
// tuned from the same numbers ("matched" tuning), so filter consistency can be checked.
// Every field can be overridden from a scenario file by its name.
struct SensorSpec {
  double imu_rate = 200.0;       // Hz
  double accel_noise = 0.05;     // m/s^2 per sample
  double gyro_noise = 0.002;     // rad/s per sample
  double accel_bias0 = 0.05;     // m/s^2, 1-sigma turn-on bias
  double gyro_bias0 = 0.0035;    // rad/s, 1-sigma turn-on bias
  double accel_bias_rw = 2e-4;   // m/s^2 / sqrt(s)
  double gyro_bias_rw = 2e-5;    // rad/s / sqrt(s)
  double gps_rate = 5.0;         // Hz
  double gps_sigma_h = 1.5;      // m
  double gps_sigma_v = 3.0;      // m
  double baro_rate = 25.0;       // Hz
  double baro_sigma = 0.4;       // m
  double mag_rate = 10.0;        // Hz
  double mag_sigma = 0.03;       // rad
  double vo_rate = 20.0;         // Hz
  double vo_sigma = 0.10;        // m/s white noise
  double vo_bias_sigma = 0.15;   // m/s, slowly varying (Gauss-Markov) body-frame bias
  double vo_bias_tau = 200.0;    // s
  double vo_scale_sigma = 0.02;  // 1-sigma scale-factor error, constant per run
  double vo_delay = 0.08;        // s, VO latency (frame capture to measurement)
  double drag_k = 0.35;          // 1/s, linear rotor-drag coefficient per unit mass
  double drag_rate = 20.0;       // Hz, drag-aided accelerometer updates
  double drag_sigma = 0.08;      // m/s^2, drag model error on the averaged specific force
  double range_rate = 10.0;      // Hz, downward laser altimeter
  double range_sigma = 0.3;      // m
};

}  // namespace kestrel
