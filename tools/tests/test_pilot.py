"""kestrel_pilot, the program that flies another autopilot over MAVLink. Its rules are tested in tests/test_companion.cpp."""
import socket
import subprocess
import time

import pytest
from test_mavlink import free_port, mavlink

from kestrel_tools.runner import find_sim

PLAN = "survey = 30 -30 130 30\nsurvey_spacing = 30\naltitude = 25\ncruise_speed = 8\nfence_radius = 400\nno_fly_zones = 80 0 12\n"


@pytest.fixture
def plan(tmp_path):
    path = tmp_path / "survey.cfg"
    path.write_text(PLAN)
    return path


def pilot(*args, timeout=120):
    return subprocess.run([str(find_sim("kestrel_pilot")), *map(str, args)], capture_output=True, text=True, timeout=timeout)


@pytest.mark.parametrize("signed", [False, True])
def test_it_flies_a_separate_simulated_aircraft(plan, tmp_path, signed):
    """The whole path over UDP, round a closed area, with Kestrel's simulator as the other autopilot."""
    port, key = free_port(socket.SOCK_DGRAM), []
    if signed:
        (tmp_path / "link.key").write_text("5a" * 32)
        key = ["--signing-key", str(tmp_path / "link.key")]
    sim = subprocess.Popen([str(find_sim("kestrel_mavlink")), "--autopilot", "--gcs", f"127.0.0.1:{port}", "--speed", "6", *key],
                           stdout=subprocess.DEVNULL)
    try:
        link = ["--connect", f"udpin:127.0.0.1:{port}", "--plan", plan, *key]
        ready = pilot(*link, "--check")
        assert ready.returncode == 0 and "6 waypoints" in ready.stdout, ready
        flight = pilot(*link, "--simulator", "--takeoff")
    finally:
        sim.kill()
        sim.wait()
    assert flight.returncode == 0, flight
    said = flight.stdout.splitlines()
    assert said[-1] == "Landed and disarmed: the plan is complete." and "Kestrel has control." in said


def test_it_refuses_what_a_real_aircraft_should_not_get(plan):
    assert "needs --simulator" in pilot("--connect", "udpin:127.0.0.1:14540", "--plan", plan, "--takeoff").stderr
    assert "--signing-key" in pilot("--connect", "udpin:0.0.0.0:14540", "--plan", plan).stderr
    assert "cannot read" in pilot("--connect", "udpin:127.0.0.1:14540", "--plan", "nowhere.cfg").stderr
    plan.write_text(PLAN + "safety_monitor = 0\n")
    refused = pilot("--connect", "udpin:127.0.0.1:14540", "--plan", plan)
    assert refused.returncode == 2 and "safety monitor" in refused.stderr


def test_it_asks_for_telemetry_when_the_first_packet_is_the_heartbeat(plan):
    """The request goes out while that packet is read, so the answer's address has to be known by then."""
    port, px4 = free_port(socket.SOCK_DGRAM), mavlink.MAVLink(None, 1, 1)
    flight = subprocess.Popen([str(find_sim("kestrel_pilot")), "--connect", f"udpin:127.0.0.1:{port}", "--plan", str(plan)], stdout=subprocess.DEVNULL)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as link:
            link.bind(("127.0.0.1", 0))
            link.settimeout(0.2)
            asked = []
            for _ in range(50):
                # Everything it needs to know in the first packet, so that it has no reason to ask a second time.
                said = (px4.heartbeat_encode(2, 12, 128, 3 << 16, 4), px4.local_position_ned_encode(0, 0, 0, -20, 0, 0, 0),
                        px4.sys_status_encode(0, 0, 0, 0, 0, 0, 90, 0, 0, 0, 0, 0, 0), px4.gps_raw_int_encode(0, 3, 0, 0, 0, 0, 0, 0, 0, 9),
                        px4.estimator_status_encode(0, 0, 0, 0, 0, 0, 0, 0, 0.4, 0.4))
                link.sendto(b"".join(m.pack(px4) for m in said), ("127.0.0.1", port))
                try:
                    while not asked:
                        heard = mavlink.MAVLink(None).parse_buffer(link.recv(4096)) or []
                        asked = [m.param1 for m in heard if m.get_type() == "COMMAND_LONG" and m.command == 511]
                    break
                except (TimeoutError, ConnectionError):  # not listening yet
                    time.sleep(0.1)
    finally:
        flight.kill()
        flight.wait()
    assert asked == [32], asked  # LOCAL_POSITION_NED first


def test_when_the_link_drops_in_flight_it_says_so_and_stops(plan):
    """A TCP autopilot that reports in, gives control and hangs up."""
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        flight = subprocess.Popen([str(find_sim("kestrel_pilot")), "--connect", f"tcp:127.0.0.1:{server.getsockname()[1]}", "--plan", str(plan)],
                                  stdout=subprocess.PIPE, text=True)
        link, _ = server.accept()
    px4 = mavlink.MAVLink(None, 1, 1)
    with link:
        for k in range(60):
            offboard = 6 if k > 20 else 3
            for m in (px4.heartbeat_encode(2, 12, 128, offboard << 16, 4), px4.local_position_ned_encode(0, 0, 0, -20, 0, 0, 0),
                      px4.sys_status_encode(0, 0, 0, 0, 0, 0, 90, 0, 0, 0, 0, 0, 0), px4.gps_raw_int_encode(0, 3, 0, 0, 0, 0, 0, 0, 0, 9),
                      px4.estimator_status_encode(0, 0, 0, 0, 0, 0, 0, 0, 0.4, 0.4)):
                link.sendall(m.pack(px4))
            time.sleep(0.05)
    said = flight.communicate(timeout=30)[0].splitlines()
    assert flight.returncode == 1 and "Kestrel has control." in said and said[-1].startswith("Stopped: ")
