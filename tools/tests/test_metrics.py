"""Metric and rule logic on small synthetic runs, independent of the simulator."""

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
