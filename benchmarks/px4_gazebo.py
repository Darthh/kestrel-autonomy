"""PX4's own autopilot in Gazebo on the survey: EKF2, its navigator and its controllers on the stock x500.

    python benchmarks/px4_gazebo.py OUT survey|survey_fast
    python benchmarks/px4_gazebo.py OUT gps_loss [--seed N] [--lens-cover 60-70] [--stale-window 90-100] [--relocalize-at 80]

Needs Docker, pymavlink and pyulog. Runs the px4io/px4-sitl-gazebo image named in IMAGE, headless and with nothing changed but the
wind, the cruise speed and, for a GPS loss, the camera's velocity that both autopilots are given. The truth is what Gazebo
tells PX4's own log.
"""
import argparse
import math
import os
import subprocess
import tempfile
import time
from collections import deque
from pathlib import Path

os.environ["MAVLINK20"] = "1"
import numpy as np  # noqa: E402
from pymavlink import mavutil  # noqa: E402

from flights import KM, KT, MISSION, matrix, save  # noqa: E402

IMAGE = "px4io/px4-sitl-gazebo:v1.18.0@sha256:3b8c020d54dc23f508e90ba39566611a2606138aface2a6404991648382e1a52"
S, LOSS = MISSION["survey"], MISSION["gps_loss"]
CAMERA = LOSS["camera_velocity"]
EARTH = 6371000.0  # m, PX4's own
mav = mavutil.mavlink
NAME = "benchmark-px4"


def docker(*args, **kw):
    return subprocess.run(["docker", *args], capture_output=True, text=True, **kw)


def start(folder, speed):
    """PX4 and Gazebo in one container, in PX4's default world with a steady wind added."""
    world = docker("run", "--rm", "--entrypoint", "cat", IMAGE, "/opt/px4-gazebo/share/gz/worlds/default.sdf", check=True).stdout.lstrip("\ufeff")
    world = world.replace('<world name="default">', f'<world name="survey"><wind><linear_velocity>{S["wind_toward_east_m_s"]} 0 0</linear_velocity></wind>', 1)
    assert "<wind>" in world, "PX4's default world has changed"
    path = Path(folder) / "survey.sdf"
    path.write_text(world, encoding="utf-8")
    path.chmod(0o644)
    settings = {"MPC_XY_CRUISE": S["speed_m_s"], "NAV_DLL_ACT": 0, "NAV_RCL_ACT": 0, "COM_RC_IN_MODE": 4, "COM_LOW_BAT_ACT": 0,
                "EKF2_EV_CTRL": 4, "EKF2_EV_DELAY": 1000 * CAMERA["delay_s"], "EKF2_EVV_NOISE": CAMERA["noise_m_s"]}
    env = {"HEADLESS": "1", "PX4_SIM_MODEL": "gz_x500", "PX4_GZ_WORLD": "survey", "PX4_SIM_SPEED_FACTOR": speed,
           **{f"PX4_PARAM_{k}": v for k, v in settings.items()}}
    docker("rm", "-f", NAME)
    docker("run", "-d", "--name", NAME, "--network", "host", "-v", f"{path}:/opt/px4-gazebo/share/gz/worlds/survey.sdf:ro",
           *[x for k, v in env.items() for x in ("-e", f"{k}={v}")], IMAGE, "-d", check=True)


