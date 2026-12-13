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


@pytest.mark.parametrize("code", [-11, 1, 2, 134, 3221225477])
def test_only_input_rejections_are_invalid_samples(code, monkeypatch, tmp_path):
    def process(*args, **kwargs):
        assert kwargs["timeout"] > 0
        return runner.subprocess.CompletedProcess(args, code, stderr="diagnostic")

    monkeypatch.setattr(runner.subprocess, "run", process)
    score, seed, messages = falsify.evaluate("nominal", (), [7], tmp_path)
    assert (score > 0) == (code == 2)
    assert seed == 7 and ("invalid" if code == 2 else "crashed") in messages[0]


def test_timeout_is_a_failure(monkeypatch, tmp_path):
    def hang(cmd, **kwargs):
        raise runner.subprocess.TimeoutExpired(cmd, kwargs["timeout"])

    monkeypatch.setattr(runner.subprocess, "run", hang)
    score, _, messages = falsify.evaluate("nominal", (), [1], tmp_path)
    assert score < 0 and "timed out" in messages[0]
