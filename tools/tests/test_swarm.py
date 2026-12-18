"""Multi-vehicle search: every swarm scenario x seed must meet its expectations."""

import os

import pytest

from kestrel_tools import rules, runner

SEEDS = range(1, int(os.environ.get("KESTREL_SWARM_SEEDS", "3")) + 1)


def test_unobserved_intruder_cannot_pass_a_close_encounter_or_well_clear_check(tmp_path):
    data = runner.run_swarm("swarm_daa_blind", 1, tmp_path, (
        "duration=10", "expect_well_clear_lost_max=0", "expect_lanes_completed=0",
    ))
    assert data["config"]["duration"] == "10"
    assert data["intruder_miss"] is None and data["well_clear_lost"] is None
    checks = {c.rule: c.passed for c in rules.evaluate_swarm(data)}
    assert checks["lanes_completed"]
    assert not checks["intruder_miss_max"] and not checks["well_clear_lost_max"]


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("scenario", runner.swarm_names())
def test_swarm_meets_its_expectations(scenario, seed, tmp_path):
    data = runner.run_swarm(scenario, seed, tmp_path)
    checks = rules.evaluate_swarm(data)
    assert checks, f"{scenario}.cfg has no expect_ lines"
    failed = [str(c) for c in checks if not c.passed]
    assert not failed, "\n".join(failed)
