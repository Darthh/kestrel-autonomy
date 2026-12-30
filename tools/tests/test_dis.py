"""DIS interop: kestrel_dis's Entity State PDUs over loopback convert back to the scenario's positions,
entities sent to it come back in where they were sent, and without them it flies exactly as kestrel_swarm."""

import csv
import json
import math
import socket
import struct
import subprocess
import threading
import time

from kestrel_tools.runner import find_sim, scenario_path

A = 6378137.0  # WGS-84
F = 1 / 298.257223563
E2 = F * (2 - F)
ORIGIN = (32.7767, -117.2283, 0.0)  # the scenarios' default utm_origin
DEG = math.pi / 180
# IEEE 1278.1-2012 Entity State PDU without variable parameters: 144 bytes, big-endian.
ESPDU = struct.Struct(">BBBBIHBB HHHBB BBHBBBB BBHBBBB 3f 3d 3f I B15x 3f 3f B11s I")


def free_udp() -> socket.socket:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 20)
    s.bind(("127.0.0.1", 0))
    return s


def geodetic_to_ecef(lat, lon, h):
    lat, lon = lat * DEG, lon * DEG
    n = A / math.sqrt(1 - E2 * math.sin(lat) ** 2)
    return ((n + h) * math.cos(lat) * math.cos(lon), (n + h) * math.cos(lat) * math.sin(lon), (n * (1 - E2) + h) * math.sin(lat))


def ecef_to_geodetic(x, y, z):
    p = math.hypot(x, y)
    lat, h = math.atan2(z, p * (1 - E2)), 0.0
    for _ in range(8):
        n = A / math.sqrt(1 - E2 * math.sin(lat) ** 2)
        h = p / math.cos(lat) - n
        lat = math.atan2(z, p * (1 - E2 * n / (n + h)))
    return lat / DEG, math.atan2(y, x) / DEG, h


def ned_to_ecef(n, e, d):
    """Kestrel's placement: flat-earth latitude and longitude about the origin (as Remote ID), then WGS-84."""
    lat0, lon0, alt0 = ORIGIN
    return geodetic_to_ecef(lat0 + n / A / DEG, lon0 + e / (A * math.cos(lat0 * DEG)) / DEG, alt0 - d)


def ecef_to_ned(x, y, z):
    lat0, lon0, alt0 = ORIGIN
    lat, lon, h = ecef_to_geodetic(x, y, z)
    return ((lat - lat0) * DEG * A, (lon - lon0) * DEG * A * math.cos(lat0 * DEG), -(h - alt0))


def entity_state(exercise, site, app, entity, kind, domain, ned, marking=b"", force=1, appearance=0) -> bytes:
    return ESPDU.pack(7, exercise, 1, 1, 0, 144, 0, 0, site, app, entity, force, 0,
                      kind, domain, 225, 1, 0, 0, 0, *([0] * 7), 0.0, 0.0, 0.0, *ned_to_ecef(*ned),
                      0.0, 0.0, 0.0, appearance, 2, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1, marking, 0)


def rows(path, direction):
    with open(path, newline="") as f:
        return [r for r in csv.DictReader(f) if r["direction"] == direction]


