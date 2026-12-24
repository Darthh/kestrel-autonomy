"""Metric and rule logic on small synthetic runs, independent of the simulator."""

import json

import numpy as np
import pytest

from kestrel_tools import metrics, rules
from kestrel_tools.runner import Run, windows

ZERO_COLUMNS = ["px", "py", "pz", "vx", "vy", "vz", "yaw", "evx", "evy", "evz", "eyaw", "pxy", "pxz", "pyz", "syaw"]


def make_run(n=100, err=(1.0, 0.0, 0.0), var=1.0, **config):
    t = np.arange(n) * 0.1
    tel = {k: np.zeros(n) for k in ZERO_COLUMNS}
    tel.update(
        t=t, ex=np.full(n, err[0]), ey=np.full(n, err[1]), ez=np.full(n, err[2]),
        pxx=np.full(n, var), pyy=np.full(n, var), pzz=np.full(n, var),
        gps=np.ones(n), battery=np.linspace(100.0, 60.0, n),
    )
    summary = {"outcome": "completed", "end_time": float(t[-1]), "fence_radius": 500.0, "waypoints": [[0.0, 0.0]]}
    return Run("synthetic", 1, summary, tel, [], dict(config))


def test_nees_matches_hand_computation():
    np.testing.assert_allclose(metrics.position_nees(make_run(err=(2.0, 0.0, 0.0), var=4.0)), 1.0)


def test_nees_uses_cross_covariance():
    run = make_run(err=(1.0, 1.0, 0.0), var=1.0)
    run.telemetry["pxy"][:] = 0.5  # e' P^-1 e = 2 / 1.5
    np.testing.assert_allclose(metrics.position_nees(run), 4.0 / 3.0)


def test_glitch_error_only_counts_the_glitch_window():
    run = make_run(gps_glitches="2-5")
    run.telemetry["ex"][(run.col("t") >= 2) & (run.col("t") < 5)] = 7.0
    m = metrics.compute(run)
    assert m["max_err_glitch"] == pytest.approx(7.0)
    assert m["rmse_h"] > 1.0


def test_windows_parse_like_the_simulator():
    assert windows({"k": "60-300, 400-420.5"}, "k") == [(60.0, 300.0), (400.0, 420.5)]
    assert windows({"k": "none"}, "k") == []
    assert windows({}, "k") == []


def test_gps_outages_count_elapsed_intervals_and_pass_exact_limits():
    run = make_run(n=3001, expect_gps_denied_time_min="240", expect_gps_denied_time_max="240")
    run.telemetry["gps"][400:2800] = 0
    assert all(c.passed for c in rules.evaluate(run))
    run.telemetry["gps"][:] = 0
    assert metrics.compute(run)["gps_denied_time"] == 300
    run.telemetry["gps"][:-1] = 1
    assert metrics.compute(run)["gps_denied_time"] == 0
    run.summary["end_time"] = 300.025
    assert metrics.compute(run)["gps_denied_time"] == 0.025


def test_rules_report_pass_and_fail():
    checks = {c.rule: c for c in rules.evaluate(make_run(expect_outcome="completed", expect_rmse_max="0.5"))}
    assert checks["outcome"].passed
    assert not checks["rmse_max"].passed  # RMSE is 1.0 m
    assert "FAIL" in str(checks["rmse_max"])


def test_unknown_expectation_is_an_error():
    with pytest.raises(KeyError, match="expect_typo"):
        rules.evaluate(make_run(expect_typo="1"))


def test_swarm_metric_without_samples_fails_instead_of_crashing(monkeypatch):
    monkeypatch.setattr(metrics, "swarm_metrics", lambda data: {"custody": None})
    checks = rules.evaluate_swarm({"scenario": "s", "config": {"expect_custody_min": "0.8"}})
    assert len(checks) == 1 and not checks[0].passed
    assert "FAIL" in str(checks[0])


