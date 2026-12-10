"""Monte Carlo regression: every scenario x seed must meet its scenario file's expectations."""

import os

import pytest

from kestrel_tools import rules, runner

SEEDS = range(1, int(os.environ.get("KESTREL_SEEDS", "5")) + 1)
SCENARIOS = runner.scenario_names()


@pytest.fixture(scope="session")
def runs_dir(tmp_path_factory):
    return tmp_path_factory.mktemp("runs")


@pytest.fixture(scope="session")
def suite(runs_dir):
    """Runs everything once, in parallel."""
    return {(r.scenario, r.seed): r for r in runner.run_many(SCENARIOS, SEEDS, runs_dir)}


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("scenario", SCENARIOS)
def test_run_meets_its_expectations(scenario, seed, suite):
    checks = rules.evaluate(suite[(scenario, seed)])
    assert checks, f"{scenario}.cfg has no per-run expect_ lines"
    failed = [str(c) for c in checks if not c.passed]
    assert not failed, "\n".join(failed)


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_filter_is_consistent_across_seeds(scenario, suite):
    checks = rules.evaluate_ensemble([suite[(scenario, s)] for s in SEEDS])
    if not checks:
        pytest.skip(f"{scenario}.cfg declares no consistency expectation (the filter is fed lies on purpose)")
    failed = [str(c) for c in checks if not c.passed]
    assert not failed, "\n".join(failed)


def test_simulator_rejects_unknown_scenario_keys(runs_dir):
    with pytest.raises(RuntimeError, match="unknown scenario key 'gps_outage'"):
        runner.run("nominal", 1, runs_dir / "bad", overrides=("gps_outage=10-20",))
