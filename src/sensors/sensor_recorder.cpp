#include "kestrel/sensor_recorder.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <iomanip>
#include <sstream>
#include <stdexcept>
#include <utility>

#include "kestrel/camera_flight.hpp"

namespace kestrel {
namespace {

std::int64_t nanoseconds(double t) { return std::llround(t * 1e9); }

std::uint32_t crc32(const std::string& bytes) {
  std::uint32_t crc = 0xFFFFFFFFU;
  for (const char byte : bytes) {
    crc ^= static_cast<std::uint8_t>(byte);
    for (int bit = 0; bit < 8; ++bit) crc = (crc >> 1U) ^ ((crc & 1U) != 0 ? 0xEDB88320U : 0U);
  }
  return ~crc;
}

std::string bigEndian(std::uint32_t v) {
  std::string out;
  for (const unsigned shift : {24U, 16U, 8U, 0U}) out += static_cast<char>((v >> shift) & 0xFFU);
  return out;
}

void writeChunk(std::ostream& out, const std::string& type, const std::string& data) {
  out << bigEndian(static_cast<std::uint32_t>(data.size())) << type << data << bigEndian(crc32(type + data));
}

template <class T>
void put(std::ostream& out, T v) {  // little-endian, as every target of Kestrel is (telemetry_log.cpp)
  out.write(reinterpret_cast<const char*>(&v), sizeof v);
}

// Where a sensor sits in the airframe: its axes, at the IMU.
std::string mounting(const Mat3& R) {
  std::ostringstream out;
  out << "T_BS:\n  cols: 4\n  rows: 4\n  data: [";
  for (int r = 0; r < 3; ++r) out << R(r, 0) << ", " << R(r, 1) << ", " << R(r, 2) << ", 0,\n         ";
  out << "0, 0, 0, 1]\n";
  return out.str();
}

std::string imuYaml(const SensorSpec& spec) {
  const double root = std::sqrt(spec.imu_rate);  // from noise per sample to noise density
  std::ostringstream out;
  out << "sensor_type: imu\ncomment: simulated; body frame forward, right, down\n"
      << mounting(Mat3::Identity()) << "rate_hz: " << spec.imu_rate
      << std::scientific << std::setprecision(4)  // 2.0000e-05: many a YAML reader takes 2e-05 for a word
      << "\ngyroscope_noise_density: " << spec.gyro_noise / root
      << "\ngyroscope_random_walk: " << spec.gyro_bias_rw << "\naccelerometer_noise_density: " << spec.accel_noise / root
      << "\naccelerometer_random_walk: " << spec.accel_bias_rw << "\n";
  return out.str();
}

std::string cameraYaml(const SensorSpec& spec) {
  const FrameSpec frame;
  const Lens& lens = frame.lens;
  std::ostringstream out;
  out << "sensor_type: camera\ncomment: simulated from aerial photos; looks down through the airframe, image top forward\n"
      << mounting(cameraMount()) << "rate_hz: " << spec.vo_rate << "\nresolution: [" << lens.width << ", " << lens.height
      << "]\ncamera_model: pinhole\nintrinsics: [" << lens.focal << ", " << lens.focal << ", " << lens.cx << ", " << lens.cy
      << "]  # fu, fv, cu, cv\ndistortion_model: radial-tangential\ndistortion_coefficients: [" << lens.k1
      << ", 0, 0, 0]\n# The time of a frame is that of its middle row.\nrolling_shutter_readout_s: " << frame.readout << "\n";
  return out.str();
}

std::string lidarYaml(const SensorSpec& spec) {
  std::ostringstream out;
  out << "sensor_type: lidar\ncomment: simulated; points in forward, right, down, each as seen when its beam was fired\n"
      << mounting(Mat3::Identity()) << "range_max_m: " << spec.lidar_range << "\nrange_noise_m: " << spec.lidar_sigma
      << "\n# The time of a file is that of the end of the turn; the field `time` counts back from it, in seconds.\n";
  return out.str();
}

void closeStream(std::ofstream& out, const std::string& what) {
  out.close();
  if (!out) throw std::runtime_error("cannot finish writing " + what);
}

}  // namespace

void writePng(std::ostream& out, const GreyImage& image) {
  const auto width = static_cast<std::size_t>(image.width), height = static_cast<std::size_t>(image.height);
  if (width == 0 || height == 0 || image.pixels.size() != width * height) throw std::invalid_argument("a picture needs width x height pixels");
  std::string rows;
  rows.reserve((width + 1) * height);
  for (std::size_t r = 0; r < height; ++r) {
    rows += '\0';  // no filter
    rows.append(reinterpret_cast<const char*>(image.pixels.data()) + r * width, width);
  }
  std::uint32_t a = 1, b = 0;  // Adler-32
  for (const char byte : rows) {
    a = (a + static_cast<std::uint8_t>(byte)) % 65521U;
    b = (b + a) % 65521U;
  }
  std::string packed("\x78\x01", 2);  // zlib, with stored blocks of at most 65535 bytes
  for (std::size_t at = 0; at < rows.size();) {
    const std::size_t n = std::min<std::size_t>(rows.size() - at, 65535);
    packed += static_cast<char>(at + n == rows.size());
    for (const std::size_t v : {n, ~n}) {
      packed += static_cast<char>(v & 0xFFU);
      packed += static_cast<char>((v >> 8U) & 0xFFU);
    }
    packed.append(rows, at, n);
    at += n;
  }
  packed += bigEndian((b << 16U) | a);
  out.write("\x89PNG\r\n\x1a\n", 8);
  writeChunk(out, "IHDR", bigEndian(static_cast<std::uint32_t>(width)) + bigEndian(static_cast<std::uint32_t>(height)) + std::string("\x08\0\0\0\0", 5));
  writeChunk(out, "IDAT", packed);
  writeChunk(out, "IEND", "");
}

SensorRecorder::SensorRecorder(AgentSim& agent, std::filesystem::path folder, std::ostream& truth) : folder_(std::move(folder)) {
  const Scenario& s = agent.scenario();
  open(imu_, "imu0", imuYaml(s.sensors),
       "#timestamp [ns],w_RS_S_x [rad s^-1],w_RS_S_y [rad s^-1],w_RS_S_z [rad s^-1],a_RS_S_x [m s^-2],a_RS_S_y [m s^-2],a_RS_S_z [m s^-2]");
  imu_.index << std::setprecision(9);
  truth << "# t x y z qx qy qz qw (north, east, down; body forward, right, down)\n" << std::setprecision(12);
  const double dt = 1.0 / s.sensors.imu_rate;
  const auto truth_every = std::max<std::int64_t>(1, std::llround(s.sensors.imu_rate / 20.0));
  SensorTap tap;
  tap.imu = [this, &agent, &truth, dt, truth_every](double t, const ImuSample& m) {
    imu_.index << nanoseconds(t);
    for (const Vec3& v : {m.gyro, m.accel}) imu_.index << ',' << v.x() << ',' << v.y() << ',' << v.z();
    imu_.index << '\n';
    if (++samples_ % truth_every != 0) return;
    const TruthState& x = agent.truth();  // already at the end of the sample's interval
    truth << t + 0.5 * dt << ' ' << x.p.x() << ' ' << x.p.y() << ' ' << x.p.z() << ' ' << x.q.x() << ' ' << x.q.y() << ' '
          << x.q.z() << ' ' << x.q.w() << '\n';
  };
  if (s.camera_flight) {
    open(camera_, "cam0", cameraYaml(s.sensors), "#timestamp [ns],filename");
    tap.frame = [this](double t, const GreyImage& image) {
      std::ofstream out = next(camera_, t, ".png");
      writePng(out, image);
      closeStream(out, "a camera frame");
    };
  }
  if (s.onboard_map || s.lidar_odometry) {
    open(lidar_, "lidar0", lidarYaml(s.sensors), "#timestamp [ns],filename");
    tap.turn = [this](double t, const std::vector<LidarReturn>& returns) {
      std::ofstream out = next(lidar_, t, ".pcd");
      out << "# .PCD v0.7\nVERSION 0.7\nFIELDS x y z time ring\nSIZE 4 4 4 4 2\nTYPE F F F F U\nCOUNT 1 1 1 1 1\nWIDTH " << returns.size()
          << "\nHEIGHT 1\nVIEWPOINT 0 0 0 1 0 0 0\nPOINTS " << returns.size() << "\nDATA binary\n";
      for (const LidarReturn& r : returns) {
        for (const double v : {r.p.x(), r.p.y(), r.p.z(), r.t}) put(out, static_cast<float>(v));
        put(out, static_cast<std::uint16_t>(r.ring));
      }
      closeStream(out, "a lidar turn");
    };
  }
  agent.setSensorTap(std::move(tap));
}

void SensorRecorder::open(Stream& stream, const char* name, const std::string& yaml, const char* columns) {
  stream.folder = folder_ / "mav0" / name;
  std::filesystem::create_directories(stream.folder);
  std::ofstream about(stream.folder / "sensor.yaml");
  about << yaml;
  closeStream(about, (stream.folder / "sensor.yaml").string());
  stream.index.open(stream.folder / "data.csv");
  stream.index << columns << '\n';
}

std::ofstream SensorRecorder::next(Stream& stream, double t, const char* suffix) {
  const std::string ns = std::to_string(nanoseconds(t));
  std::filesystem::create_directory(stream.folder / "data");
  stream.index << ns << ',' << ns << suffix << '\n';
  return std::ofstream(stream.folder / "data" / (ns + suffix), std::ios::binary);
}

void SensorRecorder::close() {
  for (Stream* stream : {&imu_, &camera_, &lidar_}) {
    if (stream->index.is_open()) closeStream(stream->index, (stream->folder / "data.csv").string());
  }
}

}  // namespace kestrel
