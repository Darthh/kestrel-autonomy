"""Team station keeping needs one continuous hold shared by all pilots."""
from types import SimpleNamespace

import numpy as np
import pytest

from kestrel_tools import flight_env


@pytest.mark.parametrize("task", ["hover", "wind"])
def test_separate_holds_do_not_complete_a_team_hover(task, monkeypatch):
    class World:
        collision, time = "", 0.

        def __init__(self, config, seed, pads):
            self.pads = pads

        def sample(self):
            samples = []
            for j, pad in enumerate(self.pads):
                # Pilot 0 holds alone, then pilot 1, and finally both together.
                holding = 0 < self.time <= 5 if j == 0 else self.time > 5
                ground = not (holding or self.time > 10)
                p = (*pad, 0. if ground else -6.)
                samples.append(dict(p=p, truth=p, v=(0.,)*3, velocity=(0.,)*3, gyro=(0.,)*3,
                                    attitude=(1., 0., 0., 0.), charge=90., touchdown=0.,
                                    ground=ground, saturated=False))
            return samples

        def step(self, action, ticks, motors):
            self.time = round(self.time + ticks / 200, 1)
            return self.sample()

    monkeypatch.setattr(flight_env, "kestrel_py", lambda: SimpleNamespace(World=World))
    env = flight_env.FlightEnv(task, agents=2)
    env.reset(seed=2)
    for tick in range(1, 151):
        obs, _, terminated, truncated, info = env.step(np.zeros((2, 3)))
        assert not truncated
        assert info["success"] == terminated == (tick == 150)
        assert info["completion"] == float(terminated)
        assert np.all(obs[:, -1] == info["completion"])
