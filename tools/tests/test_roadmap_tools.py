"""Tests for Release 3 calibration/replay tools and Release 4 benchmark SDK."""

from __future__ import annotations

import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from mcap.reader import make_reader

from kestrel_tools import (
    allan_variance,
    calibration,
    clock_analysis,
    mcap_export,
    noise_identification,
    recordings,
    runner,
    sensor_profiles,
)
from kestrel_tools import benchmark as bench_mod
from kestrel_tools.benchmark import Benchmark


def _stationary_imu(rate_hz: float = 200.0, seconds: float = 20.0, seed: int = 1) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(rate_hz * seconds)
    t = np.arange(n) / rate_hz
    gyro = rng.normal(0.0, 0.002, (n, 3))
    accel = rng.normal(0.0, 0.05, (n, 3)) + np.array([0.0, 0.0, 9.81])
    return np.column_stack([t, gyro, accel])


def test_allan_calibration_profiles_and_noise_identification(tmp_path: Path):
    imu = _stationary_imu(seed=1)
    taus, adev = allan_variance.overlapping_allan_deviation(imu[:, 4], 200.0)
    params = allan_variance.fit_allan_parameters(taus, adev)
    assert math.isfinite(params["white_noise"]) and params["white_noise"] > 0.0
    assert params["bias_instability"] > 0.0

    assert params["random_walk"] is None, "20 s of white noise shows no bias drift"

    prof = calibration.calibrate_stationary(imu, 200.0, name="bench_imu", frozen=True)
    assert 0.02 < prof.accel_noise < 0.1
    assert 0.0008 < prof.gyro_noise < 0.004
    out = sensor_profiles.save_profile(prof, tmp_path / "profile.json")
    loaded = sensor_profiles.load_profile(out)
    assert loaded == prof and [o.partition("=")[0] for o in loaded.to_scenario_overrides()] == ["accel_noise", "gyro_noise"]
    with pytest.raises(PermissionError):
        sensor_profiles.save_profile(prof, out)

    cmp_res = noise_identification.identify_noise(imu, _stationary_imu(seed=2), 200.0)
    assert cmp_res["adev_log_rmse"] < 0.25
    assert 0.8 < cmp_res["accel_std_ratio"] < 1.25


def test_bias_drift_is_measured_where_the_log_shows_it():
    imu = _stationary_imu(rate_hz=50.0, seconds=300.0)
    imu[:, 4:6] += np.cumsum(np.random.default_rng(3).normal(0.0, 0.02 / math.sqrt(50.0), (len(imu), 2)), axis=0)  # two axes of three
    prof = calibration.calibrate_stationary(imu, 50.0)
    assert 0.01 < prof.accel_bias_rw < 0.04 and prof.gyro_bias_rw is None


def test_noise_ratio_is_not_hidden_by_gravity():
    recorded, noisier = _stationary_imu(seed=1), _stationary_imu(seed=2)
    noisier[:, 4:7] = (noisier[:, 4:7] - [0.0, 0.0, 9.81]) * 3.0 + [0.0, 0.0, 9.81]
    assert 2.8 < noise_identification.identify_noise(recorded, noisier, 200.0)["accel_std_ratio"] < 3.2


def test_clock_analysis_recovers_offset_drift_and_delay():
    cap = np.linspace(0.0, 100.0, 501)
    dev = cap + 0.042 + 120e-6 * cap
    arr = cap + 0.08
    res = clock_analysis.analyze_clock(cap, dev, arr)
    assert math.isclose(res["offset_s"], 0.042, abs_tol=1e-9)
    assert math.isclose(res["drift_ppm"], 120.0, abs_tol=1e-6)
    assert math.isclose(res["mean_delay_s"], 0.08, abs_tol=1e-9)


def test_sensor_only_mcap_excludes_truth_and_ignores_scoring_edits(tmp_path: Path):
    run = runner.run("nominal", 1, tmp_path, overrides=("duration=5",))
    sensor_path = tmp_path / "sensors.mcap"
    scoring_path = tmp_path / "scoring.json"
    imu = _stationary_imu(seconds=1.0)
    vo = np.column_stack([np.linspace(0.0, 1.0, 5), np.zeros((5, 3))])
    mcap_export.export_sensor_only(run, sensor_path, scoring_path, imu_samples=imu, vo_samples=vo,
                                   gnss_obs=[{"t": 0.2, "prn": 1, "rho": 100.0}])
    with open(sensor_path, "rb") as f:
        topics = {ch.topic for _, ch, _ in make_reader(f).iter_messages()}
    assert topics == {"/calibration", "/imu", "/vo", "/gnss"}
    digest_before = hashlib.sha256(sensor_path.read_bytes()).hexdigest()
    scoring = json.loads(scoring_path.read_text(encoding="utf-8"))
    assert scoring["sensor_mcap_sha256"] == digest_before
    scoring["outcome"] = "tampered"
    scoring_path.write_text(json.dumps(scoring), encoding="utf-8")
    assert hashlib.sha256(sensor_path.read_bytes()).hexdigest() == digest_before


