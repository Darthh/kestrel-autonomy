"""A learned contingency pilot against the behavior tree's hand-written rules.

The decision: keep surveying, or give up and fly home, given battery, navigation uncertainty
and how much survey is left. The behavior tree decides with two hand-tuned rules (battery
below reserve plus the cost of getting home; horizontal sigma above nav_sigma_max). Here a
linear policy over six features (Mission::contingencyFeatures) learns the same decision with
the cross-entropy method, on a Gymnasium environment wrapping the C++ simulation (kestrel_py).
The hard safety rules (geofence, lost link, safety monitor, critical battery) stay hand-written.

    python -m kestrel_tools.contingency train      # writes models/contingency_policy.json
    python -m kestrel_tools.contingency evaluate   # writes docs/results/contingency.json
    python -m kestrel_tools.contingency bench      # single vs batched env, docs/results/batched_env.json

Every flight is scored the same way: share of the survey flown, minus 2 if the drone came down
away from home (emergency landing, divergence or timeout), minus 1 if it landed more than
15 m from home (it no longer knew where home was).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from .runner import INSTALLED, PACKAGE, ROOT

BASE = """name = contingency
duration = 900
survey = 100 -250 600 250
survey_spacing = 50
fence_radius = 1200
spoof_monitor = 0
"""
POLICY_FILE = (PACKAGE if INSTALLED else ROOT) / "models" / "contingency_policy.json"
RESULT_FILE = ROOT / "docs" / "results" / "contingency.json"
BENCH_FILE = ROOT / "docs" / "results" / "batched_env.json"
OBS_LIMIT = 50.0
# Domain randomization: with randomize, each episode also draws these scenario keys uniformly
# from [low, high] (on top of the battery_start and wind_speed every scenario draws).
RANDOMIZATION = {
    "wind_gust": (0.0, 3.0),          # m/s, 1-sigma gusts
    "accel_noise": (0.025, 0.1),      # m/s^2 per sample, 0.5x to 2x the default
    "gyro_noise": (0.001, 0.004),     # rad/s per sample, 0.5x to 2x the default
    "gps_sigma_h": (0.8, 3.0),        # m
    "baro_sigma": (0.2, 0.8),         # m
    "ambient_temp": (-10.0, 40.0),    # deg C: cold packs sag and lock charge away
    "thrust_to_weight": (1.6, 2.6),
    "motor_tau": (0.02, 0.06),        # s
}
FEATURES = ["bias", "battery margin over return", "sigma / limit", "sigma growth over 10 s", "survey left",
            "battery margin to finish and return"]


def kestrel_py():
    """The compiled module: the wheel's own when installed, else next to KESTREL_SIM or in build/."""
    chosen = [Path(os.environ["KESTREL_SIM"]).parent] if os.environ.get("KESTREL_SIM") else []
    for folder in chosen + ([] if INSTALLED else [ROOT / "build"]):
        if any(folder.glob("kestrel_py*")):
            if str(folder) not in sys.path:  # called once per flight while training
                sys.path.insert(0, str(folder))
            break
    import kestrel_py as module  # noqa: PLC0415
    return module


def scenario(seed: int, contingency: str, weights=None, randomize: bool = False) -> str:
    """A random survey: always battery-limited, often with GPS and visual-odometry outages.
    randomize adds RANDOMIZATION's keys, from their own stream so the rest is unchanged."""
    rng = np.random.default_rng(seed)
    lines = [BASE, f"battery_start = {rng.uniform(50, 100):.1f}", f"wind_speed = {rng.uniform(0, 9):.1f}",
             f"contingency = {contingency}"]
    if rng.uniform() < 0.6:
        start = rng.uniform(30, 250)
        lines.append(f"gps_outages = {start:.0f}-{start + rng.uniform(30, 500):.0f}")
    if rng.uniform() < 0.45:
        start = rng.uniform(40, 300)
        lines.append(f"vo_outages = {start:.0f}-{start + rng.uniform(20, 400):.0f}")
    if randomize:
        dr = np.random.default_rng([seed, 1])
        lines += [f"{key} = {dr.uniform(low, high):.4f}" for key, (low, high) in RANDOMIZATION.items()]
    if weights is not None:
        lines.append("contingency_weights = " + " ".join(f"{w:.6f}" for w in weights))
    return "\n".join(lines) + "\n"


