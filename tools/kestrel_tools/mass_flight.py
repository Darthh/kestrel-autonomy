"""Hundreds of thousands of drones at once, on the graphics card: train a policy there, then check it in the full simulator.

    pip install warp-lang torch
    python -m kestrel_tools.mass_flight bench                       steps a second on this machine
    python -m kestrel_tools.mass_flight train --out pilot.pt        learn to fly to places by the motors alone
    python -m kestrel_tools.mass_flight check pilot.pt              fly it in Kestrel's own simulator

The physics is Kestrel's rotor model (src/rotor.cpp): motor lag, torques, gyroscopic coupling, rotor drag, wind and
the ground, in single precision. Sensors, navigation, batteries and gusts are left to the full simulator.
Without a graphics card it runs on the processor (device="cpu").
"""
from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

import numpy as np
import warp as wp

HZ = 200
SUBSTEPS = 4  # of the motors and the rotation, each tick, as in the full simulator
G = 9.80665
MODELS = [Path(__file__).resolve().parents[2] / "models", Path(__file__).resolve().parent / "models"]
Rotors = wp.types.vector(length=6, dtype=wp.float32)


@wp.struct
class Craft:
    """One drone's numbers. Each may have its own."""
    mass: wp.float32
    inertia: wp.vec3
    arm: wp.float32
    cg: wp.vec2
    yaw_moment: wp.float32
    full: wp.float32  # N, one rotor at full thrust
    lag: wp.float32   # s
    drag: wp.float32  # 1/s
    wind: wp.vec3


def profile(name=None):
    """An aircraft's numbers: a name from models/, a profile file, the simulator's default quad, or such numbers, checked."""
    found = {"rotors": 4, "mass_kg": 1.5, "arm_m": 0.25, "inertia": [0.015, 0.015, 0.025], "yaw_moment": 0.016, "cg_m": [0.0, 0.0],
             "thrust_to_weight": 2.0, "motor_tau": 0.04, "drag_k": 0.35}
    rpm = {"motor_rpm_max", "motor_tau_up", "motor_tau_down", "thrust_per_rpm2", "torque_per_rpm2",
           "motor_voltage_v", "motor_rpm_limits"}
    if isinstance(name, dict):  # perhaps from someone else's file: only numbers get through
        if rpm.intersection(name):
            raise ValueError("Warp does not model RPM profiles")
        for key, usual in found.items():
            numbers = [float(v) for v in (name[key] if isinstance(usual, list) else [name[key]])]
            if len(numbers) != np.size(usual) or not np.isfinite(numbers).all():
                raise ValueError(f"{key} must be {np.size(usual)} finite numbers")
            found[key] = numbers if isinstance(usual, list) else type(usual)(numbers[0])
    elif name:
        path = next((p for p in [Path(name)] + [folder / f"{name}.cfg" for folder in MODELS] if p.is_file()), None)
        if path is None:
            raise FileNotFoundError(f"no aircraft profile {name}")
        for line in path.read_text(encoding="utf-8").splitlines():
            key, _, value = (part.strip() for part in line.split("#")[0].partition("="))
            if key in rpm:
                raise ValueError("Warp does not model RPM profiles")
            if key in found:
                numbers = [float(v) for v in value.split()]
                found[key] = numbers if isinstance(found[key], list) else type(found[key])(numbers[0])
    if found["rotors"] not in (4, 6):
        raise ValueError("4 or 6 rotors")
    return found


@wp.func
def level(q: wp.quat):
    """The same heading, upright."""
    yaw = wp.atan2(2.0 * (q[3] * q[2] + q[0] * q[1]), 1.0 - 2.0 * (q[1] * q[1] + q[2] * q[2]))
    return wp.quat(0.0, 0.0, wp.sin(0.5 * yaw), wp.cos(0.5 * yaw))


