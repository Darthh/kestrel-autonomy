"""External navigation on shared sensor batches, then at the controls of a simulated flight."""

from __future__ import annotations

import time

import numpy as np

from . import runner
from .geometry import rotation


class VisualInertial:
    """Small comparison estimator. Integrate the gyro and rotate measured body velocities into NED."""

    def __init__(self, home):
        self.p = np.array(home, dtype=float)
        self.v = np.zeros(3)
        self.q = np.array([1., 0., 0., 0.])
        self.last = self.seen = 0.

    def __call__(self, t, imu, vo):
        dt = t - self.last
        self.last = t
        if imu:
            x, y, z = np.mean(imu, axis=0)[4:7] * (dt / 2)
            w, a, b, c = self.q
            self.q += [-a*x-b*y-c*z, w*x+b*z-c*y, w*y+c*x-a*z, w*z+a*y-b*x]
            self.q /= np.linalg.norm(self.q)
        if vo:
            self.seen = t
            self.v = rotation(self.q) @ vo[-1][1:]
        self.p += self.v * dt
        return t, tuple(self.p), tuple(self.v), tuple(self.q), 0.25 + 0.05*t, t - self.seen <= 2.


def start(config, seed):
    import kestrel_py
    flight = kestrel_py.Flight("\n".join(f"{k} = {v}" for k, v in config.items()), seed)
    flight.record_sensors()
    return flight


def batch(flight):
    imu, vo = flight.measurements()
    return flight.time(), tuple(map(tuple, imu)), tuple(map(tuple, vo))


def record(config, seed):
    flight = start(config, seed)
    packets = []
    while flight.advance(.05):
        packets.append((batch(flight), flight.truth()[0]))
    return packets


def evaluate(name, config, seed, factory, packets, tol, dwell):
    from .benchmark import score_run
    home = (*map(float, config.get("home", "0 0").split()), 0.)
    replay = factory(home)
    replay(0., (), ())
    errors = []
    for inputs, truth in packets:
        pose = replay(*inputs)
        if pose is not None and pose[5]:
            error = np.asarray(pose[1]) - truth
            if error.shape != (3,) or not np.isfinite(error).all():
                raise ValueError("invalid replay position")
            errors.append(float(error @ error))

    flight = start(config, seed)
    controller = factory(home)
    rows = []
    misses = 0
    sigma = None
    started = time.perf_counter()
    while True:
        pose = controller(*batch(flight))
        if pose is not None:
            flight.estimate(*pose)
        if pose is not None and pose[5]:
            sigma = float(pose[4])
        else:
            misses += 1
        if sigma is None:
            raise ValueError("controller must initialize at launch")
        rows.append((flight.time(), *flight.truth()[0], *flight.estimated_pose()[0], sigma**2, sigma**2))
        if not flight.advance(.05):
            break
    wall = time.perf_counter() - started
    summary = flight.result()
    tel = dict(zip(("t", "px", "py", "pz", "ex", "ey", "ez", "pxx", "pyy"), np.array(rows).T))
    run = runner.Run(name, seed, summary, tel, [], config)
    result = score_run(run, recovery_tol_m=tol, recovery_dwell_s=dwell, wall_s=wall)
    result.update(replay_rmse_m=float(np.sqrt(np.mean(errors))) if errors else None,
                  replay_coverage=len(errors)/len(packets) if packets else 0.,
                  missed_updates=misses, tracking_timeout=summary["outcome"] == "external_timeout")
    return result