class Pilot:
    """The ground side of PX4's onboard MAVLink link."""

    def __init__(self, seed, camera, lens_cover=None, stale_window=None, relocalize_at=None):
        self.link = mavutil.mavlink_connection("udpin:0.0.0.0:14540", source_system=255)
        self.t = self.beat = 0.0
        self.position, self.armed, self.reached, self.text = None, False, -1, []
        self.rng = np.random.default_rng(seed)
        self.bias = self.rng.normal(0, CAMERA["bias_m_s"], 3)
        self.scale = 1 + self.rng.normal(0, CAMERA["scale"])
        self.camera, self.queue, self.shot = camera, deque(), -1.0
        self.lens_cover, self.stale_window, self.relocalize_at = lens_cover, stale_window, relocalize_at
        self.reset_counter = 0
        self.relocalized = False

    def pump(self, seconds, until=lambda: False):
        """Listen until something is true, or for this many seconds of the wall clock."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if until():
                return True
            if time.monotonic() - self.beat > 0.5:
                self.beat = time.monotonic()
                self.link.mav.heartbeat_send(mav.MAV_TYPE_GCS, mav.MAV_AUTOPILOT_INVALID, 0, 0, mav.MAV_STATE_ACTIVE)
            m = self.link.recv_match(blocking=True, timeout=0.02)
            if m is None or m.get_srcSystem() != 1:
                continue
            kind = m.get_type()
            if hasattr(m, "time_boot_ms"):
                self.t = max(self.t, m.time_boot_ms / 1e3)
            if kind == "HIL_STATE_QUATERNION":
                self.see(m)
            elif kind == "LOCAL_POSITION_NED":
                self.position = m.x, m.y, m.z
            elif kind == "HEARTBEAT" and m.autopilot == mav.MAV_AUTOPILOT_PX4:
                self.armed = bool(m.base_mode & mav.MAV_MODE_FLAG_SAFETY_ARMED)
            elif kind == "MISSION_ITEM_REACHED":
                self.reached = max(self.reached, m.seq)
            elif kind == "STATUSTEXT":
                self.text.append(f"{self.t:.1f} {m.text}")
                print(self.text[-1], flush=True)
        return until()

    def _in_window(self, window, now):
        return window is not None and window[0] <= now < window[1]

    def see(self, m):
        """The camera: the true velocity in the body frame with Kestrel's error model, sent on after its delay."""
        now = self.t  # the message's own time is always zero
        covered = self._in_window(self.lens_cover, now)
        stale = self._in_window(self.stale_window, now)
        if self.relocalize_at is not None and not self.relocalized and now >= self.relocalize_at:
            self.reset_counter = (self.reset_counter + 1) % 256
            self.relocalized = True
        if self.camera and now - self.shot >= 1 / CAMERA["hz"] - 1e-3:
            step = min(now - self.shot, 1.0) if self.shot >= 0 else 0.0
            keep = math.exp(-step / CAMERA["bias_time_s"])
            self.bias = keep * self.bias + self.rng.normal(0, CAMERA["bias_m_s"] * math.sqrt(1 - keep * keep), 3)
            self.shot = now
            v = matrix(m.attitude_quaternion).T @ (np.array([m.vx, m.vy, m.vz]) / 100)
            sample = self.scale * v + self.bias + self.rng.normal(0, CAMERA["noise_m_s"], 3)
            extra_delay = 0.7 if stale else 0.0
            quality = 0 if covered else (10 if stale else max(1, min(100, round(100 * (1.0 - min(0.8, CAMERA["noise_m_s"]))))))
            self.queue.append((now, now + CAMERA["delay_s"] + extra_delay, sample, quality))
        while self.queue and self.queue[0][1] <= now:
            cap_t, _, v, quality = self.queue.popleft()
            if max(0.0, now - cap_t) > 0.5:
                quality = 0
            nan = float("nan")
            spread = [nan] * 21
            spread[0] = spread[6] = spread[11] = CAMERA["noise_m_s"]**2
            self.link.mav.odometry_send(int(cap_t * 1e6), mav.MAV_FRAME_LOCAL_FRD, mav.MAV_FRAME_BODY_FRD, nan, nan, nan, [nan] * 4, *v, nan, nan, nan,
                                        [nan] * 21, spread, self.reset_counter, mav.MAV_ESTIMATOR_TYPE_VISION, quality)

    def command(self, number, *params, tries=20):
        for _ in range(tries):
            self.link.mav.command_long_send(1, 1, number, 0, *params, *[0.0] * (7 - len(params)))
            self.pump(1.0, lambda: (a := self.link.messages.get("COMMAND_ACK")) is not None and a.command == number)
            answer = self.link.messages.pop("COMMAND_ACK", None)
            if answer is not None and answer.command == number and answer.result == mav.MAV_RESULT_ACCEPTED:
                return
            self.pump(1.0)
        raise RuntimeError(f"PX4 refused command {number}: {answer}")

    def wait(self, kind, seconds=10):
        self.link.messages.pop(kind, None)
        if not self.pump(seconds, lambda: kind in self.link.messages):
            raise TimeoutError(f"no {kind} from PX4")
        return self.link.messages.pop(kind)

    def upload(self, origin):
        """Climb over the pad, then the corners, then hold."""
        def place(n, e):
            return round((origin[0] + math.degrees(n / EARTH)) * 1e7), round((origin[1] + math.degrees(e / EARTH / math.cos(math.radians(origin[0])))) * 1e7)
        items = [(mav.MAV_CMD_NAV_TAKEOFF, 0.0, 0.0, *place(0, 0))] + [(mav.MAV_CMD_NAV_WAYPOINT, 0.0, S["reached_m"], *place(n, e)) for n, e in S["waypoints"]]
        items.append((mav.MAV_CMD_NAV_LOITER_UNLIM, 0.0, 0.0, *place(*S["waypoints"][-1])))
        self.link.mav.mission_count_send(1, 1, len(items), mav.MAV_MISSION_TYPE_MISSION)
        sent = -1
        while sent < len(items) - 1:
            sent = self.wait("MISSION_REQUEST_INT").seq
            number, hold, radius, lat, lon = items[sent]
            self.link.mav.mission_item_int_send(1, 1, sent, mav.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT, number, 0, 1, hold, radius, 0.0, float("nan"),
                                                lat, lon, S["height_m"], mav.MAV_MISSION_TYPE_MISSION)
        assert self.wait("MISSION_ACK").type == mav.MAV_MISSION_ACCEPTED, "PX4 refused the mission"
        return len(items) - 2  # the last corner's number


