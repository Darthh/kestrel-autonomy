"""The regression report marks lost seeds, unflyable scenarios and large metric changes."""

import json
from types import SimpleNamespace

import pytest

from kestrel_tools import compare, runner, utm


def _single(passed, rmse):
    return {"kind": "single", "seeds": 5, "passed": passed,
            "metrics": {"rmse_h": rmse, "max_err": 2.0, "nees_in_bounds": 0.95, "end_time": 300.0}}


def test_the_report_marks_regressions_improvements_and_new_scenarios():
    base = {"nominal": _single(5, 1.0), "gps_spoof": _single(3, 2.0), "broken": _single(5, 1.0)}
    head = {"nominal": _single(4, 1.5), "gps_spoof": _single(5, 2.05), "broken": {"error": "unknown key", "seeds": 5},
            "fresh": _single(5, 1.0)}
    report = compare.diff(base, head)
    rows = {line.split("`")[1]: line for line in report.splitlines() if line.startswith("| `")}
    assert "5/5 → 4/5 ❌" in rows["nominal"] and "RMS error (m) 1 → 1.5 ▼" in rows["nominal"]
    assert "3/5 → 5/5 ✅" in rows["gps_spoof"] and "▼" not in rows["gps_spoof"]  # 2.5 % is not a change
    assert "could not fly it: unknown key" in rows["broken"]
    assert "new, or base cannot fly it" in rows["fresh"]
    assert "**2 scenario(s) lost a passing seed or could not fly; 1 gained one.**" in report


def test_explicit_build_never_substitutes_a_different_binary(monkeypatch, tmp_path):
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    selected = tmp_path / "custom" / "renamed"
    selected.parent.mkdir()
    (tmp_path / "build").mkdir()
    (tmp_path / "build" / "kestrel_swarm").touch()
    (selected.parent / "kestrel_sim").touch()
    monkeypatch.setenv("KESTREL_SIM", str(selected))
    with pytest.raises(FileNotFoundError, match="renamed"):
        runner.find_sim()
    selected.touch()
    assert runner.find_sim() == selected
    with pytest.raises(FileNotFoundError, match="kestrel_swarm"):
        runner.find_sim("kestrel_swarm")
    sibling = selected.parent / "kestrel_swarm.exe"
    sibling.touch()
    assert runner.find_sim("kestrel_swarm") == sibling


def test_regression_report_includes_air_traffic_and_scores_each_seed_once(monkeypatch):
    monkeypatch.setattr(runner, "scenario_names", lambda: [])
    monkeypatch.setattr(runner, "swarm_names", lambda: [])
    monkeypatch.setattr(utm, "utm_names", lambda: ["corridor"])
    calls = []

    def fly(name, seed, out):
        return {"min_separation": seed * 10, "traffic_miss": None, "flights": [{"outcome": "completed", "changed": False}],
                "config": {"expect_utm_separation_min": "15"}}

    compute = utm.metrics

    def measure(run):
        calls.append(run["min_separation"])
        return compute(run)

    monkeypatch.setattr(utm, "run", fly)
    monkeypatch.setattr(utm, "metrics", measure)
    summary = compare.summarize(2)
    assert calls == [10, 20]
    assert summary["corridor"]["passed"] == 1
    assert "flight separation (m) 15" in compare.diff(summary, summary)


def _flights(monkeypatch, distances, passed, *, outcomes=None, ensemble=True):
    monkeypatch.setattr(runner, "scenario_names", lambda: ["survey"])
    monkeypatch.setattr(runner, "swarm_names", lambda: [])
    monkeypatch.setattr(utm, "utm_names", lambda: [])

    def run_many(names, seeds, out, workers):
        runs = []
        for seed in seeds:
            metrics = dict(_single(0, 1.)["metrics"], landing_error=distances[seed-1],
                           outcome=(outcomes or {}).get(seed, "completed"),
                           rth_after_vo_loss=seed * 2 if seed % 2 else None, rth_after_link_loss=None)
            runs.append(SimpleNamespace(seed=seed, metrics=metrics, checks=[SimpleNamespace(passed=seed in passed)],
                                        ensemble={"checks": [SimpleNamespace(passed=ensemble)]}))
        return list(reversed(runs))  # Pair actual seeds even if completion order changes.

    monkeypatch.setattr(runner, "run_many", run_many)
    return json.loads(json.dumps(compare.summarize(len(distances)), allow_nan=False))


def test_tails_exclude_failures_to_land_and_keep_the_worst_seed(monkeypatch):
    result = _flights(monkeypatch, [None, 0., 10., 2.], {2, 4})
    row = result["survey"]
    assert row["passed"] == 2
    assert row["pass_ci95"] == pytest.approx([.15004, .84996], abs=1e-5)
    assert row["nonlanded_seeds"] == [1]
    assert row["tails"]["landing_error"] == pytest.approx(
        dict(count=3, p50=2., p95=9.2, p99=9.84, worst=10., worst_seed=3))
    assert row["tails"]["rth_after_vo_loss"]["p50"] == 4.
    assert row["tails"]["rth_after_vo_loss"]["worst_seed"] == 3
    assert "rth_after_link_loss" not in row["tails"]
    report = compare.diff(result, result)
    for word in ("p50", "p95", "p99", "10 (seed 3)", "did not land", "VO loss", "Wilson"):
        assert word in report


def test_report_pairs_seeds_even_when_passing_counts_are_equal(monkeypatch):
    base = _flights(monkeypatch, [2., 3., None], {1, 2})
    head = _flights(monkeypatch, [None, 2., 3.], {2, 3}, outcomes={2: "rth:nav_degraded"})
    report = compare.diff(base, head)
    assert "lost 1" in report and "gained 3" in report
    assert "seed 2 (completed → rth:nav_degraded)" in report
    assert "1 scenario(s) lost a passing seed or could not fly; 1 gained one." in report


def test_ensemble_and_missing_landings_are_explicit(monkeypatch):
    result = _flights(monkeypatch, [None, None], {1, 2}, ensemble=False)
    row = result["survey"]
    assert row["passed"] == 0
    assert row["pass_ci95"] == pytest.approx([.34238, 1.], abs=1e-5)  # individual checks only
    assert row["nonlanded_seeds"] == [1, 2]
    assert row["tails"]["landing_error"]["p95"] is None
    assert row["tails"]["landing_error"]["worst_seed"] is None
    report = compare.diff(result, result)
    assert "ensemble failed" in report and "seed None" not in report
