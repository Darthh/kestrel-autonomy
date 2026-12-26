"""Local simulator backends. No physical interfaces or remote addresses."""
from __future__ import annotations

import json
import math
import os
import random
import select
import shutil
import socket
import struct
import subprocess
import time
from pathlib import Path

from pymavlink.dialects.v20 import common as mav

LOCAL = "127.0.0.1"
LAT, LON, ALT = 47.397742, 8.545594, 488.
M_PER_DEG = math.pi * 6371000 / 180
M_PER_LON = M_PER_DEG * math.cos(math.radians(LAT))
ARDU_RATE = 1000
ORDER = (0, 3, 1, 2)  # quad X outputs to Kestrel, clockwise from front right


def coords(position):
    n, e, d = position
    return round(1e7*(LAT+n/M_PER_DEG)), round(1e7*(LON+e/M_PER_LON)), round(1e3*(ALT-d))


def servo_packet(packet):
    if len(packet) not in (40, 72):
        raise ValueError("invalid servo packet length")
    magic, hz, frame, *pwm = struct.unpack("<HHI16H" if len(packet) == 40 else "<HHI32H", packet)
    if magic != (18458 if len(pwm) == 16 else 29569) or not hz:
        raise ValueError("invalid ArduPilot frame")
    thrust = []
    for i in ORDER:
        if pwm[i] > 2200:
            raise ValueError("invalid motor value")
        thrust.append(max(0., min(1., (pwm[i]-1000)/1000)))
    return frame, thrust


def json_state(t, sample, pad):
    n, e, d = sample["truth"]
    row = {"timestamp": t, "imu": {"gyro": sample["gyro"], "accel_body": sample["accel"]},
           "position": [n-pad[0], e-pad[1], d], "velocity": sample["velocity"],
           "quaternion": sample["quaternion"]}
    return ("\n"+json.dumps(row, separators=(",", ":"), allow_nan=False)+"\n").encode()


def hil_frames(codec, tick, sample, noise):
    """250 Hz IMU and pressure, 5 Hz GPS, 25 Hz reference attitude."""
    usec = tick * 4000
    w, x, y, z = sample["quaternion"]
    # NED magnetic field near the simulated origin, rotated into body axes.
    a, b, c = .2135, .0123, .4308
    angle = -sample.get("mag_disturbance", 0.)
    a, b = a*math.cos(angle)-b*math.sin(angle), a*math.sin(angle)+b*math.cos(angle)
    mag = (a*(1-2*(y*y+z*z)) + 2*b*(x*y+w*z) + 2*c*(x*z-w*y),
           2*a*(x*y-w*z) + b*(1-2*(x*x+z*z)) + 2*c*(y*z+w*x),
           2*a*(x*z+w*y) + 2*b*(y*z-w*x) + c*(1-2*(x*x+y*y)))
    mag = [v+noise.gauss(0, .008) for v in mag]
    alt = ALT - sample["truth"][2] + noise.gauss(0, .35)
    alt = ALT + sample["baro"] if sample.get("baro_frozen") else alt + sample.get("baro_bias", 0.)
    pressure = 1013.25*(1-2.25577e-5*alt)**5.25588
    yield codec.hil_sensor_encode(usec, *sample["accel"], *sample["gyro"], *mag, pressure,
                                  0., alt, 15.-.0065*alt, 0x1BFF if sample.get("mag_valid", True) else 0x1A3F)
    v = [round(100*u) for u in sample["velocity"]]
    if tick % 50 == 0 and sample["gps_valid"]:
        course = round(math.degrees(math.atan2(v[1], v[0])) * 100) % 36000
        yield codec.hil_gps_encode(usec, 3, *coords(sample["gps"]), 30, 50, round(math.hypot(*v[:2])),
                                   *v, course, 12)
    if tick % 10 == 0:
        accel = [max(-32768, min(32767, round(1000*g/9.80665))) for g in sample["accel"]]
        yield codec.hil_state_quaternion_encode(usec, sample["quaternion"], *sample["gyro"],
                                                *coords(sample["truth"]), *v, 0, 0, *accel)


def bind(stack, port, kind=socket.SOCK_DGRAM):
    endpoint = stack.enter_context(socket.socket(socket.AF_INET, kind))
    # On Linux a simulator that closes first can leave the local port in TIME_WAIT.
    # Allow an immediate restart without sharing any live listener or UDP telemetry port.
    if kind == socket.SOCK_STREAM and os.name == "posix":
        endpoint.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    endpoint.bind((LOCAL, port))
    endpoint.settimeout(10)
    return endpoint


