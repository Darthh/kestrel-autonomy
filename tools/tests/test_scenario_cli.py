"""Scenario commands reject invalid requests before writing and report failed output."""

import json
from pathlib import Path
import subprocess

import pytest

from kestrel_tools import runner


def run(binary, scenario, out, *args):
    cmd = [runner.find_sim(binary), runner.scenario_path(scenario), "--out", out, "--set", "duration=5", *args]
    return subprocess.run(cmd, text=True, capture_output=True, timeout=30)


@pytest.mark.parametrize("binary,scenario", [
    ("kestrel_sim", "nominal"), ("kestrel_swarm", "swarm_search"), ("kestrel_utm", "utm_corridor"),
])
@pytest.mark.parametrize("seed", ["-1", "2oops", "18446744073709551616"])
def test_invalid_seed_is_an_input_error(binary, scenario, seed, tmp_path):
    result = run(binary, scenario, tmp_path, "--seed", seed)
    assert result.returncode == 2 and "seed" in result.stderr
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("args", [
    ["--seeds", "1-3,3-5"], ["--seeds", "1,01"], ["--seeds", "4,"], ["--seeds", "1-2-3"],
    ["--seed", "1", "--seeds", "2"], ["--threads", "0"], ["--threads", "1x"], ["--set", "seed=1.5"],
])
def test_bad_batch_does_not_start(args, tmp_path):
    result = run("kestrel_sim", "nominal", tmp_path, *args)
    assert result.returncode == 2
    assert not list(tmp_path.iterdir())


def test_batch_can_end_at_the_largest_seed(tmp_path):
    last = 2**64 - 1
    result = run("kestrel_sim", "nominal", tmp_path, "--seeds", f"0,{last-1}-{last}", "--threads", "2", "--log")
    assert result.returncode == 0, result.stderr
    for seed in (0, last - 1, last):
        folder = tmp_path / str(seed)
        assert json.loads((folder / "summary.json").read_text(encoding="utf-8"))["seed"] == seed
        assert (folder / "telemetry.klog").stat().st_size > 0


@pytest.mark.skipif(not Path("/dev/full").exists(), reason="requires the Linux full device")
@pytest.mark.parametrize("binary,scenario,filename", [
    ("kestrel_sim", "nominal", "telemetry.csv"), ("kestrel_swarm", "swarm_search", "swarm.json"),
    ("kestrel_utm", "utm_corridor", "utm.json"),
])
def test_late_write_failure_is_a_runtime_error(binary, scenario, filename, tmp_path):
    (tmp_path / filename).symlink_to("/dev/full")
    result = run(binary, scenario, tmp_path)
    assert result.returncode == 1 and filename in result.stderr
    assert not result.stdout


@pytest.mark.parametrize("binary,scenario,passes,fails", [
    ("kestrel_sim", "nominal", "expect_max_error_max=50", "expect_max_error_max=0"),
    ("kestrel_swarm", "swarm_search", "expect_max_nav_error_max=50", "expect_max_nav_error_max=0"),
])
def test_check_scores_the_run_and_exits_by_the_verdict(binary, scenario, passes, fails, tmp_path):
    plan = tmp_path / "plan.cfg"
    lines = runner.scenario_path(scenario).read_text(encoding="utf-8").splitlines()
    plan.write_text("\n".join(line for line in lines if not line.startswith("expect_")), encoding="utf-8")
    refused = run(binary, str(plan), tmp_path / "none", "--check")
    assert refused.returncode == 2 and "no expect_ lines" in refused.stderr
    typo = run(binary, str(plan), tmp_path / "none", "--check", "--set", "expect_typo=1")
    assert typo.returncode == 2 and "expect_typo" in typo.stderr
    assert not (tmp_path / "none").exists()
    assert run(binary, str(plan), tmp_path / "off", "--set", fails).returncode == 0, "expectations count only with --check"
    for limit, code, word in ((passes, 0, "PASS"), (fails, 3, "FAIL")):
        result = run(binary, str(plan), tmp_path / word, "--check", "--set", limit)
        assert result.returncode == code and f"  {word}  Worst" in result.stdout, result.stderr
        score = json.loads((tmp_path / word / "score.json").read_text(encoding="utf-8"))
        assert [c["passed"] for c in score["checks"]] == [code == 0] and len(score["metrics"]) > 15


