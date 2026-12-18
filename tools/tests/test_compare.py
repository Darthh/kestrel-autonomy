"""The regression report marks lost seeds, unflyable scenarios and large metric changes."""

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
