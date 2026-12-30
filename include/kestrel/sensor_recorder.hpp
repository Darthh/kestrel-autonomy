#pragma once

#include <cstdint>
#include <filesystem>
#include <fstream>
#include <ostream>
#include <string>

#include "kestrel/simulation.hpp"

namespace kestrel {

// An 8-bit grey PNG, not compressed: sensor noise leaves little to gain.
void writePng(std::ostream& out, const GreyImage& image);

// Writes what a flight's sensors measured as a folder in the layout of the EuRoC recordings, which OpenVINS,
// ORB-SLAM3, Basalt, Kimera and others read. The estimate and the truth stay out of it:
//
//   <folder>/mav0/imu0/{sensor.yaml, data.csv}
//   <folder>/mav0/cam0/{sensor.yaml, data.csv, data/<ns>.png}     with camera_flight
//   <folder>/mav0/lidar0/{sensor.yaml, data.csv, data/<ns>.pcd}   with onboard_map or lidar_odometry
//
// The calibration is the one the drone has been given, which is not quite the true one.
class SensorRecorder {
 public:
  // Takes the agent's sensor tap; both must outlive the flight. `truth` gets the true path, 20 times a second, as
  // "t x y z qx qy qz qw" (TUM format): north, east, down, and the attitude of the airframe (forward, right, down).
  SensorRecorder(AgentSim& agent, std::filesystem::path folder, std::ostream& truth);
  SensorRecorder(const SensorRecorder&) = delete;
  SensorRecorder& operator=(const SensorRecorder&) = delete;
  void close();  // throws if anything could not be written

 private:
  struct Stream {
    std::filesystem::path folder;
    std::ofstream index;
  };
  void open(Stream& stream, const char* name, const std::string& yaml, const char* columns);
  // Opens data/<ns><suffix> and lists it in data.csv.
  std::ofstream next(Stream& stream, double t, const char* suffix);

  std::filesystem::path folder_;
  Stream imu_, camera_, lidar_;
  std::int64_t samples_ = 0;
};

}  // namespace kestrel