def test_entity_states_convert_back_to_the_scenario(tmp_path):
    rx = free_udp()
    listen = free_udp()
    port = listen.getsockname()[1]
    listen.close()
    pdus = []
    done = threading.Event()

    def receive():  # while it runs: a socket buffer may not hold them all
        rx.settimeout(0.2)
        while True:
            try:
                pdus.append(rx.recv(2048))
            except socket.timeout:
                if done.is_set():
                    return

    thread = threading.Thread(target=receive)
    thread.start()
    try:
        subprocess.run([str(find_sim("kestrel_dis")), str(scenario_path("swarm_search")), "--out", str(tmp_path), "--seconds", "20",
                        "--speed", "10", "--exercise", "9", "--send", f"127.0.0.1:{rx.getsockname()[1]}", "--listen", f"127.0.0.1:{port}"],
                       check=True, capture_output=True, timeout=120)
    finally:
        done.set()
        thread.join()
        rx.close()
    sent = rows(tmp_path / "dis.csv", "tx")
    assert len(sent) == 3 * 100  # three drones at 5 Hz for 20 s
    assert len(pdus) == len(sent)
    logged = {(int(r["entity"]), round(float(r["t"]), 3)): r for r in sent}
    for b in pdus:
        f = ESPDU.unpack(b)
        assert len(b) == 144 and f[:4] == (7, 9, 1, 1) and f[5] == 144
        assert f[8:11] == (1, 1, f[10]) and f[11] == 1  # site 1, application 1, friendly
        assert f[13:20] == (1, 2, 225, 50, 0, 0, 0)  # SISO-REF-010 unmanned air vehicle
        assert f[37] == 5  # dead reckoning FVW
        t = (f[4] >> 1) * 3600 / 2**31
        row = logged[(f[10], round(t, 3))]
        ned = ecef_to_ned(*f[30:33])
        err = math.dist(ned, (float(row["north"]), float(row["east"]), float(row["down"])))
        assert err < 0.03, (row, ned)

    try:  # an independent decoder, where it is installed
        from opendis.PduFactory import createPdu
    except ImportError:
        return
    pdu = createPdu(pdus[-1])
    f = ESPDU.unpack(pdus[-1])
    assert pdu.pduType == 1 and pdu.entityID.entityID == f[10]
    assert (pdu.entityLocation.x, pdu.entityLocation.y, pdu.entityLocation.z) == f[30:33]


def test_entities_from_another_simulation_come_in(tmp_path):
    sink = free_udp()
    listen = free_udp()
    port = listen.getsockname()[1]
    listen.close()
    tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    aircraft = (300.0, 0.0, -100.0)  # hovering over the drones' area at their height
    vehicles = [(250.0, -100.0, 0.0), (500.0, 150.0, 0.0)]
    stop = threading.Event()

    def federate():
        begun = time.monotonic()
        while not stop.wait(0.02):
            send = lambda b: tx.sendto(b, ("127.0.0.1", port))  # noqa: E731
            send(entity_state(1, 7, 3, 1, 1, 2, aircraft, b"HELO"))
            for i, v in enumerate(vehicles):
                destroyed = i == 0 and time.monotonic() - begun > 1.5  # half way: 30 s of the exercise
                send(entity_state(1, 7, 3, 10 + i, 1, 1, v, force=2, appearance=3 << 3 if destroyed else 0))  # opposing
            send(entity_state(1, 7, 3, 12, 1, 1, (300.0, 0.0, 0.0)))  # a friendly tank: the drones' own side, not a target
            send(entity_state(2, 7, 3, 99, 1, 2, (0.0, 0.0, -50.0)))  # another exercise
            send(entity_state(1, 1, 1, 99, 1, 2, (0.0, 0.0, -50.0)))  # our own site and application
            send(entity_state(1, 7, 3, 98, 3, 1, (0.0, 0.0, 0.0)))    # a lifeform
            send(ESPDU.pack(*ESPDU.unpack(entity_state(1, 7, 3, 97, 1, 2, (0.0, 0.0, 0.0)))[:30], 0.0, 0.0, 0.0,
                            *ESPDU.unpack(entity_state(1, 7, 3, 97, 1, 2, (0.0, 0.0, 0.0)))[33:]))  # at the earth's centre

    thread = threading.Thread(target=federate)
    thread.start()
    try:
        out = subprocess.run([str(find_sim("kestrel_dis")), str(scenario_path("track_vehicles")), "--out", str(tmp_path), "--seconds", "60",
                              "--speed", "20", "--send", f"127.0.0.1:{sink.getsockname()[1]}", "--listen", f"127.0.0.1:{port}"],
                             check=True, capture_output=True, text=True, timeout=120)
    finally:
        stop.set()
        thread.join()
        tx.close()
        sink.close()
    heard = rows(tmp_path / "dis.csv", "rx")
    assert heard, out.stdout
    assert {int(r["entity"]) for r in heard} == {1, 10, 11}  # not the friendly tank
    expected = {1: aircraft, 10: vehicles[0], 11: vehicles[1]}
    for r in heard:
        got = (float(r["north"]), float(r["east"]), float(r["down"]))
        assert math.dist(got, expected[int(r["entity"])]) < 0.01, r
    world = json.loads((tmp_path / "swarm.json").read_text())
    assert any(e["kind"] == "intruder_tracked" for e in world["events"])  # the drones' sensors saw the aircraft
    assert max(float(r["t"]) for r in heard if r["entity"] == "10") < 50 < max(float(r["t"]) for r in heard if r["entity"] == "11")
    assert math.dist(world["targets"][1][-1][1:3], vehicles[1][:2]) < 1  # the second one stays the second when the first is gone