def test_check_scores_a_batch_and_all_its_seeds_together(tmp_path):
    ok = run("kestrel_sim", "nominal", tmp_path / "a", "--seeds", "1-3", "--check", "--set", "expect_outcome=timeout",
             "--set", "expect_landing_error_max=1", "--set", "expect_anees_in_bounds_min=0", "--set", "expect_events=")
    assert ok.returncode == 3 and "0 of 3 seeds passed every check" in ok.stdout, "a flight cut at 5 s has not landed"
    assert "PASS  Share of time ensemble NEES" in ok.stdout.splitlines()[-1]
    together = json.loads((tmp_path / "a" / "ensemble.json").read_text(encoding="utf-8"))
    assert len(together["anees"]) == 51 and together["checks"][0]["passed"]
    assert all((tmp_path / "a" / str(s) / "score.json").is_file() for s in (1, 2, 3))


def test_unchecked_run_discards_old_scores_and_optional_files(tmp_path):
    note = tmp_path / "notes.txt"
    note.write_text("keep", encoding="utf-8")
    result = run("kestrel_sim", "gps_denied_survey", tmp_path, "--check", "--log", "--seed", "1")
    assert result.returncode in (0, 3), result.stderr
    score = tmp_path / "score.json"
    checked = score.read_bytes()
    assert (tmp_path / "telemetry.klog").is_file()
    truth = tmp_path / "truth.tum"  # as --sensors leaves it
    truth.write_text("the path of the flight before", encoding="utf-8")
    assert run("kestrel_sim", "gps_vo_loss", tmp_path, "--seed", "2").returncode == 0
    assert not score.exists() and not (tmp_path / "telemetry.klog").exists() and not truth.exists()
    assert note.read_text(encoding="utf-8") == "keep"
    score.write_bytes(checked)
    flight = runner.load_run(tmp_path)
    assert flight.seed == 2 and not flight.metrics and not flight.checks
    assert run("kestrel_sim", "gps_denied_survey", tmp_path, "--check", "--seed", "2").returncode in (0, 3)
    score.write_bytes(checked)
    with pytest.raises(ValueError, match="Score does not match"):
        runner.load_run(tmp_path)


def test_lidar_log_is_written_only_when_asked_for(tmp_path):
    log = tmp_path / "lidar_scan.csv"
    assert run("kestrel_sim", "env_warehouse", tmp_path, "--set", "duration=2", "--lidar-log").returncode == 0
    assert log.read_text(encoding="utf-8").startswith("t,ring,") and len(log.read_text(encoding="utf-8").splitlines()) > 100
    assert run("kestrel_sim", "env_warehouse", tmp_path, "--set", "duration=2").returncode == 0
    assert not log.exists()
    result = run("kestrel_sim", "nominal", tmp_path / "other", "--lidar-log")
    assert result.returncode == 2 and "lidar_motion_comp" in result.stderr and not (tmp_path / "other").exists()


def test_swarm_and_batch_do_not_leave_old_verdicts(tmp_path):
    unrelated = tmp_path / "ensemble.json"
    unrelated.write_text("{}", encoding="utf-8")
    assert run("kestrel_sim", "nominal", tmp_path, "--seeds", "1-2").returncode == 0
    assert unrelated.read_text(encoding="utf-8") == "{}"
    for binary, scenario, args, path in (
        ("kestrel_swarm", "swarm_search", [], "score.json"),
        ("kestrel_sim", "nominal", ["--seeds", "1-2"], "ensemble.json"),
    ):
        assert run(binary, scenario, tmp_path, "--check", *args).returncode in (0, 3)
        assert (tmp_path / path).is_file()
        assert run(binary, scenario, tmp_path, *args).returncode == 0
        assert not (tmp_path / path).exists()


