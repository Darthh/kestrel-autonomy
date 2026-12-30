"""Air traffic and UTM: every UTM scenario meets its expectations, deconfliction is what keeps
the flights apart, ADS-B In loses about the share it should, and Remote ID is honest."""

import os

import numpy as np
import pytest

from kestrel_tools import utm

SEEDS = range(1, int(os.environ.get("KESTREL_SEEDS", "5")) + 1)


@pytest.mark.parametrize("scenario", utm.utm_names())
@pytest.mark.parametrize("seed", SEEDS)
def test_utm_scenario_meets_expectations(scenario, seed, tmp_path):
    data = utm.run(scenario, seed, tmp_path)
    failed = [str(c) for c in utm.evaluate(data) if not c.passed]
    assert not failed, failed


def test_the_committed_traffic_sample_is_the_generated_one():
    assert utm.SAMPLE.read_text(encoding="utf-8") == utm.synthetic_traffic()


def test_air_traffic_scoring_uses_the_last_override(tmp_path):
    data = utm.run("utm_corridor", 1, tmp_path, ("duration=5", "expect_utm_completed_min=0.5",
                                                "expect_utm_completed_min = 0"))
    assert data["config"]["duration"] == "5"
    check = next(c for c in utm.evaluate(data) if c.rule == "utm_completed_min")
    assert check.actual == 0 and check.passed


def test_an_outage_comes_to_every_flight_at_the_same_time(tmp_path):
    # GPS and camera are gone from 300 s on, so a flight that takes off at 250 s turns back soon after that.
    out = utm.run("utm_corridor", 1, tmp_path, ("utm_flights=0 0 100 -150 400 150 40 250", "gps_outages=300-900", "vo_outages=300-900"))
    flight, = out["flights"]
    assert flight["takeoff"] == 250 and flight["outcome"] == "rth:nav_degraded" and 300 < flight["end_time"] < 550, flight


def test_without_deconfliction_the_flights_and_the_helicopter_come_close(tmp_path):
    # Two operators file the same survey at the same time from pads 15 m apart (8 seeds:
    # 1.7-3.6 m apart without deconfliction, 58-60 m with it).
    twins = ("utm_flights=0 0 100 -150 400 150 40 0, 0 15 100 -150 400 150 40 0",)
    on = utm.run("utm_corridor", 1, tmp_path / "on", twins)
    off = utm.run("utm_corridor", 1, tmp_path / "off", twins + ("utm_deconflict=0",))
    assert all(not f["changed"] and f["altitude"] == f["filed_altitude"] for f in off["flights"])
    assert off["min_separation"] < 10 and on["min_separation"] > 40
    # The full scenario: without deconfliction the helicopter passes closer (20 seeds: 60-79 m
    # without, 92 m and more with).
    on = utm.run("utm_corridor", 1, tmp_path / "on3")
    off = utm.run("utm_corridor", 1, tmp_path / "off3", ("utm_deconflict=0",))
    assert off["traffic_miss"] + 10 < on["traffic_miss"] and on["traffic_miss"] >= 80


def test_adsb_in_and_remote_id(tmp_path):
    data = utm.run("utm_corridor", 2, tmp_path)
    got = sum(f["adsb_received"] for f in data["flights"])
    lost = sum(f["adsb_dropped"] for f in data["flights"])
    assert lost / (got + lost) == pytest.approx(0.1, abs=0.03)

    rid = data["remote_id"]
    assert {r["uas_id"] for r in rid} == {f["uas_id"] for f in data["flights"]}
    for f in data["flights"]:
        t = np.array([float(r["t"]) for r in rid if r["uas_id"] == f["uas_id"]])
        assert np.all(np.diff(t) == pytest.approx(1.0)) and t[0] == pytest.approx(f["takeoff"])
        assert len(t) == f["remote_id_messages"]
    airborne = [r for r in rid if r["status"] == "2"]
    assert len(airborne) > 600
    assert {float(r["height"]) for r in airborne} >= {25.0}
    # The declared 95 % accuracy holds at least 95 % of the time (category 10: < 10 m, 11: < 3 m).
    bound = {12: 1.0, 11: 3.0, 10: 10.0, 9: 30.0}
    inside = np.mean([float(r["truth_error"]) < bound[int(r["h_accuracy"])] for r in airborne])
    assert inside >= 0.95


@pytest.mark.parametrize("seed", [1, 2])
def test_a_drone_avoids_traffic_it_hears_by_adsb(seed, tmp_path):
    # One flight filed straight into the helicopter's path at its height, no deconfliction:
    # only the ADS-B In track lets it get out of the way (5 seeds: 34-37 m without, 60-78 m with).
    lone = ("utm_deconflict=0", "utm_flights=0 0 100 -150 400 150 90 40")
    off = utm.run("utm_corridor", seed, tmp_path / "off", lone + ("collision_avoidance=0",))
    on = utm.run("utm_corridor", seed, tmp_path / "on", lone)
    assert off["traffic_miss"] < 40 and on["traffic_miss"] > 55
