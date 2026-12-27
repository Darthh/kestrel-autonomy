#pragma once

#include <array>
#include <deque>
#include <map>
#include <string>
#include <tuple>
#include <vector>

#include "kestrel/math.hpp"

namespace kestrel {

// The people a rescue has found, from the reports of several aircraft and sensors: the station's shared picture, or one aircraft's own.
// It uses geolocated detector reports only. A report is a track that its detector keeps up, so a new one replaces the last: counting each
// as new evidence would drive the uncertainty to zero.
class RescuePicture {
 public:
  enum class Sensor { Optical, Thermal };
  struct Report {
    int agent = 0;
    Sensor sensor = Sensor::Optical;
    int id = 0;  // the detector's own number for the track
    Vec2 p = Vec2::Zero();  // m north and east of the launch point
    Eigen::Matrix2d cov = Eigen::Matrix2d::Identity();
    int hits = 0;
    double time = 0.0, last = 0.0;  // when it was first and last detected
    double at = 0.0;                // the time that p and cov are for
    double received = 0.0;
  };
  // How the people move between looks: with the current, m/s north and east, and at random on foot, m²/s.
  RescuePicture(const Vec2& drift, double spread) : drift_(drift), spread_(spread) {}

  void add(Report report);  // ignored unless it was detected again since the last one
  void settle(double t);    // after the reports of a moment: keeps where the tracks that changed are now
  std::string json(double t) const;  // the tracks as they are at a later time

 private:
  struct Source {
    Report report;
    double age = 0.0, score = 0.0;
  };
  struct Track {
    std::vector<Report> reports;  // at most one from each sensor of each aircraft
    std::deque<std::array<double, 3>> history;  // time, north, east
    bool changed = false;
  };
  struct Estimate {
    Vec2 p = Vec2::Zero();
    Eigen::Matrix2d cov = Eigen::Matrix2d::Zero();
    double last = 0.0, score = 0.0;
    std::vector<Source> sources;
  };
  Source carry(const Report& r, double t) const;
  Estimate estimate(const Track& track, double t) const;
  std::size_t associate(const Report& r, double t);

  Vec2 drift_;
  double spread_;
  std::vector<Track> tracks_;
  std::map<std::tuple<int, Sensor, int>, std::size_t> owners_;
};

}  // namespace kestrel