@wp.kernel(enable_backward=False)
def fly(throttle: wp.array2d(dtype=wp.float32), craft: wp.array(dtype=Craft), rotors: int, ticks: int, dt: float,
        place: wp.array(dtype=wp.vec3), velocity: wp.array(dtype=wp.vec3), attitude: wp.array(dtype=wp.quat),
        rates: wp.array(dtype=wp.vec3), thrust: wp.array(dtype=Rotors)):
    k = wp.tid()
    c = craft[k]
    # Copies: Warp's own names for array elements cannot change inside a loop.
    p, v, w = wp.vec3(place[k]), wp.vec3(velocity[k]), wp.vec3(rates[k])
    q = wp.quat(attitude[k][0], attitude[k][1], attitude[k][2], attitude[k][3])
    u = Rotors(thrust[k])
    h = dt / float(SUBSTEPS)
    follow = wp.min(1.0, h / wp.max(c.lag, 1e-6))
    for _ in range(ticks):
        grounded = p[2] >= 0.0
        drag = wp.vec3(0.0, 0.0, 0.0)
        if not grounded:
            air = wp.quat_rotate_inv(q, v - c.wind)
            drag = wp.quat_rotate(q, wp.vec3(-c.drag * air[0], -c.drag * air[1], 0.0))
        lift = wp.vec3(0.0, 0.0, 0.0)
        for _ in range(SUBSTEPS):
            total = float(0.0)
            torque = wp.vec3(0.0, 0.0, 0.0)
            for i in range(rotors):
                u[i] += (c.full * wp.clamp(throttle[k, i], 0.0, 1.0) - u[i]) * follow
                angle = (wp.PI + 2.0 * wp.PI * float(i)) / float(rotors)
                spin = 1.0 - 2.0 * float(i % 2)
                total += u[i]
                torque += u[i] * wp.vec3(c.cg[1] - c.arm * wp.sin(angle), c.arm * wp.cos(angle) - c.cg[0], c.yaw_moment * spin)
            torque -= wp.vec3(0.0, 0.0, 6e-4 * w[2] * wp.abs(w[2]))
            w += wp.cw_div(torque - wp.cross(w, wp.cw_mul(c.inertia, w)), c.inertia) * h
            half = 0.5 * h * wp.length(w)
            turn = w * (0.5 * h * wp.where(half > 1e-6, wp.sin(half) / wp.max(half, 1e-6), 1.0))
            q = wp.normalize(q * wp.quat(turn[0], turn[1], turn[2], wp.cos(half)))
            lift -= wp.quat_rotate(q, wp.vec3(0.0, 0.0, total / (c.mass * float(SUBSTEPS))))
        a = lift + drag + wp.vec3(0.0, 0.0, G)
        if grounded and a[2] >= 0.0:  # not enough thrust yet to lift off
            a = wp.vec3(0.0, 0.0, 0.0)
            w = wp.vec3(0.0, 0.0, 0.0)
            q = level(q)
        p += v * dt + 0.5 * dt * dt * a
        v += a * dt
        speed = wp.length(wp.vec2(v[0], v[1]))
        if speed > 25.0:
            v = wp.vec3(v[0] * 25.0 / speed, v[1] * 25.0 / speed, v[2])
        if p[2] >= 0.0:
            p = wp.vec3(p[0], p[1], 0.0)
            v = wp.vec3(0.0, 0.0, 0.0)
    place[k] = p
    velocity[k] = v
    attitude[k] = q
    rates[k] = w
    thrust[k] = u