def test_without_a_federate_it_flies_as_kestrel_swarm(tmp_path):
    sink = free_udp()
    listen = free_udp()
    port = listen.getsockname()[1]
    listen.close()
    subprocess.run([str(find_sim("kestrel_dis")), str(scenario_path("swarm_intruder")), "--seed", "4", "--out", str(tmp_path / "dis"),
                    "--speed", "0", "--send", f"127.0.0.1:{sink.getsockname()[1]}", "--listen", f"127.0.0.1:{port}"],
                   check=True, capture_output=True, timeout=300)
    sink.close()
    subprocess.run([str(find_sim("kestrel_swarm")), str(scenario_path("swarm_intruder")), "--seed", "4", "--out", str(tmp_path / "swarm")],
                   check=True, capture_output=True, timeout=300)
    assert (tmp_path / "dis" / "swarm.json").read_bytes() == (tmp_path / "swarm" / "swarm.json").read_bytes()


def test_platforms_go_out_with_their_own_type_and_side(tmp_path):
    rx = free_udp()
    listen = free_udp()
    port = listen.getsockname()[1]
    listen.close()
    rx.settimeout(5)
    subprocess.run([str(find_sim("kestrel_dis")), str(scenario_path("armor_column")), "--out", str(tmp_path), "--seconds", "2",
                    "--speed", "0", "--rate", "1", "--send", f"127.0.0.1:{rx.getsockname()[1]}", "--listen", f"127.0.0.1:{port}"],
                   check=True, capture_output=True, timeout=120)
    pdus = []
    rx.settimeout(0.5)
    try:
        while True:
            pdus.append(ESPDU.unpack(rx.recv(2048)))
    except socket.timeout:
        pass
    rx.close()
    first = {f[10]: f for f in reversed(pdus)}  # each entity's PDU at t = 0
    assert sorted(first) == [1, 2, 3, 4, 5, 6, 7]  # three drones, then the column in scenario order
    assert all(first[e][11] == 1 and first[e][13:17] == (1, 2, 225, 50) for e in (1, 2, 3))  # friendly UAVs
    expected = {4: (1, b"TANK1"), 5: (2, b"APC2"), 6: (2, b"APC3"), 7: (28, b"SAM4")}  # SISO-REF-010 land categories
    for e, (category, marking) in expected.items():
        f = first[e]
        assert f[11] == 2  # force: opposing
        assert f[13:17] == (1, 1, 0, category)  # platform, land, country other
        assert f[45].rstrip(b"\0") == marking  # marking text (after the character-set byte)
    ned = ecef_to_ned(*first[4][30:33])
    assert math.dist(ned[:2], (700.0, 0.0)) < 0.5  # the lead tank, where the scenario starts it


def test_a_platform_type_goes_out_with_its_own_enumeration(tmp_path):
    rx = free_udp()
    listen = free_udp()
    port = listen.getsockname()[1]
    listen.close()
    subprocess.run([str(find_sim("kestrel_dis")), str(scenario_path("armor_column")), "--out", str(tmp_path), "--seconds", "1",
                    "--speed", "0", "--rate", "1", "--set", "platform_types=t90 tank speed 16 dis 1.1.0.1.2.3.0",
                    "--set", "platforms=t90 red 3 700 0 400 0", "--send", f"127.0.0.1:{rx.getsockname()[1]}", "--listen", f"127.0.0.1:{port}"],
                   check=True, capture_output=True, timeout=120)
    rx.settimeout(0.5)
    pdus = []
    try:
        while True:
            pdus.append(ESPDU.unpack(rx.recv(2048)))
    except socket.timeout:
        pass
    rx.close()
    tank = next(f for f in pdus if f[10] == 4)
    assert tank[11] == 2 and tank[13:20] == (1, 1, 0, 1, 2, 3, 0)
    assert tank[45].rstrip(b"\0") == b"T901"