def test_sensor_only_refuses_a_file_without_samples(tmp_path: Path, capsys):
    run = runner.run("nominal", 1, tmp_path, overrides=("duration=5",))
    out = tmp_path / "empty.mcap"
    with pytest.raises(ValueError, match="no sensor samples"):
        mcap_export.export_sensor_only(run, out, imu_samples=np.empty((0, 7)))
    with pytest.raises(SystemExit):
        mcap_export.main([str(tmp_path / "nominal" / "1"), "--sensor-only", "-o", str(out)])
    assert "no sensor samples" in capsys.readouterr().err and not out.exists()
    with pytest.raises(SystemExit):
        bench_mod.main(["--track", "sensor_replay", "--out", str(tmp_path / "bench")])
    assert "raw sensor samples" in capsys.readouterr().err


def test_sensor_only_takes_the_imu_of_a_recorded_flight(tmp_path: Path):
    flight = tmp_path / "flight"
    subprocess.run([str(runner.find_sim("kestrel_sim")), str(runner.scenario_path("nominal")), "--seed", "1", "--sensors", "--set", "duration=3", "--out", str(flight)], check=True)
    out = tmp_path / "imu.mcap"
    assert mcap_export.main([str(flight), "--sensor-only", "-o", str(out)]) == 0
    with open(out, "rb") as f:
        samples = [json.loads(m.data) for _, ch, m in make_reader(f).iter_messages() if ch.topic == "/imu"]
    assert len(samples) >= 600 and samples[1]["t"] == pytest.approx(0.0075)
    assert np.mean([s["accel"][2] for s in samples]) == pytest.approx(-9.81, abs=1.5)


def test_continuous_replay_runs_beyond_five_seconds(tmp_path: Path):
    replay_bin = runner.find_sim("kestrel_replay")
    rate_hz = 200.0
    seconds = 10.0
    n = int(rate_hz * seconds) + 1
    t_ns = np.rint(np.arange(n) * (1e9 / rate_hz))
    imu = np.column_stack([t_ns, np.zeros((n, 3)), np.tile([0.0, 0.0, 9.80665], (n, 1))])
    gt = np.column_stack([t_ns, np.zeros((n, 3)), np.tile([1.0, 0.0, 0.0, 0.0], (n, 1)), np.zeros((n, 3))])
    out = recordings.continuous_replay(replay_bin, tmp_path / "cont", imu, gt)
    assert out[0, 0] == 0.0 and out[-1, 0] >= 9.9


def test_benchmark_keeps_gps_off_to_the_end_of_the_flight():
    assert Benchmark("sea_search")._base_overrides() == ["gps_outages=0-900"]
    assert Benchmark("accel_fault")._base_overrides() == ["gps_outages=0-600"]  # the simulator's own default
    assert Benchmark("sea_search", overrides=("duration=700",))._base_overrides()[-1] == "gps_outages=0-700"
    assert Benchmark("sea_search", duration=30.0)._base_overrides() == ["duration=30.0", "gps_outages=0-30.0"]


@pytest.mark.parametrize(("outcome", "events", "label"), [
    ("completed", (), "completed"), ("timeout", ("waypoint", "holding"), "completed"), ("timeout", ("waypoint",), "timeout"),
    ("crashed", ("holding",), "collision"), ("rth:link_loss", ("holding",), "safe_return"), ("emergency_land", (), "emergency_land"),
])
def test_benchmark_outcome_labels(outcome, events, label):
    run = runner.Run("any", 1, {"outcome": outcome}, {}, [{"t": 1.0, "kind": k, "detail": ""} for k in events], {})
    assert bench_mod._classify_outcome(run) == label


def test_confidence_intervals_of_few_seeds_use_students_t():
    assert bench_mod._mean_ci95([2.0, None]) == {"mean": 2.0, "ci95_low": None, "ci95_high": None, "n": 1}
    three = bench_mod._mean_ci95([1.0, 2.0, 3.0])
    assert three["ci95_high"] - 2.0 == pytest.approx(4.303 / math.sqrt(3)) and three["n"] == 3
    many = bench_mod._mean_ci95([0.0, 1.0] * 20)
    assert many["ci95_high"] - 0.5 == pytest.approx(2.0227 * np.std([0.0, 1.0] * 20, ddof=1) / math.sqrt(40), rel=1e-3)


def test_peak_memory_is_the_simulators_own_or_unknown():
    ballast = np.ones(200 * 2**20, np.uint8)  # what this process holds is not the simulator's
    row, = Benchmark(scenario="nominal", seeds=1).add_estimator("kestrel_eskf").run().rows
    assert ballast.all() and row["status"] == "ok"
    assert 1.0 < row["peak_memory_mb"] < 200.0 if sys.platform == "linux" else row["peak_memory_mb"] is None


