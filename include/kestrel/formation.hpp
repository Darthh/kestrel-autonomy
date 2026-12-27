#pragma once

#include <string>
#include <vector>

#include "kestrel/math.hpp"

namespace kestrel {

// A team flying a route in a fixed shape, each drone working out its own place from what the others radio.
struct FormationSpec {
  std::string shape = "wedge";  // wedge | line | column | circle
  double spacing = 25.0;        // m between neighbours in it
  double speed = 6.0;           // m/s along the route
  std::vector<Vec2> route;      // north, east; two points or more
};

// Place `slot` of `count` in the shape: m forward of and to the right of its middle.
Vec2 formationSlot(const FormationSpec& spec, int slot, int count);

// One drone's part in it. There is no leader: every drone carries the same reference point along the route,
// keeps pace with the others' and slows down for whoever has fallen behind. A drone not heard for a while,
// or that says it is leaving, is counted out, and the rest close up.
class FormationPilot {
 public:
  struct Message {
    int from = -1;
    double t = 0.0;         // s, when it was sent
    double progress = 0.0;  // m, its reference point along the route
    double behind = 0.0;    // m it is from its own place
    bool here = false;      // in the air and taking part
  };

  FormationPilot(int id, int team, FormationSpec spec);

  void hear(const Message& m);
  // Moves the reference on by dt and gives the velocity (north, east) that takes the drone, now at `at`, to its
  // place and keeps it there. `here` as in Message.
  Vec2 fly(double t, double dt, const Vec2& at, bool here);
  Message message(double t) const { return {id_, t, progress_, behind_, here_}; }

  bool finished() const { return progress_ >= length_; }  // the reference is at the end of the route
  int slot() const { return slot_; }                      // its place now, -1 if it takes no part
  int count() const { return count_; }                    // drones it counts
  Vec2 place() const { return place_; }                   // where it should be
  double progress() const { return progress_; }
  // The route's point and heading (rad) `s` metres along it. The heading swings round over a stretch about each corner.
  Vec2 at(double s) const;
  double heading(double s) const;

  static constexpr double kSilent = 3.0;  // s without a word before a drone is counted out

 private:
  bool counts(const Message& m, double t) const { return m.here && t - m.t <= kSilent; }
  FormationSpec spec_;
  int id_;
  std::vector<double> along_;  // m, each corner of the route from its start
  double length_ = 0.0, swing_ = 1.0;
  std::vector<Message> heard_;
  double progress_ = 0.0, behind_ = 0.0;
  bool here_ = false;
  int slot_ = -1, count_ = 0;
  Vec2 place_ = Vec2::Zero();
};

}  // namespace kestrel
