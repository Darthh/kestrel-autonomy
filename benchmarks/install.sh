#!/bin/bash
# Installs one simulator on Ubuntu 24.04 and notes what that took: seconds, megabytes on disk, and the version.
#   benchmarks/install.sh OUT kestrel|rotorpy|px4|airsim
# These are the shortest ways found that need no screen, graphics card or account.
set -euo pipefail
out=$1 name=$2
AIRSIM_COMMIT=c229568e71535939e29313bfd5626e5bdd76e098  # main on 2026-12-24: v1.1.0's runtime counts only the root link's mass
AIRSIM=${AIRSIM:-$HOME/airsim}  # sources and build, 2 GB; what flies is copied to $AIRSIM-runtime
used() { sync; df --output=used -m / | tail -1; }
mkdir -p "$out"
before=$(used)
SECONDS=0
case $name in
  kestrel)
    label=Kestrel
    pip3 install --break-system-packages --quiet pybind11 numpy pyyaml pillow pymavlink
    cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DKESTREL_BUILD_TESTS=OFF -DKESTREL_PYTHON=ON > /dev/null
    cmake --build build --parallel 4 --target kestrel_sim kestrel_py > /dev/null
    version=$(git rev-parse --short=12 HEAD) ;;
  rotorpy)
    label=RotorPy
    pip3 install --break-system-packages --quiet "$ROTORPY"
    version=${ROTORPY#*==} ;;
  px4)
    label=PX4-Gazebo
    docker pull -q "$PX4_IMAGE"
    version="PX4 $(sed 's/.*:\(v[0-9.]*\)@.*/\1/' <<< "$PX4_IMAGE"), Gazebo $(docker run --rm --entrypoint dpkg-query "$PX4_IMAGE" -W -f '${Version}' libgz-sim8 | cut -d- -f1)" ;;
  airsim)
    label=ProjectAirSim
    sudo apt-get update -qq
    sudo apt-get install -y -qq --no-install-recommends build-essential rsync clang-18 libc++-18-dev libc++abi-18-dev ninja-build libeigen3-dev > /dev/null
    sudo ln -sf /usr/bin/clang-18 /usr/bin/clang-13
    sudo ln -sf /usr/bin/clang++-18 /usr/bin/clang++-13
    git clone -q --filter=blob:none https://github.com/iamaisim/ProjectAirSim.git "$AIRSIM"
    git -C "$AIRSIM" checkout -q "$AIRSIM_COMMIT"
    (cd "$AIRSIM" && ./build.sh simlibs_release > build.txt 2>&1) || { tail -50 "$AIRSIM/build.txt"; exit 1; }
    pip3 install --break-system-packages --quiet "$AIRSIM/client/python/projectairsim"
    version="main at ${AIRSIM_COMMIT:0:10}" ;;
esac
seconds=$SECONDS
disk=$(($(used) - before))
echo "{\"simulator\":\"$label\",\"case\":\"install\",\"columns\":[\"seconds\",\"disk_mb\"],\"version\":\"$version\",\"rows\":[[$seconds,$disk]]}" | tee "$out/$label.install.json"
if [ "$name" = airsim ]; then
  mkdir -p "$AIRSIM-runtime"
  cp "$AIRSIM"/build/linux64/system/Release/samples/projectairsim_runtime/{projectairsim-runtime,libJSBSim.so} "$out/$label.install.json" "$AIRSIM-runtime"
  cp -r "$AIRSIM/client/python/projectairsim" "$AIRSIM-runtime/client"
fi
