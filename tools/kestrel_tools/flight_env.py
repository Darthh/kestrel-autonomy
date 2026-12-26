"""Continuous multirotor exercises with independent onboard navigation per aircraft."""
from __future__ import annotations

from functools import partial

import gymnasium as gym
import numpy as np

from .contingency import kestrel_py

TASKS = ("hover", "altitude", "waypoint", "landing", "energy", "wind", "survey")
SPEED = np.array([5., 5., 2.])


def survey_route(pad, height=6.):
    """A small two-strip survey, return and land. Positive down."""
    return np.asarray([(*pad, 0.)]) + np.array(
        [[0, 0, -height], [18, 0, -height], [18, 5, -height],
         [0, 5, -height], [0, 0, -height], [0, 0, 0.]])


class FlightEnv(gym.Env):
    """One centralized policy for a team. Each row is one pilot, at 10 Hz.

    Observations: remaining NED position, estimated velocity, body-to-NED quaternion
    (wxyz), measured body rates, charge fraction, ground switch and route progress.
    Actions: normalized NED velocity, or four individual rotor thrust fractions.
    """
    metadata = {"render_modes": []}

    def __init__(self, task="hover", agents=1, controls="velocity", config="", horizon=1200):
        if task not in TASKS or controls not in ("velocity", "motors"):
            raise ValueError("unknown task or control type")
        if not 1 <= agents <= 32 or horizon < 1:
            raise ValueError("invalid team size or horizon")
        self.task, self.agents, self.motors = task, agents, controls == "motors"
        self.config, self.horizon = config, horizon
        self.action_space = gym.spaces.Box(0. if self.motors else -1., 1.,
                                           (agents, 4 if self.motors else 3), np.float32)
        self.observation_space = gym.spaces.Box(-np.inf, np.inf, (agents, 16), np.float32)
        self.done = True

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        pads = [(0., 14. * i) for i in range(self.agents)]
        config = self.config
        if self.task == "wind":
            direction = self.np_random.integers(360)
            config += f"\nwind_changes=5 {direction}@3, 2 {(direction + 150) % 360}@10\n"
        self.world = kestrel_py().World(config, int(self.np_random.integers(2**31)), pads)
        self.state = self.world.sample()
        routes = []
        for pad, sample in zip(pads, self.state):
            route = survey_route(pad)
            if self.task in ("hover", "wind"):
                route = route[:1]
            elif self.task == "altitude":
                route = route[[0, 0, 0]]
                route[:, 2] = [-4, -10, -6]
            elif self.task == "landing":
                route = route[[0, -1]]
            elif self.task in ("waypoint", "energy"):
                route = route[1:4]
            route[:, 2] += sample["p"][2]
            routes.append(route)
        self.routes = np.array(routes)
        self.index = np.zeros(self.agents, dtype=int)
        self.dwell = np.zeros(self.agents, dtype=int)
        self.steps, self.done = 0, False
        return self._observe(), {}

    def _observe(self):
        return np.asarray([
            [*(route[min(i, len(route)-1)] - s["p"]), *s["v"], *s["attitude"], *s["gyro"],
             s["charge"] / 100., s["ground"], i / len(route)]
            for s, route, i in zip(self.state, self.routes, self.index)
        ], np.float32)

    def step(self, action):
        if self.done:
            raise gym.error.ResetNeeded("reset before stepping")
        action = np.asarray(action, dtype=np.float32)
        if not self.action_space.contains(action):
            raise ValueError("action outside action space")
        last = self.state
        self.state = self.world.step(action if self.motors else action * SPEED, ticks=20, motors=self.motors)
        self.steps += 1
        rewards = []
        failed = bool(self.world.collision)
        n = self.routes.shape[1]
        hover = self.task in ("hover", "wind")
        for j, (s, prev, route) in enumerate(zip(self.state, last, self.routes)):
            i = self.index[j]
            goal = route[min(i, n-1)]
            distance = np.linalg.norm(goal - s["truth"])
            velocity = np.linalg.norm(s["velocity"])
            landing = self.task in ("landing", "survey") and i >= n-1
            failed |= (distance > 80 or s["charge"] <= 0 or s["touchdown"] > 2.5 or
                       not np.isfinite(distance + velocity))
            progress = np.linalg.norm(goal - prev["truth"]) - distance
            reward = progress - .002 * distance - .001 * velocity
            if self.task == "energy":
                reward -= 4 * (prev["charge"] - s["charge"])
            if i < n:
                settled = distance < 1.5 and velocity < 1 and (not landing or s["ground"])
                self.dwell[j] = self.dwell[j] + 1 if settled else 0
                if not hover and self.dwell[j] >= 5:
                    self.index[j] += 1
                    self.dwell[j] = 0
                    reward += 5
            rewards.append(reward)
        # All pilots must have held station for the same five seconds.
        if hover and not failed and np.all(self.dwell >= 50):
            self.index[:] = n
            rewards = [r + 5 for r in rewards]
        success = bool(np.all(self.index == n) and not failed)
        terminated = bool(success or failed)
        truncated = self.steps >= self.horizon and not terminated
        self.done = terminated or truncated
        agent_rewards = np.full(self.agents, -20.) if failed else np.asarray(rewards) + (10. if success else 0.)
        info = {"success": success, "collision": self.world.collision, "time_s": self.world.time,
                "agent_rewards": agent_rewards,
                "saturated": np.array([s["saturated"] for s in self.state]),
                "completion": float(self.index.mean()/n)}
        return self._observe(), float(agent_rewards.mean()), terminated, truncated, info


def vector_env(count, parallel=True, **kwargs):
    """Vectorize independent worlds. Use a __main__ guard for multiprocessing."""
    cls = gym.vector.AsyncVectorEnv if parallel else gym.vector.SyncVectorEnv
    return cls([partial(FlightEnv, **kwargs) for _ in range(count)])