def set_integer(pilot, name, value):
    as_float = mavutil.mavlink.struct.unpack("<f", mavutil.mavlink.struct.pack("<i", value))[0]  # how PX4 sends integers
    pilot.link.mav.param_set_send(1, 1, name.encode(), as_float, mav.MAV_PARAM_TYPE_INT32)


def _parse_window(text):
    if not text:
        return None
    a, _, b = text.partition("-")
    return float(a), float(b)


def vision_health(log, lens_cover=None, stale_window=None):
    """Report whether PX4 fused EV velocity, rejected stale/covered frames, and recovered."""
    flags = log["estimator_status_flags"]
    t = flags["timestamp"] / 1e6
    ev = np.asarray(flags["cs_ev_vel"], dtype=float)
    out = {"ev_mean": float(ev.mean())}
    for name, win in (("lens_cover", lens_cover), ("stale_window", stale_window)):
        if win is not None:
            during = (t >= win[0]) & (t < win[1])
            after = t >= win[1]
            out[f"{name}_ev_during"] = float(ev[during].mean()) if np.any(during) else None
            out[f"{name}_ev_after"] = float(ev[after].mean()) if np.any(after) else None
    return out


def read_log(path, origin, camera, lens_cover=None, stale_window=None):
    """Truth, estimate and rotor energy from PX4's log, in metres from the world's origin, and what PX4 made of the camera."""
    from pyulog import ULog
    log = {d.name: d.data for d in ULog(str(path)).data_list if d.multi_id == 0}
    health = None
    if camera:  # or the flight would say nothing about flying on it
        health = vision_health(log, lens_cover=lens_cover, stale_window=stale_window)
        assert health["ev_mean"] > 0.5, "PX4 did not use the camera's velocity"
    truth, guess, motors = log["vehicle_local_position_groundtruth"], log["vehicle_local_position"], log["actuator_motors"]
    t = truth["timestamp"] / 1e6
    move = {"x": math.radians(1) * EARTH, "y": math.radians(1) * EARTH * math.cos(math.radians(origin[0]))}

    def across(name, data, axis, ref, base):  # each log's own origin, moved to the world's
        shift = (np.nanmedian(data[ref][-50:]) - base) * move[axis]
        return np.interp(t, data["timestamp"] / 1e6, data[axis]) + shift
    speeds = 150 + 850 * np.nan_to_num(np.column_stack([motors[f"control[{i}]"] for i in range(4)]))  # rad/s, SIM_GZ_EC_MIN and MAX
    tm = motors["timestamp"] / 1e6
    watts = KM * KT * (np.where(speeds > 150, speeds, 0)**3).sum(1)
    used = np.concatenate([[0], np.cumsum(np.diff(tm) * (watts[1:] + watts[:-1]) / 2)]) / 3600
    height = np.interp(t, guess["timestamp"] / 1e6, guess["z"])
    height += (truth["z"][:50].mean() - height[:50].mean())
    return np.column_stack([t, across("truth", truth, "x", "ref_lat", origin[0]), across("truth", truth, "y", "ref_lon", origin[1]), truth["z"] - truth["z"][:50].mean(),
                            across("guess", guess, "x", "ref_lat", origin[0]), across("guess", guess, "y", "ref_lon", origin[1]), height,
                            np.interp(t, tm, used)]), health


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("case", choices=("survey", "gps_loss", "survey_fast"))
    parser.add_argument("--seed", type=int, default=None, help="of the camera's errors (default 1)")
    parser.add_argument("--lens-cover", default=None, help="START-END seconds where vision quality drops to 0")
    parser.add_argument("--stale-window", default=None, help="START-END seconds where frames arrive >0.5 s late")
    parser.add_argument("--relocalize-at", type=float, default=None, help="seconds at which reset_counter increments")
    args = parser.parse_args()
    if args.case != "gps_loss" and any(v is not None for v in (args.seed, args.lens_cover, args.stale_window, args.relocalize_at)):
        parser.error(f"{args.case} flies without the camera, so --seed, --lens-cover, --stale-window and --relocalize-at need gps_loss")
    seed = 1 if args.seed is None else args.seed
    lens_cover = _parse_window(args.lens_cover)
    stale_window = _parse_window(args.stale_window)
    speed = 100 if args.case == "survey_fast" else 1
    lost = done = None
    with tempfile.TemporaryDirectory() as folder:
        start(folder, speed)
        try:
            pilot = Pilot(seed, camera=args.case == "gps_loss",
                          lens_cover=lens_cover, stale_window=stale_window, relocalize_at=args.relocalize_at)
            assert pilot.pump(120, lambda: pilot.position is not None), "no position from PX4"
            for message in (mav.MAVLINK_MSG_ID_HIL_STATE_QUATERNION, mav.MAVLINK_MSG_ID_ATTITUDE):
                pilot.command(mav.MAV_CMD_SET_MESSAGE_INTERVAL, message, 10000)  # 100 a second
            state = pilot.wait("HIL_STATE_QUATERNION")
            origin = (47.397971057728974, 8.546163739800146)  # PX4's default world
            assert abs(state.lat / 1e7 - origin[0]) < 1e-3, f"the world's origin has moved: {state.lat / 1e7} {state.lon / 1e7}"
            pilot.pump(25 / speed + 5)  # EKF2 settles
            last = pilot.upload(origin)
            pilot.command(mav.MAV_CMD_DO_SET_MODE, 1, 4, 4)  # custom mode: auto, mission
            pilot.command(mav.MAV_CMD_COMPONENT_ARM_DISARM, 1)
            assert pilot.pump(10, lambda: pilot.armed), "PX4 did not arm"
            began, wall = pilot.t, time.monotonic()
            if args.case == "gps_loss":
                assert pilot.pump(120, lambda: pilot.reached >= LOSS["after_waypoint"]), "never reached the corner where GPS goes"
                set_integer(pilot, "SIM_GPS_USED", 0)
                lost = pilot.t
                print(f"{lost:.1f} GPS taken away", flush=True)
            if pilot.pump(240, lambda: pilot.reached >= last or not pilot.armed) and pilot.reached >= last:
                done = pilot.t
            factor = (pilot.t - began) / (time.monotonic() - wall)
            print(f"done {done}, {factor:.2f} x real time", flush=True)
            pilot.pump(12)
        finally:
            log = Path(folder) / "flight.ulg"
            docker("stop", "-t", "10", NAME)
            print(docker("logs", "--tail", "60", NAME).stdout[-3000:])
            docker("start", NAME)
            found = docker("exec", NAME, "sh", "-c", "ls -S $(find / -name '*.ulg' -not -path '/proc/*' 2>/dev/null) | head -1").stdout.strip()
            docker("cp", f"{NAME}:{found}", str(log))
            docker("rm", "-f", NAME)
        args.out.mkdir(parents=True, exist_ok=True)
        case = args.case if args.case != "gps_loss" else f"gps_loss-seed{seed}"
        (args.out / f"PX4-Gazebo.{case}.ulg").write_bytes(log.read_bytes())
        rows, vision = read_log(log, origin, args.case == "gps_loss", lens_cover=lens_cover, stale_window=stale_window)
    windows = {}
    if lens_cover or stale_window:  # the share of the time that PX4 fused the camera's velocity, during and after each
        windows["vision"] = vision
        print("PX4 on the camera:", vision, flush=True)
    every = 0.5 if lost else 0.2
    keep = np.unique(np.searchsorted(rows[:, 0], np.arange(rows[0, 0], rows[-1, 0], every)))
    save(args.out, "PX4-Gazebo", case, ["t", "n", "e", "d", "en", "ee", "ed", "wh"], rows[keep].round(3).tolist(), gps_lost_s=lost, done_s=done,
         outcome="reached the last corner" if done else "did not finish", events=pilot.text[-40:], times_real_time=round(factor, 2), **windows)


if __name__ == "__main__":
    main()