class MassFlight:
    """`count` drones, each in a world of its own. North, east, down in metres; the ground is at 0.

    `spread` varies every drone's mass, inertia, thrust, motor lag and drag by up to that share, and `wind` gives each a
    steady wind of up to that speed (m/s), so that what is learned holds for the real aircraft too."""
    def __init__(self, count, aircraft=None, device=None, seed=0, spread=0.0, wind=0.0):
        self.count, self.device, self.aircraft = count, wp.get_device(device), profile(aircraft)
        if not 1 <= count <= 1 << 24 or not 0 <= spread < 0.9 or not 0 <= wind <= 20:
            raise ValueError("count 1 to 16 million, spread 0 to 0.9 and wind 0 to 20 m/s")
        spec, rng = self.aircraft, np.random.default_rng(seed)
        self.rotors = spec["rotors"]
        vary = lambda: rng.uniform(1 - spread, 1 + spread, count).astype(np.float32)
        rows = np.zeros(count, dtype=Craft.numpy_dtype())
        rows["mass"] = heavier = spec["mass_kg"] * vary()
        rows["inertia"] = np.outer(heavier / spec["mass_kg"] * vary(), spec["inertia"])
        rows["arm"], rows["cg"], rows["yaw_moment"] = spec["arm_m"], spec["cg_m"], spec["yaw_moment"]
        rows["full"] = spec["thrust_to_weight"] * spec["mass_kg"] * G / self.rotors * vary()
        rows["lag"], rows["drag"] = spec["motor_tau"] * vary(), spec["drag_k"] * vary()
        blow, way = wind * rng.random(count), rng.uniform(0, 2 * math.pi, count)
        rows["wind"] = np.column_stack([blow * np.cos(way), blow * np.sin(way), np.zeros(count)])
        self.craft = wp.array(rows, dtype=Craft, device=self.device)
        self.place, self.velocity, self.rates = (wp.zeros(count, dtype=wp.vec3, device=self.device) for _ in range(3))
        self.attitude = wp.full(count, wp.quat(0.0, 0.0, 0.0, 1.0), dtype=wp.quat, device=self.device)  # x, y, z, w
        self.thrust = wp.zeros(count, dtype=Rotors, device=self.device)

    def step(self, throttle, ticks=1):
        """`ticks` of 1/200 s with each rotor held at a share (0 to 1) of its full thrust: (count, rotors), a Warp array,
        a PyTorch tensor on the same device, or NumPy."""
        if not isinstance(throttle, wp.array):
            throttle = wp.from_torch(throttle) if hasattr(throttle, "detach") else wp.array(throttle, dtype=wp.float32, device=self.device)
        if throttle.shape != (self.count, self.rotors):
            raise ValueError(f"throttle must be {self.count} x {self.rotors}")
        wp.launch(fly, self.count, inputs=[throttle, self.craft, self.rotors, ticks, 1.0 / HZ], device=self.device,
                  outputs=[self.place, self.velocity, self.attitude, self.rates, self.thrust])


# --- learning to fly to a place by the motors alone
LOOKS = 22        # numbers a policy sees: way to go 3, velocity 3, body axes 9, turn rates 3, thrusts 4
CONTROL_TICKS = 4  # 50 decisions a second
EPISODE = 400      # decisions, 8 s


@wp.func
def look(goal: wp.vec3, p: wp.vec3, v: wp.vec3, q: wp.quat, w: wp.vec3, u: Rotors, full: float, k: int, seen: wp.array2d(dtype=wp.float32)):
    way = goal - p
    far = wp.length(way)
    way = way * wp.min(1.0, 2.0 / wp.max(far, 1e-6))  # beyond 2 m only the direction counts
    axes = wp.quat_to_matrix(q)
    for i in range(3):
        seen[k, i] = way[i]
        seen[k, 3 + i] = 0.5 * v[i]
        seen[k, 15 + i] = 0.2 * w[i]
        for j in range(3):
            seen[k, 6 + 3 * i + j] = axes[i, j]
    for i in range(4):
        seen[k, 18 + i] = u[i] / full


