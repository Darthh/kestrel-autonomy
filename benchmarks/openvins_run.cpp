// Feeds a recording of kestrel_sim --sensors to OpenVINS (https://docs.openvins.com), built without ROS, and writes the path
// that it finds, as benchmarks/estimators.py expects it. benchmarks/estimators.sh builds it. This file is Kestrel's (MIT);
// linked with OpenVINS, the program falls under the GPL-3.0.
//
//   openvins_run estimator_config.yaml RECORDING/sensors out.tum ["t x y z qx qy qz qw vx vy vz"]
//
// The last one is where the drone is, how it lies and how fast it flies at a time t (north, east, down; body forward, right,
// down). OpenVINS then begins there. Without it OpenVINS has to find out by itself.
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <memory>
#include <sstream>
#include <string>
#include <utility>
#include <vector>

#include <opencv2/opencv.hpp>

#include "core/VioManager.h"
#include "core/VioManagerOptions.h"
#include "state/State.h"
#include "utils/opencv_yaml_parse.h"
#include "utils/quat_ops.h"
#include "utils/sensor_data.h"

int main(int argc, char** argv) {
  if (argc != 4 && argc != 5) {
    std::cerr << "usage: openvins_run config.yaml sensors out.tum [start]\n";
    return 2;
  }
  const std::string mav = std::string(argv[2]) + "/mav0/";
  auto parser = std::make_shared<ov_core::YamlParser>(argv[1]);
  ov_msckf::VioManagerOptions options;
  options.print_and_load(parser);
  if (!parser->successful()) {
    std::cerr << "OpenVINS could not read all of its settings\n";
    return 1;
  }
  ov_msckf::VioManager vio(options);
  // OpenVINS's world has z up and Kestrel's has z down; the body is the IMU, forward, right, down, in both.
  const Eigen::Matrix3d flip = Eigen::Vector3d(1.0, -1.0, -1.0).asDiagonal();
  double start = -1.0;
  if (argc == 5) {
    std::istringstream fields(argv[4]);
    Eigen::Vector3d p, v;
    Eigen::Quaterniond q;
    fields >> start >> p.x() >> p.y() >> p.z() >> q.x() >> q.y() >> q.z() >> q.w() >> v.x() >> v.y() >> v.z();
    if (!fields) {
      std::cerr << "the start needs 11 numbers\n";
      return 2;
    }
    Eigen::Matrix<double, 17, 1> state = Eigen::Matrix<double, 17, 1>::Zero();  // biases unknown: zero
    state(0) = start;
    state.block<4, 1>(1, 0) = ov_core::rot_2_quat((flip * q.normalized().toRotationMatrix()).transpose());
    state.block<3, 1>(5, 0) = flip * p;
    state.block<3, 1>(8, 0) = flip * v;
    vio.initialize_with_gt(state);
  }

  std::vector<ov_core::ImuData> imu;
  std::ifstream samples(mav + "imu0/data.csv");
  for (std::string line; std::getline(samples, line);) {
    if (line.empty() || line[0] == '#') continue;
    for (char& c : line) c = c == ',' ? ' ' : c;
    std::istringstream fields(line);
    ov_core::ImuData m;
    fields >> m.timestamp >> m.wm(0) >> m.wm(1) >> m.wm(2) >> m.am(0) >> m.am(1) >> m.am(2);
    m.timestamp *= 1e-9;
    if (m.timestamp > start - 0.05) imu.push_back(m);
  }
  std::ifstream frames(mav + "cam0/data.csv");
  std::ofstream out(argv[3]);
  out << std::setprecision(12);
  std::size_t fed = 0;
  int shown = 0;
  for (std::string line; std::getline(frames, line);) {
    if (line.empty() || line[0] == '#') continue;
    const auto comma = line.find(',');
    ov_core::CameraData picture;
    picture.timestamp = 1e-9 * static_cast<double>(std::stoll(line.substr(0, comma)));
    if (picture.timestamp <= start) continue;
    picture.sensor_ids.push_back(0);
    picture.images.push_back(cv::imread(mav + "cam0/data/" + line.substr(comma + 1), cv::IMREAD_GRAYSCALE));
    if (picture.images[0].empty()) {
      std::cerr << "cannot read " << line << "\n";
      return 1;
    }
    picture.masks.push_back(cv::Mat::zeros(picture.images[0].size(), CV_8UC1));
    // It asks for one IMU sample past the picture, on its own idea of the clock between the two.
    const double until = picture.timestamp + vio.get_state()->_calib_dt_CAMtoIMU->value()(0) + 0.02;
    for (; fed < imu.size() && imu[fed].timestamp <= until; ++fed) vio.feed_measurement_imu(imu[fed]);
    vio.feed_measurement_camera(picture);
    if (!vio.initialized()) continue;
    const auto state = vio.get_state();
    const Eigen::Vector3d p = flip * state->_imu->pos();
    const Eigen::Quaterniond q(Eigen::Matrix3d(flip * state->_imu->Rot().transpose()));
    out << state->_timestamp << ' ' << p.x() << ' ' << p.y() << ' ' << p.z() << ' ' << q.x() << ' ' << q.y() << ' ' << q.z() << ' ' << q.w() << '\n';
    ++shown;
  }
  std::cout << shown << " poses\n";
  return out ? 0 : 1;
}
