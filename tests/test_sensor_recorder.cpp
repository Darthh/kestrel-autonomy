#include <gtest/gtest.h>

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <sstream>
#include <string>
#include <utility>
#include <vector>

#include "kestrel/config.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/scene.hpp"
#include "kestrel/sensor_recorder.hpp"

using namespace kestrel;
namespace fs = std::filesystem;

namespace {

Scenario garage(const std::string& more = "") {
  Config config = Config::load(std::string(KESTREL_SCENARIO_DIR) + "/dark_garage.cfg");
  config.set("duration=12");
  config.set("lidar_motion_comp=1");
  if (!more.empty()) config.set(more);
  return Scenario::fromConfig(config);
}

std::string bytes(const fs::path& path) {
  std::ifstream in(path, std::ios::binary);
  std::ostringstream out;
  out << in.rdbuf();
  return out.str();
}

std::vector<std::vector<double>> rows(const fs::path& path, char separator) {
  std::ifstream in(path);
  std::vector<std::vector<double>> out;
  for (std::string line; std::getline(in, line);) {
    if (line.empty() || line[0] == '#') continue;
    std::istringstream fields(line);
    out.emplace_back();
    for (std::string field; std::getline(fields, field, separator);) out.back().push_back(std::stod(field));
  }
  return out;
}

class Folder {
 public:
  explicit Folder(const std::string& name) : path(fs::temp_directory_path() / ("kestrel_recorder_" + name)) { fs::remove_all(path); }
  ~Folder() { fs::remove_all(path); }
  Folder(const Folder&) = delete;
  Folder& operator=(const Folder&) = delete;
  fs::path path;
};

}  // namespace

TEST(SensorRecorder, WritesAPngThatOthersCanRead) {
  // Two rows of three pixels, as Python's zlib.crc32 and zlib.adler32 say.
  std::ostringstream out;
  writePng(out, GreyImage{3, 2, {0, 128, 255, 7, 8, 9}});
  const std::string png = out.str();
  const auto hex = [](const std::string& s) {
    std::ostringstream text;
    for (const char c : s) text << "0123456789abcdef"[static_cast<unsigned char>(c) >> 4U] << "0123456789abcdef"[static_cast<unsigned char>(c) & 15U];
    return text.str();
  };
  EXPECT_EQ(hex(png), "89504e470d0a1a0a0000000d4948445200000003000000020800000000b81f39c600000013494441547801010800f7ff000080ff00070809083101985d6c787c0000000049454e44ae426082");
  EXPECT_THROW(writePng(out, GreyImage{3, 2, {0, 1}}), std::invalid_argument);
}

TEST(SensorRecorder, RecordingChangesNothingAboutTheFlight) {
  const Folder folder("same");
  AgentSim plain(garage(), 5), recorded(garage(), 5);
  std::ostringstream truth;
  SensorRecorder recorder(recorded, folder.path, truth);
  while (plain.step()) {
  }
  while (recorded.step()) {
  }
  recorder.close();
  EXPECT_EQ(plain.truth().p, recorded.truth().p);
  EXPECT_EQ(plain.navigation().state().p, recorded.navigation().state().p);
}

// Another program has only these files. So take them as it would, and see whether they describe the flight.
TEST(SensorRecorder, TheFilesDescribeTheFlight) {
  const Folder folder("files");
  // Mounted straight: a fifth of a degree moves the echo of a beam that grazes the floor by metres.
  const Scenario scenario = garage("lidar_mount_error=0");
  AgentSim agent(scenario, 5);
  std::ofstream truth_file;
  fs::create_directories(folder.path);
  truth_file.open(folder.path / "truth.tum");
  SensorRecorder recorder(agent, folder.path / "sensors", truth_file);
  while (agent.step()) {
  }
  recorder.close();
  truth_file.close();
  const fs::path mav = folder.path / "sensors" / "mav0";
  EXPECT_FALSE(fs::exists(mav / "cam0"));  // the garage has no camera_flight

  const auto truth = rows(folder.path / "truth.tum", ' ');
  ASSERT_GE(truth.size(), 200U);
  const auto pose = [&](double t) {  // the true pose at a time that has a row
    const auto& r = truth.at(static_cast<std::size_t>(std::lround(t * 20.0)) - 1);
    EXPECT_NEAR(r[0], t, 1e-6);
    return std::pair(Vec3(r[1], r[2], r[3]), Quat(r[7], r[4], r[5], r[6]));
  };

  // The IMU alone, from one true pose to another half a second on, in flight.
  const auto imu = rows(mav / "imu0" / "data.csv", ',');
  ASSERT_GT(imu.size(), 2000U);
  ASSERT_EQ(imu[0].size(), 7U);
  EXPECT_EQ(imu[0][0], 2.5e6);
  EXPECT_EQ(imu[1][0] - imu[0][0], 5e6);
  EXPECT_NE(bytes(mav / "imu0" / "sensor.yaml").find("\ngyroscope_random_walk: 2.0000e-05"), std::string::npos);
  Quat q = pose(8.0).second;
  for (const auto& m : imu) {
    if (m[0] > 8.0e9 && m[0] < 8.5e9) q = q * expQuat(Vec3(m[1], m[2], m[3]) * 0.005);
  }
  EXPECT_LT(logRot(q.toRotationMatrix().transpose() * pose(8.5).second.toRotationMatrix()).norm(), 0.01);

  // Every echo of a turn, placed by the true path, lies on a wall, a pillar or the floor.
  const std::string index = bytes(mav / "lidar0" / "data.csv");
  const std::string name = "8000000000.pcd";
  ASSERT_NE(index.find("8000000000," + name), std::string::npos);
  const std::string pcd = bytes(mav / "lidar0" / "data" / name);
  const std::string mark = "DATA binary\n";
  std::size_t at = pcd.find(mark) + mark.size();
  const std::size_t points = (pcd.size() - at) / 18;
  EXPECT_EQ((pcd.size() - at) % 18, 0U);
  EXPECT_NE(pcd.find("\nPOINTS " + std::to_string(points) + "\n"), std::string::npos);
  ASSERT_GT(points, 1000U);
  const auto [p1, q1] = pose(8.0);
  const auto [p0, q0] = pose(7.8);
  int off = 0;
  double earliest = 0.0;
  for (std::size_t i = 0; i < points; ++i, at += 18) {
    std::array<float, 4> v{};
    std::memcpy(v.data(), pcd.data() + at, sizeof v);
    std::uint16_t ring = 0;
    std::memcpy(&ring, pcd.data() + at + 16, sizeof ring);
    EXPECT_LT(ring, 13);
    earliest = std::min(earliest, static_cast<double>(v[3]));
    EXPECT_LE(v[3], 0.0F);
    const double share = 1.0 + v[3] / 0.2;
    const Vec3 from = p0 + share * (p1 - p0);
    const Vec3 echo = from + q0.slerp(share, q1) * Vec3(v[0], v[1], v[2]);
    const Vec3 ray = (echo - from).normalized();
    const Hit hit = traceScene(agent.terrain(), scenario.boxes, from, ray, 200.0);
    off += hit.object < 0 || std::abs(hit.distance - (echo - from).norm()) > 0.5;  // 5 sigma
  }
  EXPECT_LT(earliest, -0.19);
  EXPECT_LT(off, 10);  // at the edge of a pillar
}
