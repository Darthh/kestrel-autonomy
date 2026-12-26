import json
import random
import socket
import struct
from contextlib import ExitStack
from types import SimpleNamespace

import numpy as np
import pytest

from kestrel_tools.contingency import kestrel_py
from kestrel_tools.sitl import advance, fly, identify, segment_error
from kestrel_tools.sitl_links import LOCAL, ArduPilot, bind, hil_frames, json_state, mav, servo_packet


def frame(n, channels=16):
    return struct.pack(f"<HHI{channels}H", 18458 if channels == 16 else 29569,
                       1000, n, 1100, 1400, 1800, 1300, *([0]*(channels-4)))


def stationary():
    return dict(truth=[0., 14., -4.], velocity=[0.]*3, quaternion=[1., 0., 0., 0.],
                accel=[0., 0., -9.81], gyro=[0.]*3, gps=[0., 14., -4.], gps_valid=True)


def test_local_listener_restarts_after_disconnect():
    with ExitStack() as stack:
        first = bind(stack, 0, socket.SOCK_STREAM)
        port = first.getsockname()[1]
        first.listen(1)
        with socket.create_connection((LOCAL, port), timeout=2) as client:
            stream, _ = first.accept()
            stream.close()
            assert client.recv(1) == b""
    with ExitStack() as stack:
        second = bind(stack, port, socket.SOCK_STREAM)
        second.listen(1)
        with pytest.raises(OSError):
            bind(stack, port, socket.SOCK_STREAM).listen(1)


def test_json_wire_and_servo_order():
    for n in (16, 32):
        assert servo_packet(frame(432, n)) == (432, [.1, .3, .4, .8])
    for packet in (b"", frame(0)[:-1], bytes(40), bytes(72), frame(0)+bytes(32)):
        with pytest.raises(ValueError):
            servo_packet(packet)
    b = json_state(2.5, stationary(), (0., 14.))
    assert b.startswith(b"\n") and b.endswith(b"\n")
    obj = json.loads(b)
    assert obj["timestamp"] == 2.5 and obj["position"] == [0., 0., -4.]
    assert obj["imu"]["accel_body"] == [0., 0., -9.81]


def test_duplicate_servo_frame_is_idempotent():
    server = ArduPilot.__new__(ArduPilot)
    server.pad = (0., 14.)
    server.peer = server.last = server.reply = None
    peer = ("127.0.0.1", 9090)
    frames = iter([(frame(n), peer) for n in (4, 4, 5, 7)])
    writes = []
    server.link = SimpleNamespace(settimeout=lambda _: None, recvfrom=lambda _: next(frames),
                                  sendto=lambda *pair: writes.append(pair))
    server.motors()
    server.sense(1, stationary())
    server.motors()
    assert server.last == 5 and writes[0] == writes[1]
    with pytest.raises(RuntimeError, match="skipped"):
        server.motors()


def test_hil_sensor_rates_and_gps_loss():
    sample = stationary()
    codec = mav.MAVLink(None)
    noise = random.Random(8)
    frames = [m for k in range(1, 251) for m in hil_frames(codec, k, sample, noise)]
    messages = codec.parse_buffer(b"".join(m.pack(codec) for m in frames))
    for kind, expected in [("HIL_SENSOR", 250), ("HIL_GPS", 5), ("HIL_STATE_QUATERNION", 25)]:
        matching = [m for m in messages if m.get_type() == kind]
        assert len(matching) == expected and matching[-1].time_usec == 1000000
    assert messages[0].zacc == pytest.approx(-9.81) and messages[0].fields_updated == 0x1BFF
    sample["gps_valid"] = False
    assert all(m.get_type() != "HIL_GPS" for m in hil_frames(codec, 300, sample, noise))