def launch(stack, cmd, folder, **env):
    log = stack.enter_context((folder / "process.log").open("w"))
    proc = subprocess.Popen(cmd, cwd=folder, stdout=log, stderr=subprocess.STDOUT,
                            env={**os.environ, **env}, start_new_session=True)

    def stop():
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
    stack.callback(stop)
    return proc


class ArduPilot:
    def __init__(self, stack, binary, folder, index, pad, port):
        self.link = bind(stack, 9002 + 10*index)
        self.pad = pad
        self.last = self.reply = self.peer = None
        params = folder / "quad.parm"
        params.write_text("FRAME_CLASS 1\nFRAME_TYPE 1\nMOT_PWM_MIN 1000\nMOT_PWM_MAX 2000\n"
                          "MOT_THST_EXPO 0\nMOT_THST_HOVER 0.45\nSCHED_LOOP_RATE 250\n"
                          "RC1_MIN 1000\nRC1_MAX 2000\nRC2_MIN 1000\nRC2_MAX 2000\n"
                          "RC3_MIN 1000\nRC3_MAX 2000\nRC4_MIN 1000\nRC4_MAX 2000\n"
                          "SR0_POSITION 10\nSR0_EXT_STAT 2\n", encoding="ascii")
        lat, lon, _ = coords((*pad, 0))
        self.process = launch(stack, [str(Path(binary).resolve()), "--model", "JSON:"+LOCAL, "--instance",
                              str(index), "--sysid", str(index+1), "--home", f"{lat/1e7},{lon/1e7},{ALT},0",
                              "--speedup", "10", "--rate", str(ARDU_RATE), "--defaults", str(params),
                              "--serial0", f"udpclient:{LOCAL}:{port}"], folder)

    def motors(self):
        deadline = time.monotonic()+5
        while time.monotonic() < deadline:
            self.link.settimeout(max(.001, deadline-time.monotonic()))
            buf, peer = self.link.recvfrom(256)
            if peer[0] != LOCAL or (self.peer and self.peer != peer):
                continue
            frame, thrust = servo_packet(buf)
            if frame == self.last:
                self.link.sendto(self.reply, peer)
                continue
            if self.last is not None and frame != (self.last+1) % 2**32:
                raise RuntimeError("ArduPilot skipped a frame or restarted")
            self.peer, self.last = peer, frame
            return thrust
        raise TimeoutError("no fresh ArduPilot frame")

    def sense(self, tick, sample):
        self.reply = json_state(tick/ARDU_RATE, sample, self.pad)
        self.link.sendto(self.reply, self.peer)


class PX4:
    def __init__(self, stack, root, folder, index, pad, port, seed):
        self.gps_sent = []
        self.noise = random.Random(seed)
        build = Path(root).resolve() / "build/px4_sitl_default"
        server = bind(stack, 4560+index, socket.SOCK_STREAM)
        server.listen(1)
        # Give each instance its own writable root and parameters.
        etc = shutil.copytree(build / "etc", folder / "etc")
        with (etc / "init.d-posix/px4-rc.params").open("a") as f:
            f.write("\nparam set COM_RC_IN_MODE 4\nparam set MIS_TAKEOFF_ALT 6\n")
        self.process = launch(stack, [str(build / "bin/px4"), "-i", str(index), "-d", str(etc)],
                              folder, PX4_SYS_AUTOSTART="10016", HEADLESS="1", PX4_SIM_HOST_ADDR=LOCAL)
        stream, _ = server.accept()
        self.link = stack.enter_context(stream)
        stream.settimeout(5)
        stream.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.codec = mav.MAVLink(None, srcSystem=42, srcComponent=1)
        self.ready = False
        self.tick = 0
        self._messages()  # simulator heartbeat

    def _messages(self):
        data = self.link.recv(8192)
        if not data:
            raise ConnectionError("PX4 simulator stream closed")
        return self.codec.parse_buffer(data) or []

    def motors(self):
        if not self.ready:
            if self.tick > 2500:
                raise TimeoutError("PX4 failed to start")
            if not select.select([self.link], [], [], .004)[0]:
                return [0.]*4
        deadline = time.monotonic()+5
        while time.monotonic() < deadline:
            for msg in self._messages():
                if msg.get_type() == "HIL_ACTUATOR_CONTROLS":
                    self.ready = True
                    return [msg.controls[i] for i in ORDER]
            if not self.ready:
                return [0.]*4
        raise TimeoutError("no fresh PX4 output")

    def sense(self, tick, sample):
        self.tick = tick
        data = bytearray()
        for message in hil_frames(self.codec, tick, sample, self.noise):
            if message.get_type() == "HIL_GPS":
                self.gps_sent.append(tick/250.)
            data.extend(message.pack(self.codec))
            self.codec.seq = (self.codec.seq+1) % 256
        self.link.sendall(data)