def score(result: dict) -> float:
    s = result["waypoints_reached"] / max(1, result["waypoints_total"])
    if result["outcome"] in ("emergency_land", "diverged", "timeout"):
        s -= 2.0
    if result["landing_error"] is not None and result["landing_error"] > 15.0:
        s -= 1.0
    return s


try:
    import gymnasium as gym

    class ContingencyEnv(gym.Env):
        """One flight; each step is one second. Action 0 keeps going, 1 turns home (once).
        The observation is the mission's six contingency features; rewards add up to score()."""

        metadata = {"render_modes": []}

        def __init__(self, randomize: bool = False):
            self.module = kestrel_py()
            self.randomize = randomize
            self.action_space = gym.spaces.Discrete(2)
            self.observation_space = gym.spaces.Box(-OBS_LIMIT, OBS_LIMIT, shape=(6,), dtype=np.float64)
            self.flight = None
            self.progress = 0.0

        def reset(self, *, seed=None, options=None):
            super().reset(seed=seed)
            episode = int(self.np_random.integers(1 << 30)) if seed is None else int(seed)
            self.flight = self.module.Flight(scenario(episode, "external", randomize=self.randomize), episode + 1)
            self.flight.advance(1.0)
            self.progress = self.flight.progress()
            return self._observe(), {}

        def _observe(self):
            return np.clip(np.array(self.flight.features()), -OBS_LIMIT, OBS_LIMIT)

        def step(self, action):
            if int(action) == 1:
                self.flight.request_return("environment")
            running = self.flight.advance(1.0)
            progress = self.flight.progress()
            reward, self.progress = progress - self.progress, progress
            if running:
                return self._observe(), reward, False, False, {}
            result = self.flight.result()
            # The steps already paid out the survey flown; the end adds score()'s penalties.
            reward += score(result) - result["waypoints_reached"] / max(1, result["waypoints_total"])
            return np.zeros(6), reward, True, False, result

    class ContingencyVectorEnv(gym.vector.VectorEnv):
        """num_envs ContingencyEnvs stepped in one call: kestrel_py.Batch flies them on native
        threads with the GIL released. Autoreset is next-step, Gymnasium's default: the step
        after an episode ends starts the next one, ignores that slot's action and pays 0.
        Seeding follows SyncVectorEnv, so this env is bit for bit SyncVectorEnv over
        ContingencyEnv(randomize), only faster. reset(seed=[...]) picks each slot's episode."""

        metadata = {"autoreset_mode": gym.vector.AutoresetMode.NEXT_STEP, "render_modes": []}

        def __init__(self, num_envs: int, randomize: bool = True, threads: int = 0):
            self.num_envs = num_envs
            self.randomize = randomize
            self.batch = kestrel_py().Batch(num_envs, threads)
            self.single_action_space = gym.spaces.Discrete(2)
            self.single_observation_space = gym.spaces.Box(-OBS_LIMIT, OBS_LIMIT, shape=(6,), dtype=np.float64)
            self.action_space = gym.vector.utils.batch_space(self.single_action_space, num_envs)
            self.observation_space = gym.vector.utils.batch_space(self.single_observation_space, num_envs)
            self.rngs = [None] * num_envs
            self.progress = np.zeros(num_envs)
            self.autoreset = np.zeros(num_envs, dtype=bool)

        def _start(self, slots, episodes):
            self.batch.reset(slots, [scenario(e, "external", randomize=self.randomize) for e in episodes],
                             [e + 1 for e in episodes])

        def reset(self, *, seed=None, options=None):
            seeds = [seed + i for i in range(self.num_envs)] if isinstance(seed, (int, np.integer)) else seed or [None] * self.num_envs
            if len(seeds) != self.num_envs:
                raise ValueError("seed needs one entry per env")
            episodes = []
            for i, s in enumerate(seeds):
                if s is not None or self.rngs[i] is None:
                    self.rngs[i] = gym.utils.seeding.np_random(s)[0]
                episodes.append(int(s) if s is not None else int(self.rngs[i].integers(1 << 30)))
            self._start(list(range(self.num_envs)), episodes)
            features, self.progress, _ = self.batch.step(np.zeros(self.num_envs, np.int64), 1.0)
            self.autoreset[:] = False
            return np.clip(features, -OBS_LIMIT, OBS_LIMIT), {}

        def step(self, actions):
            actions = np.asarray(actions, dtype=np.int64)
            starting = self.autoreset.copy()
            if starting.any():
                slots = [int(i) for i in np.flatnonzero(starting)]
                self._start(slots, [int(self.rngs[i].integers(1 << 30)) for i in slots])
                actions = np.where(starting, 0, actions)
            features, progress, running = self.batch.step(actions, 1.0)
            rewards = np.where(starting, 0.0, progress - self.progress)
            self.progress = progress
            terminated = ~running & ~starting
            obs, infos = np.clip(features, -OBS_LIMIT, OBS_LIMIT), {}
            for i in np.flatnonzero(terminated):
                result = self.batch.result(int(i))
                rewards[i] += score(result) - result["waypoints_reached"] / max(1, result["waypoints_total"])
                obs[i] = 0.0
                infos = self._add_info(infos, result, int(i))
            self.autoreset = terminated
            return obs, rewards, terminated, np.zeros(self.num_envs, dtype=bool), infos
