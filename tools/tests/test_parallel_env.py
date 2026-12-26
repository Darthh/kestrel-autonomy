"""One policy per aircraft, compared step for step with the central Gymnasium environment."""
import json

import numpy as np
import pytest

from kestrel_tools.contingency import kestrel_py
from kestrel_tools.flight_env import FlightEnv

pytest.importorskip("pettingzoo")
from pettingzoo.test import parallel_api_test, parallel_seed_test

from kestrel_tools.parallel_env import parallel_env


@pytest.fixture(autouse=True)
def native():
    try:
        kestrel_py()
    except ImportError:
        pytest.skip("requires kestrel_py")


def test_parallel_api():
    parallel_api_test(parallel_env(agents=3), num_cycles=30)
    parallel_seed_test(parallel_env, num_cycles=20)


@pytest.mark.parametrize("controls", ["velocity", "motors"])
def test_joint_actions_reproduce_centralized_flight(controls):
    args = dict(task="wind", agents=2, controls=controls, horizon=12)
    team, pilots = FlightEnv(**args), parallel_env(**args)
    rows, _ = team.reset(seed=42)
    obs, _ = pilots.reset(seed=42)
    ids = pilots.possible_agents
    np.testing.assert_array_equal(rows, [obs[a] for a in ids])
    actions = [[0., 0., -1.], [.25, .1, -.2]] if controls == "velocity" else [[.65]*4, [.52]*4]
    for _ in range(12):
        rows, reward, end, limit, info = team.step(actions)
        # Action insertion order must not determine which aircraft gets a command.
        obs, rewards, ended, truncated, infos = pilots.step(dict(zip(ids[::-1], actions[::-1])))
        np.testing.assert_array_equal(rows, [obs[a] for a in ids])
        assert np.mean(list(rewards.values())) == pytest.approx(reward)
        assert all(ended[a] == end and truncated[a] == limit for a in ids)
        assert all(infos[a]["time_s"] == info["time_s"] for a in ids)
        if end or limit:
            break
    assert rewards[ids[0]] != rewards[ids[1]]
    assert limit and not pilots.agents
    assert pilots.step({}) == ({}, {}, {}, {}, {})


def test_policy_inputs_do_not_share_rows_or_expose_evaluator_state():
    env = parallel_env(agents=2)
    a, b = env.possible_agents

    def roll(second):
        env.reset(seed=4)
        for _ in range(5):
            obs, rewards, _, _, infos = env.step({a: [0., 0., -1.], b: second})
            assert obs[a].base is None and obs[b].base is None
            assert set(infos[a]) == {"time_s", "saturated"}
            assert env.observation_space(a).contains(obs[a])
        return obs, rewards, infos

    first, changed = roll([0., 0., 0.]), roll([1., -1., -1.])
    np.testing.assert_array_equal(first[0][a], changed[0][a])
    assert first[1][a] == changed[1][a] and first[2][a] == changed[2][a]
    assert not np.array_equal(first[0][b], changed[0][b])
    assert first[1][b] != changed[1][b]


def test_margins_and_cumulative_exposure_are_evaluator_only():
    env = parallel_env(agents=2, config="battery_start=40\nbattery_drain_hover=1",
                       separation_m=15., reserve_pct=41., energy_budget_pct=.2)
    env.reset(seed=2)
    agent = env.agents[0]
    start = env.evaluation()[agent]
    assert start["separation_margin_m"] == -1. and start["reserve_margin_pct"] == -1.
    assert start["energy_margin_pct"] == .2 and start["violation_s"] == 0.
    for _ in range(4):
        env.step({a: [0., 0., -1.] for a in env.agents})
    metrics = env.evaluation()
    json.dumps(metrics, allow_nan=False)
    for row in metrics.values():
        assert row["separation_violation_s"] == row["reserve_violation_s"] == pytest.approx(.4)
        assert row["energy_used_pct"] == pytest.approx(.35, abs=.01)
        assert row["energy_margin_pct"] == pytest.approx(-.15, abs=.01)
        assert row["energy_violation_s"] == pytest.approx(.2)
        assert row["violation_s"] == pytest.approx(.4)  # Overlapping violations count once.
    metrics[agent]["violation_s"] = 100.
    assert env.evaluation()[agent]["violation_s"] == pytest.approx(.4)
    env.reset(seed=2)
    assert env.evaluation()[agent] == start


def test_no_neighbor_or_partial_step():
    env = parallel_env(agents=1)
    env.reset(seed=1)
    agent = env.agents[0]
    initial = env.evaluation()
    assert initial[agent]["separation_margin_m"] is None
    json.dumps(initial, allow_nan=False)
    for commands in ({}, {"other": [0., 0., 0.]}, {agent: [0., 0., np.nan]}, {agent: [0., 0.]}):
        with pytest.raises(ValueError):
            env.step(commands)
        assert env.evaluation() == initial


def test_contact_stops_all_pilots_and_charges_only_elapsed_time():
    env = parallel_env(config="scene_boxes=1 -1 -8 1.1 1 0\nwind_speed=0\nwind_gust=0", separation_m=18.)
    env.reset(seed=2)
    for tick in range(1, 41):
        _, rewards, ends, limits, _ = env.step({a: [1., 0., -1.] for a in env.agents})
        if not env.agents:
            break
    assert all(ends.values()) and not any(limits.values()) and not env.agents
    assert set(rewards.values()) == {-20.}
    for row in env.evaluation().values():
        assert (tick-1)/10 < row["time_s"] < tick/10
        assert row["violation_s"] == pytest.approx(row["time_s"])


@pytest.mark.parametrize("limits", [{"separation_m": np.nan}, {"reserve_pct": -1}, {"energy_budget_pct": 101}])
def test_invalid_limits(limits):
    with pytest.raises(ValueError):
        parallel_env(**limits)
