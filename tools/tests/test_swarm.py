"""Multi-vehicle search: every swarm scenario x seed must meet its expectations."""

import os

import pytest

from kestrel_tools import rules, runner

SEEDS = range(1, int(os.environ.get("KESTREL_SWARM_SEEDS", "3")) + 1)


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("scenario", runner.swarm_names())
def test_swarm_meets_its_expectations(scenario, seed, tmp_path):
    data = runner.run_swarm(scenario, seed, tmp_path)
    checks = rules.evaluate_swarm(data)
    assert checks, f"{scenario}.cfg has no expect_ lines"
    failed = [str(c) for c in checks if not c.passed]
    assert not failed, "\n".join(failed)
