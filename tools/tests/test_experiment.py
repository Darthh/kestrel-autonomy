"""Designed experiments: parsing, the full factorial, bootstrap intervals, summaries, and a real run."""

import math

import numpy as np
import pytest

from kestrel_tools import experiment


def test_an_experiment_file_parses_into_a_full_factorial(tmp_path):
    exp = experiment.parse(
        """
        scenario = armor_column        # in scenarios/
        seeds = 1-3, 7
        factor comm_drop = 0 | 0.2 | 0.4
        factor agents = 3 | 4
        measures = custody, shot_down
        """
    )
    assert exp.seeds == [1, 2, 3, 7]
    assert exp.measures == ["custody", "shot_down"]
    points = exp.points()
    assert len(points) == 6
    assert points[0] == ("comm_drop=0", "agents=3") and points[-1] == ("comm_drop=0.4", "agents=4")
    assert len(set(points)) == 6
    # A level may hold commas and spaces, as platforms lines do.
    assert experiment.parse("scenario = nominal\nfactor platforms = tank red 3 0 0, apc red 3 10 0 | none\nmeasures = max_err").factors[0][1] == [
        "tank red 3 0 0, apc red 3 10 0", "none"]
    (tmp_path / "mine.cfg").write_text("name = mine\n")
    assert experiment.parse("scenario = mine.cfg\nmeasures = max_err", tmp_path).scenario == str(tmp_path / "mine.cfg")


@pytest.mark.parametrize("text", [
    "scenario = nominal\nmeasures = max_err\ncolour = red",                       # unknown key
    "scenario = nominal\nmeasures = max_err\nfactor a = 1 | 2\nfactor a = 3",      # factor twice
    "scenario = nominal\nmeasures = max_err\nfactor a = 1 | | 2",                 # empty level
    "scenario = nominal\nmeasures = max_err\nseeds = 0-3",                        # seed 0
    "scenario = nominal\nmeasures = max_err\nseeds = 3-1",                        # no seeds
    "scenario = nominal\nmeasures = max_err\nseeds = 1, 1",                       # a seed twice
    "scenario = nominal",                                                         # no measures
    "scenario = no_such_scenario\nmeasures = max_err",                            # no file
    "scenario nominal\nmeasures = max_err",                                       # no =
])
def test_a_bad_experiment_file_is_refused(text):
    with pytest.raises(ValueError):
        experiment.parse(text)


def test_bootstrap_interval_brackets_the_mean():
    x = np.random.default_rng(1).normal(10.0, 2.0, size=40)
    mean, lo, hi = experiment.interval(list(x))
    assert mean == pytest.approx(x.mean())
    assert lo < mean < hi
    assert hi - lo == pytest.approx(2 * 1.96 * 2.0 / math.sqrt(40), rel=0.3)  # about the normal-theory width
    assert experiment.interval([5.0, 5.0]) == (5.0, 5.0, 5.0)
    assert all(math.isnan(v) for v in experiment.interval([]))


def test_summary_counts_passes_and_skips_crashed_runs():
    exp = experiment.parse("scenario = nominal\nseeds = 1-3\nfactor wind_speed = 0 | 8\nmeasures = max_err, landing_error")
    jobs = [(p, s) for p in exp.points() for s in exp.seeds]
    results = [({"max_err": 1.0, "landing_error": 0.5}, True), ({"max_err": 2.0, "landing_error": None}, True), (None, False),
               ({"max_err": 4.0, "landing_error": 1.0}, False), ({"max_err": 6.0, "landing_error": 2.0}, True), ({"max_err": 8.0, "landing_error": 3.0}, True)]
    calm, windy = experiment.summarize(exp, jobs, results)
    assert calm["point"] == {"wind_speed": "0"} and calm["seeds"] == 3 and calm["passed"] == 2
    assert calm["max_err"][0] == pytest.approx(1.5) and calm["max_err"][3] == 2  # the crash has no measures
    assert calm["landing_error"][3] == 1                                         # nor does a missing sample
    assert windy["passed"] == 2 and windy["max_err"][0] == pytest.approx(6.0)
    table = experiment.markdown(exp, [calm, windy])
    assert "| wind_speed | passed | max_err | landing_error |" in table
    assert "| 0 | 2/3 | 1.5 [" in table and "(1 seeds)" in table
    with pytest.raises(KeyError, match="unknown measure"):
        experiment.measure({"max_err": 1.0}, "custodyy")


def test_a_small_experiment_runs_end_to_end(tmp_path):
    (tmp_path / "short.cfg").write_text((experiment.runner.scenario_path("nominal")).read_text() + "\nduration = 40\n")
    exp = experiment.parse("scenario = short.cfg\nseeds = 1-2\nfactor wind_speed = 0 | 10\nmeasures = max_err, rmse_h", tmp_path)
    rows = experiment.run(exp, tmp_path / "out", workers=4)
    assert [r["point"]["wind_speed"] for r in rows] == ["0", "10"]
    assert all(r["seeds"] == 2 and r["max_err"][3] == 2 and r["max_err"][0] > 0 for r in rows)
    lines = (tmp_path / "out" / "experiment.csv").read_text().splitlines()
    assert lines[0] == "wind_speed,seed,passed,max_err,rmse_h" and len(lines) == 5
    assert (tmp_path / "out" / "experiment.md").read_text().startswith("# Experiment on `short`")
