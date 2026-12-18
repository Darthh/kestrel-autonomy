"""The learned contingency pilot: its Gymnasium environment, and the shield around it."""

import json

import pytest

from kestrel_tools import contingency

try:
    contingency.kestrel_py()
    HAVE_MODULE = True
except ImportError:
    HAVE_MODULE = False

needs_module = pytest.mark.skipif(not HAVE_MODULE, reason="kestrel_py not built (cmake -DKESTREL_PYTHON=ON)")


@needs_module
def test_timeout_has_no_landing_distance_or_off_home_penalty():
    result = contingency.fly("duration=10\n", 1)
    assert result["outcome"] == "timeout" and result["landing_error"] is None
    assert contingency.score(result) == -2.0


@needs_module
def test_environment_passes_gymnasiums_checks():
    from gymnasium.utils.env_checker import check_env

    check_env(contingency.ContingencyEnv(), skip_render_check=True)


@needs_module
def test_rewards_add_up_to_the_episode_score():
    import numpy as np

    env = contingency.ContingencyEnv()
    obs, _ = env.reset(seed=11)
    total, done, info = 0.0, False, {}
    while not done:
        obs, reward, done, _, info = env.step(0)
        total += reward
    assert total == pytest.approx(contingency.score(info), abs=1e-9)
    assert np.all(np.isfinite(obs))


@needs_module
def test_the_shield_keeps_the_learned_policy_from_running_out_of_battery_away_from_home():
    weights = json.loads(contingency.POLICY_FILE.read_text(encoding="utf-8"))["shielded"]["weights"]
    for seed in range(500_000, 500_020):
        result = contingency.fly(contingency.scenario(seed, "shielded", weights), seed + 1)
        assert result["outcome"] not in ("emergency_land", "diverged", "timeout"), result


def test_published_results_match_the_committed_policies():
    results = json.loads(contingency.RESULT_FILE.read_text(encoding="utf-8"))
    policies = json.loads(contingency.POLICY_FILE.read_text(encoding="utf-8"))
    for mode in ("learned", "shielded"):
        assert results["weights"][mode] == pytest.approx(policies[mode]["weights"])
    assert results["shielded"]["came_down_away"] <= results["rules"]["came_down_away"] + 1e-9
