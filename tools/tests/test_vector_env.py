"""The batched contingency environment: kestrel_py.Batch under a gymnasium VectorEnv."""

import numpy as np
import pytest

from kestrel_tools import contingency

try:
    contingency.kestrel_py().Batch
    HAVE_BATCH = True
except (ImportError, AttributeError):
    HAVE_BATCH = False

needs_batch = pytest.mark.skipif(not HAVE_BATCH, reason="kestrel_py not built (cmake -DKESTREL_PYTHON=ON)")


def rollout(env, steps, seed=7):
    """Random actions from a fixed stream; every array the env returns, stacked."""
    actions = np.random.default_rng(0)
    obs, _ = env.reset(seed=seed)
    out = [obs]
    for _ in range(steps):
        obs, reward, terminated, truncated, _ = env.step((actions.uniform(size=env.num_envs) < 0.01).astype(np.int64))
        out += [obs, reward, terminated, truncated]
    return out


@needs_batch
def test_batched_env_is_bit_for_bit_a_sync_vector_env_of_single_envs():
    import gymnasium as gym

    single = gym.vector.SyncVectorEnv([lambda: contingency.ContingencyEnv(randomize=True)] * 4)
    batched = contingency.ContingencyVectorEnv(4, randomize=True)
    a, b = rollout(single, 400), rollout(batched, 400)
    assert any(t.any() for t in b[3::4]), "no episode ended, so autoreset went untested"
    for x, y in zip(a, b):
        assert np.array_equal(x, y)


@needs_batch
def test_seeded_runs_repeat_exactly_at_any_thread_count():
    one = rollout(contingency.ContingencyVectorEnv(6, threads=1), 200, seed=3)
    many = rollout(contingency.ContingencyVectorEnv(6, threads=6), 200, seed=3)
    again = rollout(contingency.ContingencyVectorEnv(6), 200, seed=3)
    for x, y, z in zip(one, many, again):
        assert np.array_equal(x, y) and np.array_equal(y, z)


@needs_batch
def test_episode_returns_add_up_to_the_score_and_infos_carry_results():
    env = contingency.ContingencyVectorEnv(3)
    obs, _ = env.reset(seed=[21, 22, 23])
    assert obs.shape == (3, 6) and env.observation_space.contains(obs)
    totals, done, results = np.zeros(3), np.zeros(3, dtype=bool), {}
    while not done.all():
        obs, reward, terminated, _, info = env.step(np.zeros(3, np.int64))
        totals += np.where(done, 0.0, reward)
        for i in np.flatnonzero(terminated & ~done):
            results[i] = {k: info[k][i] for k in ("outcome", "waypoints_reached", "waypoints_total", "landing_error")}
        done |= terminated
    for i in range(3):
        assert totals[i] == pytest.approx(contingency.score(results[i]), abs=1e-9)


def test_domain_randomization_stays_in_its_stated_ranges_and_leaves_the_rest_alone():
    plain = contingency.scenario(5, "external")
    randomized = contingency.scenario(5, "external", randomize=True)
    assert randomized.startswith(plain.rstrip("\n"))
    values = dict(line.split(" = ") for line in randomized.splitlines() if " = " in line)
    for key, (low, high) in contingency.RANDOMIZATION.items():
        assert low <= float(values[key]) <= high
    assert randomized != contingency.scenario(6, "external", randomize=True)


@needs_batch
def test_bad_actions_and_slots_are_refused():
    batch = contingency.kestrel_py().Batch(2)
    with pytest.raises(Exception):
        batch.step(np.zeros(2, np.int64))  # nothing flying yet
    text = contingency.scenario(1, "external")
    with pytest.raises(ValueError):
        batch.reset([0, 0], [text, text], [1, 2])
    batch.reset([0, 1], [text, text], [1, 2])
    with pytest.raises(ValueError):
        batch.step(np.array([0, 2]))
    with pytest.raises(ValueError):
        batch.step(np.zeros(3, np.int64))