def test_vehicle_custody_matches_tracks_to_vehicles_without_identity():
    # Track 0 sits on vehicle 1 and track 1 on vehicle 0: swapped labels, both in custody.
    # A third track 50 m off its nearest vehicle is not.
    log = lambda vehicle, track: [[t, *vehicle, *track, 1.0] for t in (60.0, 61.0)]
    data = {"lane_done_by": [0], "lane_done_at": [1.0],
            "agent_runs": [{"id": 0, "failed_at": None, "outcome": "completed"}], "assignments": [], "duplicate_lanes": 0,
            "targets": [log((0, 0), (300, 1)), log((300, 0), (1, 0)), log((600, 0), (650, 0))]}
    m = metrics.swarm_metrics(data)
    assert m["custody"] == pytest.approx(2 / 3)
    assert m["track_error_mean"] == pytest.approx((1 + 1 + 50) / 3)


@pytest.mark.parametrize("rule,trigger,alarm", [
    ("imu_fault_within", "gyro_stuck", "imu_fault"),
    ("nav_switch_within", "gyro_offsets", "nav_channel_switch"),
    ("spoof_detected_within", "gps_spoofs", "gps_spoof_detected"),
    ("rth_after_link_loss_max", "link_lost", "rth"),
    ("rth_after_vo_loss_max", "vo_lost", "rth"),
])
def test_early_alarm_fails_the_timing_rule(rule, trigger, alarm):
    run = make_run(**{"expect_" + rule: "0.6", trigger: "5-10"})
    run.events = [{"kind": alarm, "t": 4.9, "detail": ""}, {"kind": trigger, "t": 5.0}]
    assert not rules.evaluate(run)[0].passed
    run.events[0]["t"] = 5.0
    assert rules.evaluate(run)[0].passed


def test_fence_is_relative_to_home_and_zones_expire_at_the_end():
    run = make_run(home="0 600", expect_fence_respected="yes", expect_nfz_respected="true")
    run.telemetry["py"][:] = 600
    run.telemetry["py"][50:] = 700
    run.summary["no_fly_zones"] = [[0, 700, 10, 0, 5]]
    m = metrics.compute(run)
    assert m["max_range"] == 100 and m["nfz_clearance"] == 90
    assert all(c.passed for c in rules.evaluate(run, m))
    for legacy in ([0, 700, 10, 0], [0, 700, 10, 0, None]):
        run.summary["no_fly_zones"] = [legacy]
        assert metrics.compute(run)["nfz_clearance"] == -10


@pytest.mark.parametrize("value", ["no", "false", "0"])
def test_boolean_limits_can_expect_a_negative_result(value):
    run = make_run(expect_fence_respected=value, expect_landed_on_deck=value,
                   expect_nfz_respected=value, expect_landing_within_3sigma=value)
    checks = rules.evaluate(run, {"max_range": 20, "fence_radius": 10, "on_deck": False,
                                   "nfz_clearance": -1, "landing_sigma": 1, "landing_error": 4})
    assert all(c.passed and c.margin >= 0 for c in checks)
    run.config = {"expect_fence_respected": "typo"}
    with pytest.raises(ValueError):
        rules.evaluate(run)


@pytest.mark.parametrize("outcome,error,limit", [
    ("timeout", None, "requires landing"),
    ("rth:link_lost", 6, "<= 4.2"),
])
def test_dashboard_reports_the_failing_seed_and_its_actual_limit(outcome, error, limit):
    from kestrel_tools import dashboard

    a, b = [make_run(expect_outcome="completed", expect_imu_fault_within="1",
                     expect_landing_within_3sigma="yes", gyro_stuck="2-5") for _ in range(2)]
    a.events = [{"kind": "imu_fault", "t": 2.1}]
    a.summary["landing_error"] = 8
    b.seed = 2
    b.summary.update(outcome=outcome, landing_error=error)
    a.telemetry["pxx"][:] = 100
    a.telemetry["px"][-1] = 8.0
    b.telemetry["px"][-1] = 6.0
    data = dashboard.build(iter([a, b]), seeds=2, traces=0, seconds=0)
    checks = data["scenarios"][0]["checks"]
    assert [row["worst"] for row in checks] == [outcome, None, error]
    assert checks[-1]["limit"] == limit
    assert data["overview"]["runs_passed"] == 1