def test_mixed_rate_barrier_and_timeout():
    seen = [[], []]
    steps = []

    def step(actions, motors):
        assert motors and len(actions) == 2
        steps.append(1)
        return [{"touchdown": i/10, "truth": [0., 14.*i, -5.]} for i in (1, 2)]

    world = SimpleNamespace(step=step, collision="")
    pilots = []
    for i, name in enumerate(("px4", "ardupilot")):
        link = SimpleNamespace(motors=lambda: [.5]*4, sense=lambda t, s, j=i: seen[j].append(t))
        pilots.append(SimpleNamespace(kind=name, link=link, speed=0., separation=np.inf))
    actions = [None, None]
    for k in range(8):
        advance(world, pilots, actions, k, 1000, None)
    assert pilots[0].separation == pilots[1].separation == 14.
    assert seen == [[1, 2], list(range(1, 9))] and len(steps) == 8

    def stalled():
        raise TimeoutError

    pilots[1].link.motors = stalled
    with pytest.raises(TimeoutError):
        advance(world, pilots, actions, 8, 1000, None)
    assert len(steps) == 8


def test_regression_needs_observed_outage_recovery_and_landing():
    from kestrel_tools.sitl import check_survey
    nominal = dict(landed=True, waypoints=5, landing_error_m=.4, gps_gap_s=None, recovery_s=None)
    assert check_survey(nominal, False)
    assert not check_survey(nominal, True)
    recovered = dict(nominal, gps_gap_s=2., recovery_s=1.5)
    assert check_survey(recovered, True)
    for update in (dict(landed=False), dict(waypoints=4), dict(landing_error_m=5.),
                   dict(gps_gap_s=.1), dict(recovery_s=11.)):
        assert not check_survey(dict(recovered, **update), True)


def test_hil_forwards_sensor_faults():
    sample = dict(quaternion=[1., 0., 0., 0.], truth=[0., 0., -3.], accel=[0.]*3,
                  velocity=[0.]*3, gyro=[0.]*3, mag_valid=False, baro_frozen=True, baro=8.)
    frame = next(hil_frames(mav.MAVLink(None), 1, sample, random.Random(1)))
    assert not frame.fields_updated & 0x1C0 and frame.pressure_alt == 496.


def test_experiment_identity_and_route(tmp_path):
    binary = tmp_path / "arducopter"
    with pytest.raises(FileNotFoundError):
        identify("ardupilot", binary)
    binary.write_bytes(b"ArduCopter V4.7.3 (d9c5097c)\x00")
    version = identify("ardupilot", binary)
    assert version["version"] == "ArduCopter V4.7.3 (d9c5097c)"
    assert len(version["sha256"]) == 64
    build = tmp_path / "build/px4_sitl_default"
    (build / "bin").mkdir(parents=True)
    (build / "src/lib/version").mkdir(parents=True)
    sha = "a"*40
    (build / "bin/px4").write_bytes(b"\x00v99.0.0\x00" + sha.encode())
    (build / "src/lib/version/build_git_version.h").write_text(
        f'#define PX4_GIT_TAG_STR "v1.15.4"\n#define PX4_GIT_VERSION_STR "{sha}"\n')
    assert identify("px4", tmp_path)["version"] == f"v1.15.4 ({sha})"
    a, b = np.zeros(3), np.array([5, 0, 0])
    assert segment_error(np.array([4, 0, 3]), a, b) == 3.
    assert segment_error(np.array([8, 0, 4]), a, b) == 5.


def test_native_survey_trace(tmp_path):
    try:
        kestrel_py()
    except ImportError:
        pytest.skip("requires kestrel_py")
    result = fly(["kestrel"], {}, tmp_path)[0]
    assert result["waypoints"] == 5 and result["landed"]
    assert result["position_rms_m"] < 1 and result["landing_error_m"] < 1
    assert result["route_rms_m"] < 1 and result["min_separation_m"] is None
    assert result["peak_m"] > 5 and 0 < result["touchdown_mps"] < 1.5
    assert 0 < result["charge_used_pct"] < 5
    log = np.loadtxt(tmp_path / "kestrel-1/trace.csv", delimiter=",", skiprows=1)
    assert np.allclose(np.diff(log[:, 0]), .1)
    assert log[0, 3] == log[-1, 3] == 0 and log[-1, -1] == 0
    assert log[:, 1].max() > 16 and log[:, 2].max() > 4