@wp.kernel(enable_backward=False)
def judge(seed: int, craft: wp.array(dtype=Craft), nominal: float, place: wp.array(dtype=wp.vec3), velocity: wp.array(dtype=wp.vec3),
          attitude: wp.array(dtype=wp.quat), rates: wp.array(dtype=wp.vec3), thrust: wp.array(dtype=Rotors), goal: wp.array(dtype=wp.vec3),
          last: wp.array(dtype=wp.float32), age: wp.array(dtype=wp.int32), seen: wp.array2d(dtype=wp.float32), final: wp.array2d(dtype=wp.float32),
          reward: wp.array(dtype=wp.float32), crashed: wp.array(dtype=wp.float32), over: wp.array(dtype=wp.float32)):
    k = wp.tid()
    p, v, q, w, u = place[k], velocity[k], attitude[k], rates[k], thrust[k]
    far = wp.length(goal[k] - p)
    # It may stand on the ground for its first two seconds, and never after that.
    crash = far > 25.0 or (p[2] >= 0.0 and age[k] > 100) or not wp.isfinite(far + wp.length(v) + wp.length(w))
    reward[k] = wp.where(crash, -2.0, (last[k] - far) + 0.1 * wp.exp(-3.0 * far) + 0.1 * wp.max(0.0, 1.0 - 0.25 * far) - 0.002 * wp.length(w))
    crashed[k] = wp.where(crash, 1.0, 0.0)
    done = crash or age[k] >= EPISODE
    over[k] = wp.where(done, 1.0, 0.0)
    look(goal[k], p, v, q, w, u, nominal, k, final)
    if done:
        r = wp.rand_init(seed, k)
        goal[k] = wp.vec3(wp.randf(r, -4.0, 4.0), wp.randf(r, -4.0, 4.0), wp.randf(r, -8.0, -1.5))
        axis = wp.normalize(wp.vec3(wp.randn(r), wp.randn(r), wp.randn(r) + 1e-6))
        if wp.randf(r) < 0.3:  # from the pad
            place[k] = wp.vec3(wp.randf(r, -4.0, 4.0), wp.randf(r, -4.0, 4.0), 0.0)
            velocity[k] = wp.vec3(0.0, 0.0, 0.0)
            rates[k] = wp.vec3(0.0, 0.0, 0.0)
            attitude[k] = wp.quat_from_axis_angle(wp.vec3(0.0, 0.0, 1.0), wp.randf(r, -wp.PI, wp.PI))
            thrust[k] = Rotors()
        else:
            place[k] = wp.vec3(wp.randf(r, -4.0, 4.0), wp.randf(r, -4.0, 4.0), wp.randf(r, -8.0, -1.5))
            velocity[k] = 1.5 * wp.vec3(wp.randn(r), wp.randn(r), wp.randn(r))
            rates[k] = wp.vec3(wp.randn(r), wp.randn(r), wp.randn(r))
            attitude[k] = wp.quat_from_axis_angle(wp.vec3(0.0, 0.0, 1.0), wp.randf(r, -wp.PI, wp.PI)) * wp.quat_from_axis_angle(axis, 0.4 * wp.randn(r))
        age[k] = 0
    else:
        age[k] = age[k] + 1
    last[k] = wp.length(goal[k] - place[k])
    look(goal[k], place[k], velocity[k], attitude[k], rates[k], thrust[k], nominal, k, seen)


class Goals(MassFlight):
    """Fly to a place within 8 s, from the air or from the ground. Actions, -1 to 1 for each rotor, are thrust about the hover.
    A drone that crashes or runs out of time starts again at once. Every array stays on the device, for wp.to_torch."""
    def __init__(self, count, aircraft=None, device=None, seed=0, spread=0.1, wind=3.0):
        super().__init__(count, aircraft, device, seed, spread, wind)
        if self.rotors != 4:
            raise ValueError("this task flies quads")
        self.hover = 1.0 / self.aircraft["thrust_to_weight"]
        self.seed = seed
        floats = lambda *shape: wp.zeros(shape, dtype=wp.float32, device=self.device)
        self.goal = wp.zeros(count, dtype=wp.vec3, device=self.device)
        self.last, self.reward, self.crashed, self.over = (floats(count) for _ in range(4))
        self.seen, self.final = floats(count, LOOKS), floats(count, LOOKS)
        self.age = wp.full(count, EPISODE, dtype=wp.int32, device=self.device)
        self.judge()  # everyone is over time: that starts them
        # Spread out, so that they do not all start again together.
        self.age.assign(np.random.default_rng(seed).integers(0, EPISODE, count).astype(np.int32))

    def judge(self):
        self.seed += 1
        nominal = self.aircraft["thrust_to_weight"] * self.aircraft["mass_kg"] * G / 4
        wp.launch(judge, self.count, device=self.device, inputs=[
            self.seed, self.craft, nominal, self.place, self.velocity, self.attitude, self.rates, self.thrust, self.goal, self.last, self.age,
            self.seen, self.final, self.reward, self.crashed, self.over])

    def act(self, throttle):
        """One decision: `seen`, `reward` and `over` (with `crashed`, and `final`, the view before a restart) then hold its result."""
        self.step(throttle, CONTROL_TICKS)
        self.judge()


