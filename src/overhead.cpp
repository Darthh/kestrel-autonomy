#include "kestrel/overhead.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstring>
#include <stdexcept>

namespace kestrel {

OverheadNet::OverheadNet(const std::string& file) {
  std::size_t at = 0;
  const auto take = [&](void* to, std::size_t bytes) {
    if (bytes > file.size() - at) throw std::runtime_error("the overhead network ends early");
    std::memcpy(to, file.data() + at, bytes);
    at += bytes;
  };
  while (at < file.size()) {
    std::array<std::int32_t, 4> head{};
    take(head.data(), sizeof head);
    const auto [in, out, stride, spacing] = head;
    const int before = layers_.empty() ? 3 : layers_.back().out;
    if (in != before || out < 1 || out > 256 || stride < 1 || stride > 2 || spacing < 1 || spacing > 4) throw std::runtime_error("damaged overhead network");
    Layer layer{in, out, stride, spacing, std::vector<float>(static_cast<std::size_t>(in * out * 9)), std::vector<float>(static_cast<std::size_t>(out))};
    take(layer.weights.data(), layer.weights.size() * sizeof(float));
    take(layer.constants.data(), layer.constants.size() * sizeof(float));
    layers_.push_back(std::move(layer));
  }
  if (layers_.empty()) throw std::runtime_error("empty overhead network");
}

std::vector<OverheadNet::Found> OverheadNet::find(const std::uint8_t* rgb, int width, int height, double sure) const {
  int w = width, h = height, stride = 1;
  std::vector<float> x(static_cast<std::size_t>(3 * w * h));
  for (int i = 0; i < w * h; ++i) {
    for (int c = 0; c < 3; ++c) x[static_cast<std::size_t>(c * w * h + i)] = static_cast<float>(rgb[3 * i + c]) / 255.0F - 0.5F;
  }
  for (const Layer& layer : layers_) {
    const int wide = (w - 1) / layer.stride + 1, high = (h - 1) / layer.stride + 1, d = layer.spacing;
    std::vector<float> y(static_cast<std::size_t>(layer.out * wide * high));
    for (int o = 0; o < layer.out; ++o) {
      float* to = &y[static_cast<std::size_t>(o * wide * high)];
      std::fill(to, to + wide * high, layer.constants[static_cast<std::size_t>(o)]);
      for (int i = 0; i < layer.in; ++i) {
        const float* from = &x[static_cast<std::size_t>(i * w * h)];
        for (int k = 0; k < 9; ++k) {
          const float weight = layer.weights[static_cast<std::size_t>((o * layer.in + i) * 9 + k)];
          const int down = (k / 3 - 1) * d, right = (k % 3 - 1) * d;
          // The columns whose neighbour lies in the picture; outside it is grey, which is 0.
          const int first = right < 0 ? (-right + layer.stride - 1) / layer.stride : 0;
          const int last = std::min(wide - 1, (w - 1 - std::max(0, right)) / layer.stride);
          for (int r = 0; r < high; ++r) {
            const int row = r * layer.stride + down;
            if (row < 0 || row >= h) continue;
            const float* line = from + row * w + right;
            float* sum = to + r * wide;
            for (int c = first; c <= last; ++c) sum[c] += weight * line[c * layer.stride];
          }
        }
      }
      if (&layer != &layers_.back()) {
        for (int k = 0; k < wide * high; ++k) to[k] = std::max(0.0F, to[k]);
      }
    }
    x = std::move(y);
    w = wide;
    h = high;
    stride *= layer.stride;
  }
  const int classes = layers_.back().out, cells = w * h;
  std::vector<float> best(static_cast<std::size_t>(cells));
  std::vector<int> kind(static_cast<std::size_t>(cells));
  for (int i = 0; i < cells; ++i) {
    for (int c = 0; c < classes; ++c) {
      const float score = x[static_cast<std::size_t>(c * cells + i)];
      if (c == 0 || score > best[static_cast<std::size_t>(i)]) best[static_cast<std::size_t>(i)] = score, kind[static_cast<std::size_t>(i)] = c;
    }
  }
  std::vector<Found> found;
  for (int r = 0; r < h; ++r) {
    for (int c = 0; c < w; ++c) {
      const float here = best[static_cast<std::size_t>(r * w + c)];
      const double score = 1.0 / (1.0 + std::exp(-static_cast<double>(here)));
      if (score < sure) continue;
      bool peak = true;  // among the 5 x 5 cells round it
      for (int j = std::max(0, r - 2); j <= std::min(h - 1, r + 2); ++j) {
        for (int i = std::max(0, c - 2); i <= std::min(w - 1, c + 2); ++i) peak = peak && best[static_cast<std::size_t>(j * w + i)] <= here;
      }
      if (peak) found.push_back({kind[static_cast<std::size_t>(r * w + c)], score, c * stride + 0.5 * (stride - 1), r * stride + 0.5 * (stride - 1)});
    }
  }
  return found;
}

}  // namespace kestrel
