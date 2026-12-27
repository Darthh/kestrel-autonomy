"""Fault combinations: the catalogue flies, an interaction is told from a single-fault failure, results repeat."""

import csv
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest

from kestrel_tools import combos, runner

BY_NAME = {f.name: f for f in combos.CATALOGUE}


def fly(scenario, tmp_path, *names, seed=1):
    combo = tuple(BY_NAME[n] for n in names)
    bench = combos.Bench(scenario, tmp_path, 1)
    return bench.fly([(combo, np.full(sum(map(combos.dims, combo)), 0.5), seed)])[0].flight


def test_every_fault_is_accepted_at_both_ends_of_its_range_and_changes_the_flight(tmp_path):
    def end(job):
        name, unit = job
        f = BY_NAME[name]
        extra = runner.fly([("nominal", 1, ["duration=1", *f.vary], np.full(combos.dims(f), unit))])[0].overrides[1:]  # filled in
        return runner.run("nominal", 1, tmp_path / f"{name}_{unit}", ("rotor_model=1", *extra)).telemetry

    plain = runner.run("nominal", 1, tmp_path, ("rotor_model=1",)).telemetry
    jobs = [(name, unit) for name in BY_NAME for unit in (0.0, 1.0)]
    with ThreadPoolExecutor(4) as pool:
        for (name, unit), t in zip(jobs, pool.map(end, jobs)):
            assert any(not np.array_equal(t[c], plain[c]) for c in ("ex", "battery")), f"{name} at {unit} did nothing"


def test_faults_that_do_not_fit_are_skipped_with_a_reason():
    kept, skipped = combos.applicable("gps_denied_survey")
    assert "gps_outage" not in [f.name for f in kept] and "slow_spoof" in [f.name for f in kept]
    assert any(s.startswith("gps_outage:") and "gps_outages" in s for s in skipped)
    assert "motor_failure" in [f.name for f in kept]
    assert any(s.startswith("motor_failure:") and "airframe" in s for s in combos.applicable("vtol_survey")[1])
    pairs = [c for c in combos.combos_of(kept, 2) if len(c) == 2]
    assert (BY_NAME["frozen_baro"], BY_NAME["biased_baro"]) not in pairs, "one barometer cannot have both"


def test_coming_home_or_landing_in_place_for_a_fault_survives(tmp_path):
    # Each breaks the scenario's own expect_outcome = completed, and is the right thing to do.
    assert not runner.fly([("nominal", 1, ["link_losses=140-245"], ())])[0].checks[0].passed
    for name in ("link_loss", "stuck_gyro"):
        assert fly("nominal", tmp_path, name).robustness > 0
    # An unmonitored spoof lands far outside its own 3-sigma, and a quad without thrust to spare crashes.
    for scenario in ("gps_spoof_unmonitored", "motor_failure_quad_weak"):
        assert fly(scenario, tmp_path).robustness < 0


def test_an_interaction_is_told_from_a_fault_that_fails_alone(monkeypatch, tmp_path):
    def fly(jobs, workers=None):
        keys = [{v.split("=")[0] for v in vary} for _, _, vary, _ in jobs]
        bad = ["vo_outages" in k or {"link_losses", "ambient_temp"} <= k for k in keys]
        return [runner.Flight(checks=[runner.Check("", "", not b, None, "", -1.0 if b else 1.0)]) for b in bad]

    monkeypatch.setattr(runner, "fly", fly)
    faults = [BY_NAME[n] for n in ("vo_loss", "link_loss", "cold_battery", "strong_wind")]
    results = combos.screen(combos.Bench("nominal", tmp_path, 100), combos.combos_of(faults, 3), [1])
    verdict = {r.name: r.verdict for r in results}
    assert verdict["vo_loss"] == "fails alone"
    assert verdict["link_loss + cold_battery"] == "interaction"
    assert verdict["vo_loss + strong_wind"] == "contains vo_loss"
    assert verdict["link_loss + cold_battery + strong_wind"] == "contains link_loss + cold_battery"
    assert verdict["link_loss + strong_wind"] == "survives"


def test_the_search_finds_an_interaction_repeats_and_writes_a_scenario_that_reproduces_it(monkeypatch, tmp_path, capsys):
    # GPS walked away while the camera is out: the spoof monitor has nothing left to compare it with.
    monkeypatch.setattr(combos, "CATALOGUE", tuple(BY_NAME[n] for n in ("slow_spoof", "vo_loss", "cold_battery")))
    tables, said = [], []
    for out in (tmp_path / "a", tmp_path / "b"):
        assert combos.main(["nominal", "--seeds", "1", "2", "--iterations", "1", "--population", "4", "--keep", "1", "--out", str(out)]) == 1
        tables.append((out / "nominal.csv").read_bytes())
        said.append(capsys.readouterr().out)
    assert tables[0] == tables[1]
    rows = list(csv.DictReader(tables[0].decode().splitlines()))
    assert f"\n{len(rows)} flights\n" in said[0], "the table holds every flight, the search's too"
    found = min((r for r in rows if r["verdict"] == "interaction"), key=lambda r: float(r["robustness"]))
    assert found["faults"] == "slow_spoof + vo_loss"
    assert all(r["verdict"] == "survives" for r in rows[:8]), "no fault, then each alone, on both seeds"
    replay = runner.fly([(str(tmp_path / "a" / "nominal_slow_spoof-vo_loss_1.cfg"), int(found["seed"]))])[0]
    assert replay.robustness == pytest.approx(float(found["robustness"]), abs=1e-4)

    combos.main(["nominal", "--seeds", "1", "--max-flights", "4", "--out", str(tmp_path / "c")])
    assert "Cut short by --max-flights 4: did not fly 3 of 6 screening flights" in capsys.readouterr().out


@pytest.mark.parametrize("pair", [("slow_spoof", "mag_disturbance"), ("gps_glitch", "slow_spoof"), ("gps_glitch", "mag_disturbance")])
def test_two_sensors_that_fail_at_once_do_not_get_a_healthy_imu_blamed(tmp_path, pair):
    # GPS and the compass both contradict the IMU, each for its own reason. The camera still fits it.
    for seed in (1, 2, 3):
        assert fly("nominal", tmp_path, *pair, seed=seed).robustness > 0, f"{pair} on seed {seed}"
