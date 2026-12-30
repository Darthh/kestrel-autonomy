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
  double gps_vel_sigma = 0.1;    // m/s per axis (scenario key gps_velocity)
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
  // Opt-in sensors (scenario keys airspeed, optical_flow, lidar); see sensor_models.hpp.
  double airspeed_rate = 10.0;   // Hz, pitot, fused in wing flight
  double airspeed_sigma = 0.5;   // m/s
  double flow_rate = 20.0;       // Hz, downward optical flow and its rangefinder (range_sigma)
  double flow_sigma = 0.03;      // rad/s
  double flow_min_range = 0.5;   // m; closer, the image is out of focus
  double flow_max_range = 30.0;  // m, the flow rangefinder's reach
  double lidar_rate = 40.0;      // Hz, one beam per sample, swept across the fan
  double lidar_range = 120.0;    // m
  double lidar_sigma = 0.1;      // m
  double lidar_mount_error = 0.2;  // degrees, 1-sigma per axis: how well the spinning lidar's direction in the airframe is known (lidar_odometry)
  // Doppler radar (scenario key radar_velocity); see rio.hpp.
  double radar_rate = 10.0;         // Hz, scans
  double radar_range = 60.0;        // m, where an echo falls to the weakest that is used
  double radar_sigma = 0.1;         // m/s, Doppler noise of a point
  double radar_angle_sigma = 2.0;   // degrees per axis, noise of a point's direction
  double radar_mount_error = 0.5;   // degrees, 1-sigma per axis: how well the radar's direction in the airframe is known
  // The elevation map the drone carries, against the ground (Terrain::mapped). All zero: it is exact.
  double terrain_map_error = 0.0;    // m, 1-sigma height error, alike over terrain_map_length
  double terrain_map_length = 150.0; // m, distance over which that error falls to 1/e of itself in common
  double terrain_map_cell = 0.0;     // m between its posts; 0: as fine as the ground
  double terrain_map_shift = 0.0;    // m, 1-sigma per axis: the whole map lies this far off
  // Precision-landing camera (scenario key landing_target); see landing_target.hpp.
  double target_rate = 20.0;     // Hz, frames
  double target_latency = 0.05;  // s, frame capture to sighting
  double target_fov = 60.0;      // degrees, full cone
  double target_range = 30.0;    // m, farthest the marker is seen
  double target_noise = 0.3;     // degrees per axis, bearing noise
  double target_detect = 0.9;    // share of frames the marker is found in
  bool rotors_imu = false;       // imu_profile = rotors, see imu_model.hpp
  // What a datasheet's noise figures leave out and the filters are not told (ImuErrors in
  // imu_model.hpp). All zero: none of it. imu_profile = mems sets typical figures.
  double accel_scale = 0.0;      // 1-sigma scale error per axis, as a fraction
  double gyro_scale = 0.0;
  double imu_misalign = 0.0;     // degrees, 1-sigma tilt of each sensing axis
  double accel_temp = 0.0;       // m/s^2 per deg C, 1-sigma bias drift with temperature
  double gyro_temp = 0.0;        // rad/s per deg C
  double imu_warmup = 0.0;       // deg C the board warms by after power-up
  double vib_accel = 0.0;        // m/s^2 RMS per axis at hover thrust, from the rotors
  double vib_gyro = 0.0;         // rad/s RMS per axis at hover thrust
  double vib_freq = 90.0;        // Hz, rotor speed at hover
  double accel_range = 0.0;      // m/s^2 the accelerometer saturates at; 0: never
  bool imuErrors() const {
    return accel_scale > 0.0 || gyro_scale > 0.0 || imu_misalign > 0.0 || accel_temp > 0.0 || gyro_temp > 0.0 ||
           vib_accel > 0.0 || vib_gyro > 0.0 || accel_range > 0.0;
  }
};

}  // namespace kestrel
