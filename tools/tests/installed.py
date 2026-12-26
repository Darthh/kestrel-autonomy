"""Checks an installed package, away from the source: run it with the environment's own Python."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path = [p for p in sys.path if p and Path(p).resolve() not in (here, here.parent)]
os.environ.pop("KESTREL_SIM", None)


def check(folder):
    os.chdir(folder)
    # A build folder lying about in the working directory must not be loaded.
    Path("build").mkdir()
    Path("build/kestrel_py.py").write_text("raise SystemExit('loaded code from the working directory')")
    import kestrel_tools
    from kestrel_tools import atlas, drone, runner
    from kestrel_tools.contingency import kestrel_py
    assert runner.INSTALLED and here.parents[1] not in Path(kestrel_tools.__file__).resolve().parents, kestrel_tools.__file__
    assert len(runner.scenario_names()) > 20
    kestrel = lambda *a: subprocess.run([sys.executable, "-m", "kestrel_tools.cli", *a], check=True, capture_output=True, text=True).stdout
    assert "gps_denied_survey" in kestrel("list")
    kestrel("sim", "nominal", "--seed", "3", "--out", "run")
    assert "completed" in Path("run/summary.json").read_text()
    # Both the program and the extension must find their own data without the build tree.
    scenario = "map_nav_mission_bay"
    assert (runner.PACKAGE / "SHA256SUMS").stat().st_size > 0
    kestrel("sim", scenario, "--seed", "3", "--out", "map")
    summary = json.loads(Path("map/summary.json").read_text())
    assert summary["outcome"] == "completed"
    assert atlas.decode("mission-bay").is_relative_to(runner.PACKAGE)
    repeat = runner.run(scenario, 3, Path("repeat"))
    assert repeat.summary == summary
    flight = kestrel_py().Flight(runner.scenario_path(scenario).read_text(), 3)
    flight.advance(5.0)
    assert flight.time() >= 5.0
    kestrel("swarm", "swarm_search", "--seed", "1", "--out", "swarm")
    assert "plain Monte Carlo" in kestrel("study", "failure", "nominal", "--runs", "4", "--levels", "1", "--vary", "wind_speed={0:5}")
    flight = kestrel_py().Flight(runner.scenario_path("nominal").read_text(), 1)
    flight.advance(5.0)
    assert flight.time() >= 5.0
    with drone.simulate(speed=20) as d:
        d.takeoff(15)
        assert d.position[2] > 12


if __name__ == "__main__":
    start = os.getcwd()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        try:
            check(folder)
        finally:
            os.chdir(start)
    print("installed copy works")
