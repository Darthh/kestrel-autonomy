import numpy as np

from kestrel_tools import navigation_study as study
from kestrel_tools import runner


def test_gps_fusion_and_recovery(tmp_path):
    run = runner.run("env_railway_tunnel", 1, tmp_path)
    assert run.metrics["gps_denied_time"] > 20
    assert run.metrics["gps_outage_time"] == 0
    mid = run.col("t") == 20
    assert np.all(run.col("gps_used")[mid] == 0) and np.any(mid)
    assert study.visibility_conflicts(run, tmp_path / "env_railway_tunnel/1/gnss_visibility.csv") == 0
    assert any(r["loss_s"] < 20 < r["return_s"] and r["first_fix_s"] is not None for r in study.recovery(run) if r["return_s"])
    run = runner.run("nominal", 2, tmp_path, ("gps_outages=3-5,10-12,18-25", "duration=25", "gps_blend_s=1"))
    visits = study.recovery(run)
    assert sum(e["kind"] == "gps_fusion_resumed" for e in run.events) >= 2
    assert len(visits) >= 3 and visits[-1]["stable_s"] is None
    assert visits[0]["stable_s"] is not None
    assert 0 <= visits[0]["first_fix_s"] <= 0.3


def test_adaptive_routes(tmp_path):
    run = runner.run("env_coastal_fog", 1, tmp_path, ("nav_aware_routing=2",))
    assert any(e["kind"] == "route_choice" for e in run.events)
    assert run.summary["outcome"] == "completed"


def test_weather_affects_mapping(tmp_path):
    clear, fog, dense, rain = study.study("weather", 1, tmp_path)
    assert all(b["return_rate"] == 1 for b in clear["lidar"].values())
    assert dense["lidar"]["0"]["return_rate"] < fog["lidar"]["0"]["return_rate"]
    for wet in (fog, rain):
        assert wet["lidar"]["0"]["return_rate"] < 1


def test_three_ranges_are_aid_only_when_tightly_coupled(tmp_path):
    for mode in ("loose", "tight"):
        run = runner.run(f"gnss_{mode}_canyon", 1, tmp_path, ("duration=10", "gnss_canyons=2-9"))
        inside = run.col("gps_used")[(run.col("t") >= 3) & (run.col("t") < 8)]
        assert (inside.mean() > .9) if mode == "tight" else (inside.max() == 0)


def test_warehouse_and_reflections(tmp_path):
    off, spread, survey, cluster, failure, blocked = study.study("uwb", 1, tmp_path)
    assert spread["peak_m"] < off["peak_m"]
    assert survey["uwb"]["fused"] and cluster["uwb"]["fused"]
    assert failure["uwb"]["dropped"] > spread["uwb"]["dropped"]
    assert blocked["uwb"]["blocked"] > spread["uwb"]["blocked"]
    random, geometric = study.study("reflections", 1, tmp_path)
    assert geometric["path_excess"]["p95_m"] > 0
    assert geometric["path_excess"] != random["path_excess"]
    path = tmp_path / "observations.csv"
    path.write_text("t,prn,pseudorange_m,expected_m\n1,2,20400005,20400000\n")
    assert study.range_residuals(path, urban=True)["median_m"] == 5
    path.write_text("t,anchor,tag_x,tag_y,tag_z,anchor_x,anchor_y,anchor_z,range_m\n1,A,0,0,1,3,4,1,5.5\n")
    assert study.range_residuals(path)["rms_m"] == .5


def test_foreground_is_scored_and_rejected(tmp_path):
    for variant in ("moving", "reject"):
        settings = study.STUDIES["vision"][1][variant] + ("duration=8",)
        runner.run("camera_flight", 1, tmp_path / variant, settings)
    a, b = (study.camera_scores(tmp_path / v / "camera_flight/1/camera.csv") for v in ("moving", "reject"))
    assert a["moving_tracks"] > 0 and b["moving_tracks"] < a["moving_tracks"]
    assert b["rejected"] and b["tracked"]


def test_continuous_calibration_and_clock(tmp_path):
    import pytest
    import subprocess
    from kestrel_tools import profile_study, recordings

    rng = np.random.default_rng(2)
    t = np.arange(1201) * 5e6
    z = np.zeros_like(t)
    stationary = np.column_stack((t, z, z, z + .01, z, z, z + 9.80665))
    stationary[:, 1:] += rng.normal(0, .001, stationary[:, 1:].shape)
    training = tmp_path / "imu.csv"
    np.savetxt(training, stationary, delimiter=",")
    clocks = tmp_path / "clock.csv"
    np.savetxt(clocks, [[0, 10], [1, 11.0001], [2, 12.0002]], delimiter=",")
    profile = profile_study.fit(training, clocks)
    assert profile.clock_drift_ppm == pytest.approx(100)
    with pytest.raises(ValueError, match="separate"):
        profile_study.compare(tmp_path, tmp_path, profile)
    truth = np.column_stack((t, z, z, z, z+1, z, z, z, z, z, z))
    vo = tmp_path / "vo.csv"
    np.savetxt(vo, [[11.0001e9, .1, 0, 0, 12], [12.0002e9, .1, 0, 0, 15]], delimiter=",")
    binary = runner.find_sim("kestrel_replay")
    with pytest.raises(subprocess.CalledProcessError, match="returned non-zero"):
        recordings.continuous_replay(binary, tmp_path / "bad", stationary, truth, vo=vo, mode="recorded")
    series = recordings.continuous_replay(binary, tmp_path / "good", stationary, truth,
                                         vo=vo, mode="recorded", profile=profile)
    assert series[-1, 0] == 6 and not series[:, -1].any()
    assert "5" in profile_study.drift(series)["drift_m"]


def test_external_estimator_replay_and_timeout(tmp_path):
    import pytest
    pytest.importorskip("kestrel_py")
    from kestrel_tools.benchmark import Benchmark
    from kestrel_tools.closed_loop import VisualInertial

    def stale(home):
        def estimate(t, imu, vo):
            if t == 0:
                return t, home, (0., 0., 0.), (1., 0., 0., 0.), 1., True
            return None
        return estimate

    result = (Benchmark("nominal", seeds=1, duration=8).add_controller("inertial", VisualInertial)
              .add_controller("silent", stale).run())
    report = result.generate_report(tmp_path)
    assert "Replay coverage" in (report / "report.md").read_text(encoding="utf-8")
    rows = result.rows
    assert rows[0]["status"] == "ok" and rows[0]["replay_coverage"] > .5
    assert rows[0]["replay_rmse_m"] is not None and not rows[0]["tracking_timeout"]
    assert rows[1]["tracking_timeout"] and rows[1]["outcome"] == "tracking_loss"
