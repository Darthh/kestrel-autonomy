#pragma once

#include <array>
#include <optional>
#include <string>
#include <utility>
#include <vector>

// Mission Commander: what an operator asks for, typed or chosen, as the numbers of a plan that the station then checks and flies.
namespace kestrel::commander {

using Rect = std::array<double, 4>;  // south, west, north, east: m

// What a typed order sets. Settings that it does not mention are absent.
struct Order {
  std::optional<std::string> goal;  // "search", "monitor", "inspect", "rescue", "maintain" or "terrain"
  std::optional<Rect> area;
  std::optional<double> minutes, coverage, reserve, count, alt;
  std::vector<std::pair<std::string, std::string>> read;  // each setting read, for the operator to check: name and value
  std::vector<std::string> kept;                          // the settings left as they were
  std::vector<std::string> unread;                        // the operator's own words that set nothing
  std::vector<std::string> clashes;                       // settings given two different values, so left as they were
  std::string json() const;
};

// Reads a typed order (UTF-8) against the drawn survey area. It is matched against a fixed list of phrases. There is no language model
// and nothing is guessed: words outside the list are handed back, and so is a number whose meaning the words around it change ("at 60 m
// spacing", "at least 20 minutes").
Order readOrder(const std::string& text, const Rect& area);

struct Objective {
  std::string goal;
  double minutes = 0.0;   // the work window from launch
  double coverage = 0.0;  // %, the goal
};
// How a survey is flown so that its camera strips meet an objective.
struct Sweep {
  double count = 1.0;  // aircraft
  double alt = 0.0;    // m
  double spacing = 0.0;
  double passes = 1.0;
};
// For an area, the aircraft and altitude drawn, how far one sees (1: clear), and how high the ground rises above the launch point.
Sweep sweepFor(const Objective& objective, const Rect& area, double count, double alt, double visibility, double relief);

}  // namespace kestrel::commander
