#!/usr/bin/env bash
# Installs navigation programs of benchmarks/estimators.py on Ubuntu 24.04: benchmarks/estimators.sh FOLDER PROGRAM...
# Afterwards FOLDER/bin/python runs estimators.py with them.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$1" && to=$(cd "$1" && pwd)
shift
OPEN_VINS=69488123ed9362dd44b6f28e7f4680abbff1442b  # master of 2025-11-30

libraries() {
  sudo apt-get update -qq
  sudo apt-get install -y -qq --no-install-recommends libopencv-dev libceres-dev libboost-system-dev libboost-filesystem-dev libboost-thread-dev libboost-date-time-dev libeigen3-dev > /dev/null
}
if [ "$1" = libraries ]; then libraries; exit; fi

python3 -m venv "$to"
"$to/bin/pip" install --quiet numpy pyyaml pillow
for program in "$@"; do
  case $program in
    kiss_icp) "$to/bin/pip" install --quiet kiss-icp==1.3.0 ;;
    genz_icp) "$to/bin/pip" install --quiet genz-icp==0.3.2 ;;
    rko_lio) "$to/bin/pip" install --quiet rko-lio==0.4.3 ;;
    openvins)
      libraries
      git clone --quiet https://github.com/rpng/open_vins "$to/open_vins"
      git -C "$to/open_vins" checkout --quiet "$OPEN_VINS"
      cmake -S "$to/open_vins/ov_msckf" -B "$to/build" -DENABLE_ROS=OFF -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$to/openvins" > "$to/openvins.log" 2>&1 &&
        cmake --build "$to/build" --parallel "$(nproc)" >> "$to/openvins.log" 2>&1 && cmake --install "$to/build" >> "$to/openvins.log" 2>&1 || { tail -n 40 "$to/openvins.log"; exit 1; }
      cp -r "$to/open_vins/config/euroc_mav" "$to/openvins/config"  # its own settings for the EuRoC recordings
      lib=$(dirname "$(find "$to/openvins" -name 'libov_msckf_lib.so')")
      rm -rf "$to/open_vins" "$to/build"
      g++ -std=c++17 -O2 -DROS_AVAILABLE=0 "$here/openvins_run.cpp" -o "$to/openvins/openvins_run" -I"$to/openvins/include/open_vins" \
        $(pkg-config --cflags opencv4 eigen3) -L"$lib" -Wl,-rpath,"$lib" -lov_msckf_lib $(pkg-config --libs opencv4) -lceres -lglog -lboost_system -lboost_filesystem ;;
    *) echo "unknown program $program" >&2; exit 2 ;;
  esac
done