def test_scores_only_skips_csv_and_matches_the_full_batch(tmp_path, monkeypatch):
    args = (["nominal"], [1, 2], tmp_path)
    full = runner.run_many(*args, overrides=("duration=5",))
    monkeypatch.setattr(runner, "_telemetry", lambda path: pytest.fail("read telemetry"))
    scores = runner.run_many(*args, overrides=("duration=5",), scores_only=True)
    assert len(scores) == len(full) == 2
    for run, expected in zip(scores, full):
        assert run.metrics == expected.metrics and run.checks == expected.checks
        assert run.ensemble == expected.ensemble and not run.telemetry and not run.events


def test_one_drone_and_a_small_radio_budget_fly_as_a_swarm(tmp_path):
    one = run("kestrel_swarm", "nominal", tmp_path / "one")  # what the station exports for a single aircraft
    assert one.returncode == 0, one.stderr
    narrow = run("kestrel_swarm", "swarm_search", tmp_path / "narrow", "--set", "duration=150", "--set", "comm_bandwidth=1.5")
    assert narrow.returncode == 0 and '"avoiding"' in (tmp_path / "narrow" / "swarm.json").read_text(), "beacons still go out"


def study(*args):
    return subprocess.run([runner.find_sim("kestrel_study"), *map(str, args), "--scenarios", runner.SCENARIO_DIR], text=True, capture_output=True, timeout=180)


def test_studies_run_from_the_command_line(tmp_path):
    late = "gps_outages={200:260}-{+200:300}"  # no GPS for the landing
    found = study("falsify", "nominal", "--vary", late, "--iterations", 1, "--population", 4, "--keep", 1, "--out", tmp_path)
    assert found.returncode == 1 and "4 flights" in found.stdout, found.stderr
    replay = run("kestrel_sim", str(tmp_path / "nominal_falsified_1.cfg"), tmp_path / "replay", "--check", "--set", "duration=600")
    assert replay.returncode == 3 and "FAIL" in replay.stdout
    fine = study("falsify", "nominal", "--vary", "wind_speed={0:1}", "--iterations", 1, "--population", 2, "--out", tmp_path / "none")
    assert fine.returncode == 0 and "no failure found" in fine.stdout and not (tmp_path / "none").exists()
    sobol = study("sobol", "nominal", "--vary", "wind_speed={0:9}", "--metric", "max_err", "--metric", "robustness", "-n", 3, "--set", "duration=20")
    assert sobol.returncode == 0 and "12 runs" in sobol.stdout and "seed (noise)" in sobol.stdout, sobol.stderr
    odds = study("failure", "nominal", "--vary", "wind_speed={0:9}", "--runs", 4, "--levels", 1, "--mc-runs", 4, "--set", "duration=20")
    assert odds.returncode == 0 and "plain Monte Carlo, 4 runs: 1," in odds.stdout, "cut short, every flight fails"
    plan = tmp_path / "radio.exp"
    swarm = runner.scenario_path("swarm_search").read_text(encoding="utf-8")
    (tmp_path / "short.cfg").write_text(swarm + "\nduration = 20\n", encoding="utf-8")  # whole flights take minutes in the coverage build
    plan.write_text("scenario = short.cfg\nseeds = 1-2\nfactor comm_drop = 0 | 0.5\nmeasures = lanes_completed, shot_down\n", encoding="utf-8")
    table = study("experiment", plan, "--out", tmp_path / "radio")
    assert table.returncode == 0 and table.stdout == (tmp_path / "radio" / "experiment.md").read_text(encoding="utf-8")
    assert len((tmp_path / "radio" / "experiment.csv").read_text(encoding="utf-8").splitlines()) == 5


@pytest.mark.parametrize("args", [
    ["falsify", "nominal"], ["falsify", "nominal", "--vary", "wind_speed=3"], ["falsify", "no_such", "--vary", "wind_speed={0:1}"],
    ["sobol", "nominal", "--vary", "wind_speed={0:1}", "-n", "0"], ["guess", "nominal", "--vary", "wind_speed={0:1}"], ["falsify"],
    ["failure", "nominal", "--vary", "wind_sped={0:1}", "--runs", "2"], ["experiment", "no_such.exp"],
])
def test_a_bad_study_is_an_input_error(args):
    result = study(*args)
    assert result.returncode == 2 and result.stderr.startswith("kestrel_study: ") and not result.stdout
