"""Filter consistency on synthetic telemetry, the dashboard's report, and how batches of flights are read back."""

import json
import math

import numpy as np
import pytest

from kestrel_tools import dashboard, metrics, runner
from kestrel_tools.runner import Check, Run, windows

ZERO_COLUMNS = ["px", "py", "pz", "vx", "vy", "vz", "yaw", "wing", "evx", "evy", "evz", "eyaw", "pxy", "pxz", "pyz", "syaw"]


def make_run(n=100, err=(1.0, 0.0, 0.0), var=1.0, checks=(), **scored):
    t = np.arange(n) * 0.1
    tel = {k: np.zeros(n) for k in ZERO_COLUMNS}
    tel.update(
        t=t, ex=np.full(n, err[0]), ey=np.full(n, err[1]), ez=np.full(n, err[2]),
        pxx=np.full(n, var), pyy=np.full(n, var), pzz=np.full(n, var),
        gps=np.ones(n), battery=np.linspace(100.0, 60.0, n),
    )
    summary = {"outcome": "completed", "end_time": float(t[-1]), "fence_radius": 500.0, "waypoints": [[0.0, 0.0]]}
    m = dict.fromkeys(("rmse_h", "max_err", "landing_error", "rth_time", "min_battery", "max_err_denied", "max_range", "rth_after_link_loss"), 1.0)
    run = Run("synthetic", 1, summary, tel, [], {}, m | {"outcome": "completed", "end_time": float(t[-1])} | scored, list(checks))
    run.ensemble = metrics.ensemble_nees([run]) | {"checks": []}
    return run


def test_nees_matches_hand_computation():
    np.testing.assert_allclose(metrics.position_nees(make_run(err=(2.0, 0.0, 0.0), var=4.0)), 1.0)


def test_nees_uses_cross_covariance():
    run = make_run(err=(1.0, 1.0, 0.0), var=1.0)
    run.telemetry["pxy"][:] = 0.5  # e' P^-1 e = 2 / 1.5
    np.testing.assert_allclose(metrics.position_nees(run), 4.0 / 3.0)


def test_windows_parse_like_the_simulator():
    assert windows({"k": "60-300, 400-420.5"}, "k") == [(60.0, 300.0), (400.0, 420.5)]
    assert windows({"k": "none"}, "k") == []
    assert windows({}, "k") == []


def test_dashboard_reports_the_failing_seed_and_its_actual_limit():
    def sigma(passed, actual, limit, margin):
        return Check("landing_within_3sigma", "Landing error within 3-sigma", passed, actual, limit, margin)

    a = make_run(checks=[Check("outcome", "Mission outcome", True, "completed", "completed", 1.0), sigma(True, 8.0, "<= 30.1", 0.7)])
    for actual, limit, margin in ((None, "requires landing", -1.0), (6.0, "<= 4.2", -0.4)):
        b = make_run(checks=[Check("outcome", "Mission outcome", False, "timeout", "completed", -1.0), sigma(False, actual, limit, margin)])
        b.seed = 2
        data = dashboard.build(iter([a, b]), seeds=2, traces=0, seconds=0)
        checks = data["scenarios"][0]["checks"]
        assert [row["worst"] for row in checks] == ["timeout", actual] and checks[-1]["limit"] == limit
        assert [row["passed"] for row in checks] == [1, 1] and data["overview"]["runs_passed"] == 1


@pytest.mark.parametrize("failure", [None, "seed", "ensemble", "swarm"])
def test_dashboard_writes_report_but_fails_the_job_on_regressions(tmp_path, monkeypatch, failure):
    run = make_run(checks=[Check("outcome", "", failure != "seed", "completed", "")])
    run.ensemble["checks"] = [Check("anees_in_bounds_min", "", failure != "ensemble", 0.5, "")]
    swarm = {"name": "survey", "failures": ["seed 1: incomplete"] if failure == "swarm" else []}
    monkeypatch.setattr(dashboard.runner, "scenario_names", lambda: ["synthetic"])
    monkeypatch.setattr(dashboard.runner, "run_many", lambda *args: [run])
    monkeypatch.setattr(dashboard, "extras", lambda *args: {"swarm": [swarm]})
    monkeypatch.setattr(dashboard, "write_live", lambda out: True)
    status = dashboard.main(["--seeds", "1", "--traces", "0", "--out", str(tmp_path)])
    assert (tmp_path / "data.js").is_file()
    assert status == int(failure is not None)