except ImportError:  # gymnasium is optional outside training
    ContingencyEnv = ContingencyVectorEnv = None


def train(mode: str, iterations: int = 15, population: int = 24, episodes: int = 16, seed: int = 1) -> dict:
    """Cross-entropy method: sample weights, keep the best quarter, refit, repeat. Each candidate
    flies whole C++ flights with the policy inside the mission (contingency = mode)."""
    rng = np.random.default_rng(seed)
    mean, std = np.zeros(6), np.full(6, 1.0)
    history = []
    with ThreadPoolExecutor(max_workers=os.cpu_count()) as pool:
        for it in range(iterations):
            seeds = [int(s) for s in rng.integers(1, 1 << 30, episodes)]
            candidates = mean + std * rng.standard_normal((population, 6))
            jobs = [(c, s) for c in candidates for s in seeds]
            returns = np.array(list(pool.map(lambda job: score(fly(scenario(job[1], mode, job[0]), job[1] + 1)), jobs)))
            returns = returns.reshape(population, episodes).mean(axis=1)
            elite = candidates[np.argsort(returns)[-max(2, population // 4):]]
            mean, std = elite.mean(axis=0), elite.std(axis=0) + 0.05
            history.append({"iteration": it + 1, "best": float(returns.max()), "mean": float(returns.mean())})
            print(f"{mode} iteration {it + 1}: best {returns.max():.3f}, mean {returns.mean():.3f}", flush=True)
    policies = json.loads(POLICY_FILE.read_text(encoding="utf-8")) if POLICY_FILE.exists() else {}
    policies[mode] = {"weights": [float(w) for w in mean], "features": FEATURES,
                      "training": {"method": "cross-entropy", "iterations": iterations, "population": population,
                                   "episodes_per_candidate": episodes, "history": history}}
    POLICY_FILE.parent.mkdir(exist_ok=True)
    POLICY_FILE.write_text(json.dumps(policies, indent=2) + "\n", encoding="utf-8")
    return policies[mode]


def train_vector(env, iterations: int = 2, episodes: int = 4, seed: int = 1) -> tuple[np.ndarray, list, int]:
    """train()'s cross-entropy method through a vector env with one slot per candidate (a
    population of env.num_envs), the linear policy deciding once a second in Python. Every
    candidate flies the same scenarios. Returns the final mean weights, the history and the
    number of env steps taken."""
    population, rng = env.num_envs, np.random.default_rng(seed)
    mean, std = np.zeros(6), np.full(6, 1.0)
    history, steps = [], 0
    for it in range(iterations):
        candidates = mean + std * rng.standard_normal((population, 6))
        returns = np.zeros(population)
        for episode in rng.integers(1, 1 << 30, episodes):
            obs, _ = env.reset(seed=[int(episode)] * population)
            live = np.ones(population, dtype=bool)
            while live.any():
                obs, reward, terminated, truncated, _ = env.step((np.einsum("ij,ij->i", obs, candidates) > 0).astype(np.int64))
                returns += np.where(live, reward, 0.0) / episodes
                live &= ~(terminated | truncated)
                steps += population
        elite = candidates[np.argsort(returns)[-max(2, population // 4):]]
        mean, std = elite.mean(axis=0), elite.std(axis=0) + 0.05
        history.append({"iteration": it + 1, "best": float(returns.max()), "mean": float(returns.mean())})
    return mean, history, steps


def bench(population: int = 24, iterations: int = 1, episodes: int = 2) -> dict:
    """The same vector-env CEM run twice: Gymnasium's SyncVectorEnv over ContingencyEnv (one
    flight at a time, in Python) and ContingencyVectorEnv (kestrel_py.Batch). Both must end
    on bit-for-bit the same weights."""
    out = {"population": population, "iterations": iterations, "episodes": episodes, "threads": os.cpu_count(),
           "randomization": {k: list(v) for k, v in RANDOMIZATION.items()}}
    weights = {}
    for name, make in (("single", lambda: gym.vector.SyncVectorEnv([lambda: ContingencyEnv(randomize=True)] * population)),
                       ("batched", lambda: ContingencyVectorEnv(population, randomize=True))):
        env = make()
        start = time.perf_counter()
        weights[name], history, steps = train_vector(env, iterations, episodes)
        seconds = time.perf_counter() - start
        out[name] = {"seconds": round(seconds, 2), "steps": steps, "steps_per_second": round(steps / seconds), "history": history}
        print(f"{name:8s} {steps} steps in {seconds:.1f} s: {steps / seconds:,.0f} steps/s", flush=True)
    out["speedup"] = round(out["single"]["seconds"] / out["batched"]["seconds"], 1)
    out["identical_weights"] = bool(np.array_equal(weights["single"], weights["batched"]))
    BENCH_FILE.parent.mkdir(parents=True, exist_ok=True)
    BENCH_FILE.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    return out


def fly(text: str, seed: int) -> dict:
    flight = kestrel_py().Flight(text, seed)
    while flight.advance(60.0):
        pass
    return flight.result()


def evaluate(episodes: int = 200, first_seed: int = 100_000) -> dict:
    """Rules and the learned policy on the same held-out flights, the policy running inside the
    C++ mission (contingency = learned), exactly as it would fly."""
    policies = json.loads(POLICY_FILE.read_text(encoding="utf-8"))
    seeds = range(first_seed, first_seed + episodes)
    out = {}
    with ThreadPoolExecutor(max_workers=os.cpu_count()) as pool:
        for name, mode, w in (("rules", "rules", None), ("learned", "learned", policies["learned"]["weights"]),
                              ("shielded", "shielded", policies["shielded"]["weights"])):
            results = list(pool.map(lambda s: fly(scenario(s, mode, w), s + 1), seeds))
            scores = np.array([score(r) for r in results])
            out[name] = {
                "score": float(scores.mean()),
                "survey_flown": float(np.mean([r["waypoints_reached"] / max(1, r["waypoints_total"]) for r in results])),
                "came_down_away": float(np.mean([r["outcome"] in ("emergency_land", "diverged", "timeout") for r in results])),
                "landed_off_home": float(np.mean([r["landing_error"] is not None and r["landing_error"] > 15.0 for r in results])),
                "completed": float(np.mean([r["outcome"] == "completed" for r in results])),
            }
    out["episodes"] = episodes
    out["weights"] = {k: policies[k]["weights"] for k in ("learned", "shielded")}
    RESULT_FILE.parent.mkdir(parents=True, exist_ok=True)
    RESULT_FILE.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("command", choices=["train", "evaluate", "bench"])
    parser.add_argument("--mode", choices=["learned", "shielded"], default="shielded", help="what to train")
    parser.add_argument("--episodes", type=int, default=200)
    args = parser.parse_args(argv)
    if args.command == "train":
        train(args.mode)
    elif args.command == "bench":
        result = bench()
        print(f"batched {result['speedup']}x faster, identical weights: {result['identical_weights']}")
    else:
        result = evaluate(args.episodes)
        for name in ("rules", "learned", "shielded"):
            r = result[name]
            print(f"{name:8s} score {r['score']:.3f}  survey {r['survey_flown']:.1%}  came down away {r['came_down_away']:.1%}  "
                  f"landed off home {r['landed_off_home']:.1%}  completed {r['completed']:.1%}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
