"""The alternative filters (iterated ESKF, UKF, invariant EKF) must meet the same expectations as the ESKF."""

import os

import pytest

from kestrel_tools import rules, runner

SEEDS = range(1, int(os.environ.get("KESTREL_FILTER_SEEDS", "3")) + 1)


@pytest.mark.parametrize("scenario", ["gps_denied_survey", "gps_vo_loss"])
@pytest.mark.parametrize("filter_kind", ["ieskf", "ukf", "iekf"])
def test_alternative_filter_meets_scenario_expectations(filter_kind, scenario, tmp_path):
    runs = [runner.run(scenario, seed, tmp_path / filter_kind, overrides=(f"filter={filter_kind}",)) for seed in SEEDS]
    assert all(r.summary["filter"] == filter_kind for r in runs)
    failed = [f"seed {r.seed}: {c}" for r in runs for c in rules.evaluate(r) if not c.passed]
    assert not failed, "\n".join(failed)
