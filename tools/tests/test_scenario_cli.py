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
