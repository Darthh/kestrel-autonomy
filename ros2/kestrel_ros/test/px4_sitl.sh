#!/usr/bin/env bash
# PX4 SIH simulator + XRCE-DDS agent + Kestrel's PX4 bridge, then px4_sitl_check.py.
#   px4_sitl.sh <PX4-Autopilot folder> <colcon install folder>
set -eo pipefail  # no -u: ROS setup scripts read unset variables
PX4_DIR=$1
INSTALL=$2
BUILD=$PX4_DIR/build/px4_sitl_default
LOGS=${LOGS:-/tmp/px4_sitl_logs}
mkdir -p "$LOGS"

MicroXRCEAgent udp4 -p 8888 > "$LOGS/agent.log" 2>&1 &
AGENT=$!
(cd "$BUILD/rootfs" && PX4_SYS_AUTOSTART=10040 HEADLESS=1 "$BUILD/bin/px4" -d "$BUILD/etc" > "$LOGS/px4.log" 2>&1) &
PX4_PID=$!
sleep 15
# SIH's airframe enables external-vision fusion by default; keep EKF2 off Kestrel until the
# check has compared the two estimates, so a settling bridge cannot fail PX4's preflight checks.
"$BUILD/bin/px4-param" set EKF2_EV_CTRL 0
# The check denies GPS mid-flight, and SITL keeps parameters between runs: start with GPS.
"$BUILD/bin/px4-param" set SIM_GPS_USED 10
source "$INSTALL/setup.bash"
ros2 run kestrel_ros px4_bridge_node > "$LOGS/bridge.log" 2>&1 &
BRIDGE=$!

status=0
python3 "$(dirname "$0")/px4_sitl_check.py" "$BUILD/bin" || status=$?
kill $BRIDGE $PX4_PID $AGENT 2>/dev/null || true
if [ $status -ne 0 ]; then
  echo "---- px4.log (tail)"; tail -60 "$LOGS/px4.log" || true
  echo "---- bridge.log (tail)"; tail -30 "$LOGS/bridge.log" || true
  echo "---- agent.log (tail)"; tail -20 "$LOGS/agent.log" || true
fi
exit $status
