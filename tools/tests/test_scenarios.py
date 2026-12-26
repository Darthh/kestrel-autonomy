"""Monte Carlo regression: every scenario x seed must meet its scenario file's expectations."""

import os

import pytest

from kestrel_tools import runner

SEEDS = range(1, int(os.environ.get("KESTREL_SEEDS", "5")) + 1)
SCENARIOS = runner.scenario_names()


@pytest.fixture(scope="session")
def runs_dir(tmp_path_factory):
    return tmp_path_factory.mktemp("runs")


@pytest.fixture(scope="session")
def suite(runs_dir):
    """Runs everything once, in parallel."""
    # The short uploaded plan has few independent fixes. Use its documented 20-flight
    # ensemble even in quick CI so a pair of correlated final approaches cannot dominate.
    regular = [s for s in SCENARIOS if s != "gcs_mission"]
    runs = runner.run_many(regular, SEEDS, runs_dir)
    runs.extend(runner.run_many(["gcs_mission"], range(1, max(20, len(SEEDS)) + 1), runs_dir))
    return {(r.scenario, r.seed): r for r in runs}


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("scenario", SCENARIOS)
def test_run_meets_its_expectations(scenario, seed, suite):
    checks = suite[(scenario, seed)].checks
    assert checks, f"{scenario}.cfg has no per-run expect_ lines"
    failed = [str(c) for c in checks if not c.passed]
    assert not failed, "\n".join(failed)


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_filter_is_consistent_across_seeds(scenario, suite):
    checks = suite[(scenario, SEEDS[0])].ensemble["checks"]
    if not checks:
        pytest.skip(f"{scenario}.cfg declares no consistency expectation (the filter is fed lies on purpose)")
    failed = [str(c) for c in checks if not c.passed]
    assert not failed, "\n".join(failed)


def test_simulator_rejects_unknown_scenario_keys(runs_dir):
    with pytest.raises(RuntimeError, match="unknown scenario key 'gps_outage'"):
        runner.run("nominal", 1, runs_dir / "bad", overrides=("gps_outage=10-20",))


@pytest.mark.parametrize("scenario", ["nominal", "ship_recovery"])
def test_airborne_timeout_has_no_landing_score(scenario, tmp_path):
    run = runner.run(scenario, 1, tmp_path, ("duration=10", "expect_landing_within_3sigma=true"))
    assert run.summary["outcome"] == "timeout" and run.col("pz")[-1] < -20
    checks = [c for c in run.checks if c.rule.startswith("landing_")]
    assert len(checks) == 2
    assert all(c.actual is None and not c.passed and c.margin < 0 for c in checks)
