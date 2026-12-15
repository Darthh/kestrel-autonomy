// kestrel_logdiff: compare two binary telemetry logs (kestrel_sim --log) and report the first
// record and field where they part by more than a tolerance.
//
//   kestrel_logdiff runs/a/telemetry.klog runs/b/telemetry.klog --tol 1e-6
//
// Exit 0 if they agree, 1 at a divergence, 2 on bad input.

#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>

#include "kestrel/telemetry_log.hpp"

using namespace kestrel;

namespace {

TelemetryLog load(const std::string& path) {
  std::ifstream in(path, std::ios::binary);
  if (!in) throw std::runtime_error("cannot read " + path);
  return readLog(in);
}

}  // namespace

int main(int argc, char** argv) {
  try {
    std::string paths[2];
    int given = 0;
    double tolerance = 0.0;
    for (int i = 1; i < argc; ++i) {
      const std::string arg = argv[i];
      if (arg == "--tol" && i + 1 < argc) {
        tolerance = std::stod(argv[++i]);
      } else if (!arg.empty() && arg[0] != '-' && given < 2) {
        paths[given++] = arg;
      } else {
        throw std::runtime_error("usage: kestrel_logdiff <a.klog> <b.klog> [--tol X]");
      }
    }
    if (given != 2) throw std::runtime_error("usage: kestrel_logdiff <a.klog> <b.klog> [--tol X]");
    const TelemetryLog a = load(paths[0]);
    const TelemetryLog b = load(paths[1]);
    const Divergence d = firstDivergence(a, b, tolerance);
    if (!d.found) {
      std::cout << "identical within " << tolerance << " over " << a.records.size() << " records\n";
      return 0;
    }
    std::cout << "first divergence at record " << d.record << " (t = " << d.t << " s): " << d.field << " = " << d.a
              << " vs " << d.b << "\n";
    return 1;
  } catch (const std::exception& e) {
    std::cerr << "kestrel_logdiff: " << e.what() << "\n";
    return 2;
  }
}