def throttle(action, hover):
    return (hover * (1.0 + action)).clip(0.0, 1.0)


def policy(looks=LOOKS, width=64):
    import torch
    net = torch.nn.Sequential(torch.nn.Linear(looks, width), torch.nn.Tanh(), torch.nn.Linear(width, width), torch.nn.Tanh(), torch.nn.Linear(width, 4))
    with torch.no_grad():
        net[-1].weight *= 0.01
        net[-1].bias *= 0
    return net


def train(aircraft=None, count=4096, rounds=400, device=None, seed=0, spread=0.1, wind=3.0, log=print):
    """Proximal policy optimization (Schulman et al. 2017), everything on the device. Returns the policy."""
    import torch
    torch.manual_seed(seed)
    world = Goals(count, aircraft, device, seed, spread, wind)
    where = wp.device_to_torch(world.device)
    if world.device.is_cuda:  # one queue for both, so that neither reads what the other has not written yet
        world.device.set_stream(wp.stream_from_torch(torch.cuda.current_stream(where)))
    actor, critic = policy().to(where), policy().to(where)
    critic[-1] = torch.nn.Linear(critic[-1].in_features, 1).to(where)
    noise = torch.nn.Parameter(torch.full((4,), -0.7, device=where))
    optimizer = torch.optim.Adam([*actor.parameters(), *critic.parameters(), noise], lr=1e-3)
    seen, final, reward, crashed, over = (wp.to_torch(a) for a in (world.seen, world.final, world.reward, world.crashed, world.over))
    steps, discount, smooth = 32, 0.99, 0.95
    start, rate = time.time(), 1e-3
    for k in range(rounds):
        views, actions, odds, worth, gains, falls = [], [], [], [], [], []
        with torch.no_grad():
            for _ in range(steps):
                spread_now = torch.distributions.Normal(actor(seen), noise.exp())
                action = spread_now.sample()
                views.append(seen.clone())
                actions.append(action)
                odds.append(spread_now.log_prob(action).sum(1))
                worth.append(critic(seen)[:, 0])
                world.act(throttle(action, world.hover).contiguous())
                ends = over.clone()
                # Out of time is not a crash: count what would have followed.
                gains.append(0.1 * reward + discount * critic(final)[:, 0] * (1 - crashed) * ends)
                falls.append(ends)
            ahead, edge, edges = critic(seen)[:, 0], 0.0, [None] * steps
            for i in reversed(range(steps)):
                edge = gains[i] + (1 - falls[i]) * discount * ahead - worth[i] + discount * smooth * (1 - falls[i]) * edge
                edges[i], ahead = edge, worth[i]
        views, actions, odds, worth, edges = (torch.cat(x) for x in (views, actions, odds, worth, edges))
        returns = edges + worth
        edges = (edges - edges.mean()) / (edges.std() + 1e-8)
        for _ in range(4):
            for pick in torch.randperm(len(views), device=where).chunk(4):
                now = torch.distributions.Normal(actor(views[pick]), noise.exp())
                change = now.log_prob(actions[pick]).sum(1) - odds[pick]
                ratio = change.exp()
                # Smaller steps when the policy has moved far from the one that flew these, larger when it hardly has.
                moved = (ratio - 1 - change).mean().item()
                rate = min(max(rate * (0.67 if moved > 0.016 else 1.5 if moved < 0.004 else 1.0), 1e-5), 3e-3)
                for group in optimizer.param_groups:
                    group["lr"] = rate
                loss = (-torch.min(ratio * edges[pick], ratio.clamp(0.8, 1.2) * edges[pick]).mean()
                        + 0.5 * (critic(views[pick])[:, 0] - returns[pick]).square().mean())
                optimizer.zero_grad()
                loss.backward()
                for part in ([*actor.parameters(), noise], critic.parameters()):  # apart, or the critic's drown the actor's
                    torch.nn.utils.clip_grad_norm_(part, 1.0)
                optimizer.step()
        if (k + 1) % 50 == 0:
            log(f"round {k + 1}: {(k + 1) * steps * count / 1e6:.0f} million decisions, {time.time() - start:.0f} s, "
                f"reward {reward.mean().item():.3f}, exploring by {noise.exp().mean().item():.2f}, rate {rate:.0e}")
    return actor.cpu()


