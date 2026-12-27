#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace kestrel {

// Finds aircraft on the ground in a downward camera's picture with a small convolutional network. tools/train_overhead.py trains it and
// describes its file.
class OverheadNet {
 public:
  struct Found {
    int kind = 0;        // its place in overhead.json's list of classes
    double score = 0.0;  // 0 to 1
    double x = 0.0, y = 0.0;  // pixels from the left and the top
  };
  // Throws std::runtime_error if the file is damaged.
  explicit OverheadNet(const std::string& file);
  // Colours are red, green and blue bytes, row by row from the top. Returns what scores at least `sure`, one for each peak.
  std::vector<Found> find(const std::uint8_t* rgb, int width, int height, double sure) const;

 private:
  struct Layer {
    int in = 0, out = 0, stride = 1, spacing = 1;
    std::vector<float> weights, constants;
  };
  std::vector<Layer> layers_;
};

}  // namespace kestrel
