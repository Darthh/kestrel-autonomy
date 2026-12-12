"""Falsification: margins agree with pass/fail, and the search finds and writes out real failures."""

import numpy as np
import pytest

from kestrel_tools import falsify, rules, runner


def test_margins_agree_with_pass_and_fail(tmp_path):
    checks = rules.evaluate(runner.run("gps_vo_loss", 1, tmp_path))
    checks += rules.evaluate(runner.run("nominal", 1, tmp_path, ("gps_outages=200-500",)))
    assert any(not c.passed for c in checks), "the long outage over the landing should fail a check"
    for c in checks:
        assert (c.margin >= 0.0) == c.passed, str(c)


def test_templates_fill_ordered_windows_and_reject_bad_specs():
    knob = falsify.Knob.parse("gps_outages={0:100}-{+10:20}")
    assert knob.fill(np.array([0.5, 0.0])) == "50-60"
    assert falsify.Knob.parse("gps_jammers={0:600} {-300:300} {50:200}").fill(np.array([0.0, 0.5, 1.0])) == "0 0 200"
    for bad in ("wind_speed=7", "wind_speed={5:1}", "gps_outages={+1:2}"):
        with pytest.raises(ValueError):
            falsify.Knob.parse(bad)


def test_search_finds_a_failure_and_the_written_scenario_reproduces_it(tmp_path):
    knobs = [falsify.Knob.parse("gps_outages={0:500}-{+20:300}")]
    tried = falsify.search("nominal", knobs, [1], iterations=3, population=8)
    found = falsify.distinct_failures(tried, keep=1)
    assert found, "an outage covering the landing breaks nominal's landing limit"
    path = falsify.write_scenario("nominal", found[0], tmp_path / "nominal_falsified_1.cfg")
    replay = rules.evaluate(runner.run(str(path), found[0].seed, tmp_path))
    assert rules.robustness(replay) == pytest.approx(found[0].robustness)