def load(path):
    """A pilot that `train` saved, perhaps by someone else: (policy, its aircraft's numbers). Names and paths are refused."""
    import torch
    saved = torch.load(path, weights_only=True)
    if not isinstance(saved, dict) or not isinstance(saved.get("aircraft"), dict):
        raise ValueError("this pilot does not carry its aircraft's numbers")
    actor = policy()
    actor.load_state_dict(saved["weights"])
    return actor, profile(saved["aircraft"])


def score(actor, aircraft=None, count=4096, device=None, seed=1000, spread=0.1, wind=3.0):
    """Fly fresh drones for 8 s without exploring. How far each is from its place at the end, and the share that crashed."""
    import torch
    world = Goals(count, aircraft, device, seed, spread, wind)
    where = wp.device_to_torch(world.device)
    actor = actor.to(where)
    world.age.zero_()
    seen, crashed = wp.to_torch(world.seen), wp.to_torch(world.crashed)
    fallen = torch.zeros(count, dtype=torch.bool, device=where)
    with torch.no_grad():
        for _ in range(EPISODE - 1):
            world.act(throttle(actor(seen), world.hover).contiguous())
            wp.synchronize_device(world.device)
            fallen |= crashed > 0
    miss = wp.to_torch(world.last)[~fallen]
    actor.cpu()
    return miss.cpu().numpy(), fallen.float().mean().item()


