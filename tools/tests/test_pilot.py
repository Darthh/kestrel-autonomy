"""kestrel_pilot, the program that flies another autopilot over MAVLink. Its rules are tested in tests/test_companion.cpp."""
import csv
import math
import re
import socket
import subprocess

import pytest
from test_mavlink import free_port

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
    port, truth, key = free_port(socket.SOCK_DGRAM), tmp_path / "truth.csv", []
    if signed:
        (tmp_path / "link.key").write_text("5a" * 32)
        key = ["--signing-key", str(tmp_path / "link.key")]
    sim = subprocess.Popen([str(find_sim("kestrel_mavlink")), "--autopilot", "--gcs", f"127.0.0.1:{port}", "--speed", "6", "--log", str(truth), *key],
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
