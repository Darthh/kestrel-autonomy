#!/usr/bin/env bash
# PX4 SIH simulator + XRCE-DDS agent + Kestrel's PX4 bridge, then px4_sitl_check.py.
#   px4_sitl.sh <PX4-Autopilot folder> <colcon install folder>
set -eo pipefail  # no -u: ROS setup scripts read unset variables
PX4_DIR=$1
INSTALL=$2
BUILD=$PX4_DIR/build/px4_sitl_default
TEST_DIR=$(cd "$(dirname "$0")" && pwd)
LOGS=${LOGS:-/tmp/px4_sitl_logs}
mkdir -p "$LOGS"

MicroXRCEAgent udp4 -p 8888 > "$LOGS/agent.log" 2>&1 &
AGENT=$!
# rcS loads px4-rc.params from PATH. Scope the overrides to this SIH instance.
(cd "$BUILD/rootfs" && PATH="$TEST_DIR:$PATH" PX4_SYS_AUTOSTART=10040 HEADLESS=1 \
  exec stdbuf -oL -eL "$BUILD/bin/px4" -d "$BUILD/etc" > "$LOGS/px4.log" 2>&1) &
PX4_PID=$!
trap 'kill ${BRIDGE:-} "$PX4_PID" "$AGENT" 2>/dev/null || true' EXIT
sleep 15
"$BUILD/bin/px4-param" compare UXRCE_DDS_SYNCT 0 || { tail -60 "$LOGS/px4.log"; exit 1; }
source "$INSTALL/setup.bash"
ros2 run kestrel_ros px4_bridge_node > "$LOGS/bridge.log" 2>&1 &
BRIDGE=$!

status=0
python3 -u "$TEST_DIR/px4_sitl_check.py" "$BUILD/bin" || status=$?
echo "---- bridge.log (tail)"; tail -40 "$LOGS/bridge.log" || true
if [ $status -ne 0 ]; then
  echo "---- px4.log (tail)"; tail -60 "$LOGS/px4.log" || true
  echo "---- agent.log (tail)"; tail -20 "$LOGS/agent.log" || true
fi
exit $status