def check(actor, aircraft=None, flights=20, seed=1, wind=2.0):
    """The policy in the full simulator, which it has never seen: gusts, noisy sensors, and a navigation filter's estimate in
    place of the truth. Each flight takes off from the pad, goes to three places and has 8 s for each. Returns, for the end of
    each leg, the metres left in truth and by the drone's own estimate (nan after a crash)."""
    import torch
    from .contingency import kestrel_py
    spec = profile(aircraft)
    lines = [f"{k} = {' '.join(map(str, v)) if isinstance(v, list) else v}" for k, v in spec.items() if k != "yaw_moment"]
    config = "rotor_model = 1\n" + "\n".join(lines) + f"\nyaw_moment = {spec['yaw_moment']}\nwind_speed = {wind}\nwind_gust = {0.3 * wind}\n"
    rng, hover, misses = np.random.default_rng(seed), 1 / spec["thrust_to_weight"], []
    follow = min(1.0, 1 / HZ / SUBSTEPS / spec["motor_tau"])
    for flight in range(flights):
        world, thrust = kestrel_py().World(config, seed + flight, [(0.0, 0.0)]), np.zeros(4)
        state, legs = world.sample()[0], []
        for _ in range(3):
            goal = rng.uniform((-4, -4, -8), (4, 4, -1.5))
            for _ in range(EPISODE):
                way = goal - state["p"]
                way *= min(1.0, 2.0 / max(np.linalg.norm(way), 1e-6))
                a, b, c, d = state["attitude"]
                axes = [1 - 2 * (c * c + d * d), 2 * (b * c - a * d), 2 * (b * d + a * c), 2 * (b * c + a * d), 1 - 2 * (b * b + d * d),
                        2 * (c * d - a * b), 2 * (b * d - a * c), 2 * (c * d + a * b), 1 - 2 * (b * b + c * c)]
                seen = np.concatenate([way, 0.5 * np.array(state["v"]), axes, 0.2 * np.array(state["gyro"]), thrust]).astype(np.float32)
                with torch.no_grad():
                    share = throttle(actor(torch.from_numpy(seen)), hover).double().numpy()
                state = world.step([share.tolist()], ticks=CONTROL_TICKS, motors=True)[0]
                for _ in range(CONTROL_TICKS * SUBSTEPS):  # the motors as the policy's aircraft would know them
                    thrust += (share - thrust) * follow
                if state["ground"] and state["time_s"] > 2.5:
                    break
            if state["ground"]:
                break
            legs.append([np.linalg.norm(goal - state[k]) for k in ("truth", "p")])
        misses += legs + [[math.nan] * 2] * (3 - len(legs))
    return np.array(misses)


def bench(device=None):
    """Physics steps a second (one drone, 1/200 s, four substeps) and whole learning decisions a second."""
    device = wp.get_device(device)
    count = 1 << (20 if device.is_cuda else 14)
    world = Goals(count, device=device)
    power = wp.full((count, 4), 0.5, dtype=wp.float32, device=device)

    def rate(do, each):
        do()
        wp.synchronize_device(device)
        times, start = 0, time.perf_counter()
        while time.perf_counter() - start < 2:
            for _ in range(5):
                do()
            wp.synchronize_device(device)
            times += 5
        return each * times / (time.perf_counter() - start)
    return {"device": device.name, "drones": count, "physics_steps_per_s": rate(lambda: world.step(power, HZ), count * HZ),
            "decisions_per_s": rate(lambda: world.act(power), count)}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="do", required=True)
    b, t, c = (sub.add_parser(name) for name in ("bench", "train", "check"))
    for each in (b, t):
        each.add_argument("--device", help="cuda:0 or cpu; the graphics card if there is one")
    t.add_argument("--out", type=Path, default=Path("pilot.pt"))
    t.add_argument("--aircraft", help="a name from models/ or a profile file")
    t.add_argument("--drones", type=int, default=4096)
    t.add_argument("--rounds", type=int, default=400)
    t.add_argument("--seed", type=int, default=0)
    c.add_argument("pilot", type=Path)
    c.add_argument("--flights", type=int, default=20)
    a = p.parse_args()
    if a.do == "bench":
        print(json.dumps(bench(a.device), indent=2))
        return
    if a.do == "train":
        import torch
        actor = train(a.aircraft, a.drones, a.rounds, a.device, a.seed)
        torch.save({"aircraft": profile(a.aircraft), "weights": actor.state_dict()}, a.out)
        miss, crashed = score(actor, a.aircraft, device=a.device)
        print(f"{a.out}: on new drones, {np.median(miss):.2f} m from the place after 8 s (90 % within {np.quantile(miss, 0.9):.2f} m), {crashed:.1%} crashed")
    else:
        miss = check(*load(a.pilot), a.flights)
        if np.isnan(miss).all():
            raise SystemExit("full simulator: every leg ended in a crash")
        truth, estimate = np.nanmedian(miss, axis=0)
        print(f"full simulator: {np.isnan(miss[:, 0]).mean():.0%} of {len(miss)} legs lost to a crash. The rest end {estimate:.2f} m from the place "
              f"by the drone's own estimate and {truth:.2f} m in truth (medians), which adds the error of its GPS")


if __name__ == "__main__":
    main()
