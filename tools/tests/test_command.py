"""Simulation SDK contract and published multi-log evaluation."""

import json
import math

import pytest

from kestrel_tools import contingency, runner, validation


def bindings():
    try:
        return contingency.kestrel_py()
    except ImportError:
        pytest.skip("Build the flight SDK with KESTREL_PYTHON enabled")


def test_python_skill_observes_estimates_and_releases_control():
    sdk = bindings()
    seen = []

    def factory(args):
        assert args == [3.0]
        start = None

        def sample(state):
            nonlocal start
            if start is None:
                start = state["t"]
            seen.append(state)
            return {"kind": "hold" if state["t"] - start < args[0] else "done", "status": "sampling"}

        return sample

    assert not sdk.register_skill("test_sample", factory, sdk.API_VERSION + 1)
    assert sdk.register_skill("test_sample", factory, sdk.API_VERSION)
    assert not sdk.register_skill("test_sample", factory, sdk.API_VERSION)
    assert "test_sample" in sdk.skill_names()
    flight = sdk.Flight("name = sample\nskill = test_sample\nskill_args = 3\n", 1)
    flight.advance(300)
    assert flight.result()["outcome"] == "completed"
    assert len(seen) >= 30
    assert set(seen[0]) == {"position", "velocity", "battery", "sigma_h", "t", "altitude"}
    assert seen[-1]["t"] - seen[0]["t"] >= 3.0


def test_python_skill_rejects_a_nonfinite_request():
    sdk = bindings()
    assert sdk.register_skill("test_invalid", lambda _: lambda v: {"kind": "goto", "target": [math.nan, 0, 0]}, 1)
    flight = sdk.Flight("name = invalid\nskill = test_invalid\n", 1)
    with pytest.raises(ValueError, match="finite"):
        flight.advance(100)


def test_recorded_scores_include_complete_comparable_cases():
    result = json.loads((runner.ROOT / "docs/results/validation.json").read_text(encoding="utf-8"))
    assert result["reference"] == validation.REFERENCE
    assert result["seeds"] >= 2
    assert {x["sequence"] for x in result["logs"]} == set(validation.RECORDINGS)
    for log in result["logs"]:
        assert len(log["sha256"]["imu.csv"]) == 64
        rows = [r for r in result["rows"] if r["sequence"] == log["sequence"] and r["velocity"] == "synthetic"]
        assert {(r["mode"], r["imu_noise_scale"]) for r in rows} == {
            (mode, scale) for mode in ("aided", "denied", "inertial") for scale in (1, 8)}
        for r in rows:
            assert 0 <= r["rmse_h"] <= r["max_h"]
            assert 0 <= r["nees_inside"] <= 1 and r["seeds"] == result["seeds"]