def test_dashboard_parts_join_into_the_same_report(tmp_path, monkeypatch):
    def flown(names, *args, **kwargs):
        if "overrides" in kwargs:
            assert kwargs["scores_only"]
        run = make_run(checks=[Check("outcome", "", True, "completed", "")])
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
        {"name": name, "seeds": seeds, "failures": []} for name in dashboard.runner.swarm_names()[share]])
    monkeypatch.setattr(dashboard, "write_live", lambda out: out.mkdir(exist_ok=True))
    assert dashboard.main(["--seeds", "1", "--traces", "0", "--out", str(tmp_path / "whole")]) == 0
    for k in (1, 2, 3):
        with pytest.raises(SystemExit):  # a missing part must stop the site, not shrink it
            dashboard.main(["--merge", str(tmp_path / "parts"), "--out", str(tmp_path / "joined")])
        assert dashboard.main(["--seeds", "1", "--traces", "0", "--part", f"{k}/3", "--out", str(tmp_path / "parts")]) == 0
    assert dashboard.main(["--merge", str(tmp_path / "parts"), "--out", str(tmp_path / "joined")]) == 0
    assert read(tmp_path / "joined") == read(tmp_path / "whole")
    for name in "abcde":  # where every seed flew is in files of their own, for the 3D view
        track = json.loads((tmp_path / "joined" / "tracks" / f"{name}.json").read_text(encoding="utf-8"))
        assert track["airframe"] == "multirotor" and [len(track["seeds"][0][k]) for k in ("n", "e", "u", "yaw")] == [10] * 4
        assert "tracks" not in read(tmp_path / "whole")["scenarios"][0]
    assert [s["name"] for s in read(tmp_path / "joined")["scenarios"]] == list("abcde")
    parts = tmp_path / "parts"
    source = read(tmp_path / "whole")["meta"]["commit"]
    monkeypatch.setattr(dashboard, "_commit", lambda: "another")
    assert dashboard.merge(parts)["meta"]["commit"] == source
    second = parts / "part-2.json"
    original = second.read_text(encoding="utf-8")
    for edit in (lambda p: p["meta"].update(commit="different"),
                 lambda p: p["meta"].update(seeds=2),
                 lambda p: p["scenarios"][0]["per_seed"][0].update(seed=2),
                 lambda p: p["scenarios"].pop(),
                 lambda p: p["swarm"][0].update(name="v"),
                 lambda p: p["filters"]["rows"].pop()):
        part = json.loads(original)
        edit(part)
        second.write_text(json.dumps(part), encoding="utf-8")
        with pytest.raises(SystemExit):
            dashboard.merge(parts)


def test_flights_come_back_scored_and_in_order(tmp_path):
    calm, refused, late = runner.fly([("nominal", 1), ("nominal", 2, ["wind_speed=fast"], ()), ("nominal", 1, ["duration=20", "wind_speed={0:10}"], [0.5])])
    assert calm.robustness > 0 and calm.failed == [] and calm.metrics["outcome"] == "completed" and calm.events[0]["kind"]
    assert refused.refused and refused.robustness == math.inf and "wind_speed" in refused.failed[0], "not a failure of the autonomy"
    assert late.overrides == ("duration=20", "wind_speed=5") and late.robustness < 0 and "FAIL" in late.failed[0]
    assert runner.fly([]) == []
    accented = tmp_path / "été.cfg"
    accented.write_text("duration = 5\nexpect_outcome = timeout\n", encoding="utf-8")
    assert runner.fly([(str(accented), 1)])[0].robustness == 1.0


@pytest.mark.parametrize("code", [-11, 1, 134, 3221225477, None])
def test_a_crash_or_timeout_is_pinned_on_the_flight_that_caused_it(code, monkeypatch):
    real = runner.subprocess.run

    def process(cmd, **kwargs):
        assert kwargs["timeout"] > 0
        if "\t7\t" not in kwargs["input"]:
            return real(cmd, **kwargs)
        if code is None:
            raise runner.subprocess.TimeoutExpired(cmd, kwargs["timeout"])
        return runner.subprocess.CompletedProcess(cmd, code, stdout="", stderr="diagnostic")

    monkeypatch.setattr(runner.subprocess, "run", process)
    good, bad = runner.fly([("nominal", 1, ["duration=5"], ()), ("nominal", 7)])
    assert good.error == "" and good.checks
    assert bad.robustness == -math.inf and not bad.refused and ("timed out" if code is None else "diagnostic") in bad.failed[0]
