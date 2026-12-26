"""PettingZoo policies sharing one FlightEnv. Only the evaluator uses other pilots' positions."""
from __future__ import annotations

import gymnasium as gym
import numpy as np
from pettingzoo import ParallelEnv

from .flight_env import FlightEnv


class ParallelFlightEnv(ParallelEnv):
    """Each pilot receives its own 16-element onboard observation and submits one action.

    Episodes end for the whole team. The separate evaluation() method reports signed
    margins and sampled exposure times. These are diagnostics and do not alter flight.
    """
    metadata = {"name": "kestrel_flight_v0", "render_modes": []}
    render_mode = None

    def __init__(self, task="hover", agents=2, controls="velocity", config="", horizon=1200, *,
                 separation_m=12., reserve_pct=12., energy_budget_pct=None):
        if not np.isfinite(separation_m) or separation_m < 0:
            raise ValueError("separation_m must be a finite nonnegative distance")
        if not 0 <= reserve_pct <= 100 or (energy_budget_pct is not None and not 0 <= energy_budget_pct <= 100):
            raise ValueError("reserve_pct and energy_budget_pct must be in [0, 100]")
        self._flight = FlightEnv(task, agents, controls, config, horizon)
        self.separation_m, self.reserve_pct, self.energy_budget_pct = separation_m, reserve_pct, energy_budget_pct
        self.possible_agents = [f"drone_{i}" for i in range(agents)]
        self.agents = []
        self.max_cycles = horizon

        def spaces(box):
            return {a: gym.spaces.Box(box.low[i].copy(), box.high[i].copy(), dtype=box.dtype)
                    for i, a in enumerate(self.possible_agents)}

        self.observation_spaces = spaces(self._flight.observation_space)
        self.action_spaces = spaces(self._flight.action_space)

    def observation_space(self, agent):
        return self.observation_spaces[agent]

    def action_space(self, agent):
        return self.action_spaces[agent]

    def _local(self, rows):
        # A NumPy view would expose the full team's rows through its .base attribute.
        obs = {a: rows[i].copy() for i, a in enumerate(self.agents)}
        info = {a: {"time_s": self._time, "saturated": bool(s["saturated"])}
                for a, s in zip(self.agents, self._flight.state)}
        return obs, info

    def reset(self, seed=None, options=None):
        self._flight.horizon = self.max_cycles
        rows, _ = self._flight.reset(seed=seed, options=options)
        self.agents = self.possible_agents.copy()
        self._initial = np.array([s["charge"] for s in self._flight.state])
        self._time = 0.
        self._violations = np.zeros((len(self.agents), 4))
        self._measure()
        return self._local(rows)

    def step(self, actions):
        if not self.agents:
            if not actions:
                return {}, {}, {}, {}, {}
            raise gym.error.ResetNeeded("reset before stepping")
        if set(actions) != set(self.agents):
            raise ValueError("supply exactly one action per active pilot")
        rows, _, end, limit, team = self._flight.step([actions[a] for a in self.agents])
        self._measure()
        obs, infos = self._local(rows)
        rewards = {a: float(r) for a, r in zip(self.agents, team["agent_rewards"])}
        terminated, truncated = dict.fromkeys(self.agents, end), dict.fromkeys(self.agents, limit)
        if end or limit:
            self.agents = []
        return obs, rewards, terminated, truncated, infos

    def _measure(self):
        # Count each elapsed control interval at its endpoint, including partial steps on contact.
        now = self._flight.world.time
        elapsed, self._time = now - self._time, now
        xyz = np.asarray([s["truth"] for s in self._flight.state])
        distances = np.linalg.norm(xyz[:, None] - xyz[None, :], axis=2)
        np.fill_diagonal(distances, np.inf)
        nearest = distances.min(axis=1)
        charge = np.array([s["charge"] for s in self._flight.state])
        used = self._initial - charge
        budget = self._initial if self.energy_budget_pct is None else self.energy_budget_pct
        margins = np.column_stack((nearest - self.separation_m, charge - self.reserve_pct, budget - used))
        violated = margins < 0.
        self._violations[:, :3] += elapsed * violated
        self._violations[:, 3] += elapsed * violated.any(axis=1)
        self._metrics = {
            a: dict(time_s=now, separation_m=float(nearest[i]) if len(xyz) > 1 else None,
                    separation_margin_m=float(m[0]) if len(xyz) > 1 else None,
                    reserve_margin_pct=float(m[1]), energy_used_pct=float(used[i]), energy_margin_pct=float(m[2]),
                    separation_violation_s=float(v[0]), reserve_violation_s=float(v[1]),
                    energy_violation_s=float(v[2]), violation_s=float(v[3]))
            for i, (a, m, v) in enumerate(zip(self.possible_agents, margins, self._violations))
        }

    def evaluation(self):
        """Snapshot for the evaluator only. Charge and energy use percentage points of a full pack."""
        if not hasattr(self, "_metrics"):
            raise gym.error.ResetNeeded("reset before evaluation")
        return {a: row.copy() for a, row in self._metrics.items()}

    def close(self):
        self.agents = []
        self._flight.close()


def parallel_env(**kwargs):
    """Create a parallel PettingZoo environment with one agent per aircraft."""
    return ParallelFlightEnv(**kwargs)