def test_legacy_landing_requires_confirmation_and_zero_is_a_valid_distance():
    run = make_run(expect_landing_within_3sigma="false")
    assert not rules.evaluate(run)[0].passed
    run.events = [{"kind": "landed", "t": 9.9}]
    assert metrics.compute(run)["landing_error"] == 0.0
    run.summary["landing_error"] = None
    assert metrics.compute(run)["landing_sigma"] is None


@pytest.mark.parametrize("failure", [None, "seed", "ensemble", "swarm"])
def test_dashboard_writes_report_but_fails_the_job_on_regressions(tmp_path, monkeypatch, failure):
    from kestrel_tools import dashboard

    run = make_run(expect_outcome="timeout" if failure == "seed" else "completed")
    if failure == "ensemble":
        run.config["expect_anees_in_bounds_min"] = "1"
        run.telemetry["ex"][:] = 100
    swarm = {"name": "survey", "failures": ["seed 1: incomplete"] if failure == "swarm" else []}
    monkeypatch.setattr(dashboard.runner, "scenario_names", lambda: ["synthetic"])
    monkeypatch.setattr(dashboard.runner, "run_many", lambda *args: [run])
    monkeypatch.setattr(dashboard, "extras", lambda *args: {"swarm": [swarm]})
    monkeypatch.setattr(dashboard, "write_live", lambda out: True)
    status = dashboard.main(["--seeds", "1", "--traces", "0", "--out", str(tmp_path)])
    assert (tmp_path / "data.js").is_file()
    assert status == int(failure is not None)


def test_dashboard_parts_join_into_the_same_report(tmp_path, monkeypatch):
    from kestrel_tools import dashboard

    def flown(names, *args, **kwargs):
        run = make_run(expect_outcome="completed")
        run.scenario = names[0]
        return [run]

    def read(folder):
        data = json.loads((folder / "data.js").read_text(encoding="utf-8")[len("window.KESTREL = "):-2])
        for key in ("generated", "wall_seconds"):
            data["meta"].pop(key)
        data["filters"].pop("bench")
        return data

    monkeypatch.setattr(dashboard.runner, "scenario_names", lambda: list("abcde"))
    monkeypatch.setattr(dashboard.runner, "swarm_names", lambda: list("vwxyz"))
    monkeypatch.setattr(dashboard.runner, "run_many", flown)
    monkeypatch.setattr(dashboard, "_sweep", lambda *args: {"worst": [[1.0]]})
    monkeypatch.setattr(dashboard, "_swarm", lambda out, seeds, share: [
        {"name": name, "failures": []} for name in dashboard.runner.swarm_names()[share]])
    monkeypatch.setattr(dashboard, "write_live", lambda out: out.mkdir(exist_ok=True))
    assert dashboard.main(["--seeds", "1", "--traces", "0", "--out", str(tmp_path / "whole")]) == 0
    for k in (1, 2, 3):
        with pytest.raises(SystemExit):  # a missing part must stop the site, not shrink it
            dashboard.main(["--merge", str(tmp_path / "parts"), "--out", str(tmp_path / "joined")])
        assert dashboard.main(["--seeds", "1", "--traces", "0", "--part", f"{k}/3", "--out", str(tmp_path / "parts")]) == 0
    assert dashboard.main(["--merge", str(tmp_path / "parts"), "--out", str(tmp_path / "joined")]) == 0
    assert read(tmp_path / "joined") == read(tmp_path / "whole")
    assert [s["name"] for s in read(tmp_path / "joined")["scenarios"]] == list("abcde")