def test_a_failure_becomes_a_row_and_the_rest_is_still_reported(tmp_path: Path, capsys):
    def second_flight_breaks(mcap, scoring):
        if json.loads(scoring.read_text(encoding="utf-8"))["seed"] == 2:
            raise RuntimeError("lost its features")
        return {"outcome": "completed", "ate_rmse_m": 1.5}

    suite = Benchmark(scenario="nominal", seeds=3, track="sensor_replay", duration=2.0, sensor_samples=lambda run: {"gnss_obs": [{"t": 0.0}]})
    result = suite.add_estimator("shaky", second_flight_breaks).add_estimator("mute", lambda mcap, scoring: None).run()
    assert [r["status"] for r in result.rows] == ["ok", "failed", "ok"] + ["failed"] * 3
    assert result.rows[1]["reason"] == "RuntimeError: lost its features"
    shaky, mute = result.summary["shaky"], result.summary["mute"]
    assert (shaky["status"], shaky["total_runs"], shaky["failed_runs"], shaky["ate_rmse_m"]["mean"]) == ("ok", 2, 1, 1.5)
    assert mute["status"] == "failed"
    assert "| shaky | ok (1 failed) | 2 |" in (result.generate_report(tmp_path / "replay") / "report.md").read_text(encoding="utf-8")

    refused = ["--seeds", "1", "--duration", "-5", "--estimators", "kestrel_eskf", "--out", str(tmp_path / "refused")]
    assert bench_mod.main(refused) == 1 and "InvalidScenario" in capsys.readouterr().err
    assert json.loads((tmp_path / "refused" / "benchmark.json").read_text(encoding="utf-8"))["runs"][0]["status"] == "failed"


def test_benchmark_sdk_closed_loop_and_sensor_replay(tmp_path: Path):
    suite = Benchmark(scenario="urban_canyon", seeds=2, gps_available=False, duration=10.0)
    for name in ("kestrel_eskf", "kestrel_iekf", "openvins", "vins_fusion"):
        suite.add_estimator(name)
    result = suite.run()
    out_dir = result.generate_report(tmp_path / "bench_closed")
    data = json.loads((out_dir / "benchmark.json").read_text(encoding="utf-8"))
    assert data["manifest"]["schema_version"] == "kestrel-benchmark-v1"
    assert data["summary"]["kestrel_eskf"]["total_runs"] == 2
    assert data["summary"]["kestrel_iekf"]["total_runs"] == 2
    assert data["summary"]["openvins"]["status"] == "unavailable"
    assert data["summary"]["vins_fusion"]["status"] == "unavailable"
    assert (out_dir / "report.md").is_file()

    samples = {"imu_samples": _stationary_imu(seconds=1.0)}
    replay = Benchmark(scenario="urban_canyon", seeds=1, gps_available=False, track="sensor_replay", duration=8.0,
                       sensor_samples=lambda run: samples)
    replay.add_estimator("kestrel_eskf")
    with pytest.raises(ValueError, match="closed-loop"):
        replay.run()

    closed_ext = Benchmark(scenario="urban_canyon", seeds=1, gps_available=False, track="closed_loop", duration=5.0)
    closed_ext.add_estimator("dummy_ext", adapter=lambda mcap, scoring: {})
    with pytest.raises(ValueError, match="sensor_replay"):
        closed_ext.run()

    replay = Benchmark(scenario="urban_canyon", seeds=1, gps_available=False, track="sensor_replay", duration=8.0,
                       sensor_samples=lambda run: samples)
    seen_hashes = []
    replay.add_estimator("dummy_ext", adapter=lambda mcap, scoring: (seen_hashes.append(hashlib.sha256(mcap.read_bytes()).hexdigest()),
                                                                      {"outcome": "completed", "ate_rmse_m": 0.0,
                                                                       "endpoint_error_m": 0.0, "time_outside_bound_s": None,
                                                                       "recovery_time_s": None})[1])
    rr = replay.run()
    assert rr.manifest["input_hashes"]["1"] == seen_hashes[0]

    # Verify CLI entry points and cross-flight calibration holdout check.
    assert bench_mod.main(["--scenario", "urban_canyon", "--seeds", "1", "--duration", "5",
                           "--estimators", "kestrel_eskf", "--out", str(tmp_path / "bench_cli")]) == 0
    assert (tmp_path / "bench_cli" / "benchmark.json").is_file()
    fit_imu = _stationary_imu(seed=10)
    unseen_imu = _stationary_imu(seed=11)
    frozen = calibration.calibrate_stationary(fit_imu, 200.0, frozen=True)
    assert frozen.frozen
    held_out = noise_identification.identify_noise(unseen_imu, fit_imu, 200.0)
    assert held_out["adev_log_rmse"] < 0.25
