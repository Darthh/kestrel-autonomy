"""Six-degree-of-freedom trainer experiments. All inputs in SI and radians."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

from .contingency import kestrel_py


def trainer(altitude=100, temperature=15, payload=0., **options):
    if not (1 <= altitude <= 8000):
        raise ValueError("use a height between 1 and 8000 m")
    return kestrel_py().Trainer(payload=payload, weather=f"atmosphere=1\nwind_speed=0\nambient_temp={temperature}\n",
                                **options)


def glide_trim(plane, speed, altitude):
    """Constant-speed power-off descent, with sink positive in NED."""
    return trim(plane, speed, altitude, glide=True)


def trim(plane, speed, altitude, *, glide=False):
    """Steady, straight, level flight. Reject separated flow and saturated controls."""
    if not np.isfinite([speed, altitude]).all() or speed <= 0 or altitude < 1:
        raise ValueError("invalid trim point")
    x = np.zeros(12)
    x[2:4] = [-altitude, speed]
    u = np.zeros(7)

    def residual(z):
        x[7], power_or_slope, u[2] = z[:3]
        if glide:
            x[3], x[5] = speed*np.cos(power_or_slope), speed*np.sin(power_or_slope)
        else:
            u[0] = power_or_slope
        if plane.elevons:
            x[6], x[8], u[1] = z[3:]
        plane.reset(x)
        return np.asarray(plane.derivative(u))[[3, 4, 5, 9, 10, 11] if plane.elevons else [3, 5, 10]]

    z = np.array([.025, .63, .01, 0., 0., 0.] if plane.elevons else [.06, .25, .03])
    if glide:
        z[:2] = [-.1, .15]
    lo = np.array([-.6 if glide else -.20, .00001, -.999, -.5, -.5, -.999])[:len(z)]
    hi = np.array([.279, .99999, .999, .5, .5, .999])[:len(z)]
    for _ in range(15):
        y = residual(z)
        if np.max(np.abs(y)) < 1e-7 and not plane.loads(u)["stalled"] and not plane.loads(u)["table_limited"]:
            return x, u
        eps = np.eye(len(z)) * 1e-6
        J = np.column_stack([(residual(z+h)-residual(z-h))/2e-6 for h in eps])
        z = np.clip(z-np.linalg.lstsq(J, y, rcond=None)[0], lo, hi)
    raise RuntimeError(f"no attached trim found, residual {np.linalg.norm(residual(z)):.3g}")


def linearize(plane, x, u):
    """Continuous-time A, B about airborne trim. Inputs are throttle and the three surfaces."""
    def f(state, controls):
        plane.reset(state)
        return np.asarray(plane.derivative(controls))
    try:
        A = np.column_stack([(f(x+h, u) - f(x-h, u)) / 2e-6 for h in np.eye(12) * 1e-6])
        B = np.column_stack([(f(x, u+h) - f(x, u-h)) / 2e-6 for h in np.eye(7)[:3 if plane.elevons else 4] * 1e-6])
        if plane.elevons:
            B = np.column_stack((B, np.zeros(len(x))))
        return A, B
    finally:
        plane.reset(x)


def performance(speed, altitude, payload=0., temperature=15., battery_wh=200., efficiency=.7, **options):
    plane = trainer(altitude, temperature, payload, **options)
    row = dict(speed_mps=speed, altitude_m=altitude, payload_kg=payload, status="trimmed")
    try:
        x, u = trim(plane, speed, altitude)
    except RuntimeError as exc:
        return dict(row, status=str(exc))
    A, _ = linearize(plane, x, u)
    thrust_off = u.copy()
    thrust_off[0] = 0
    force = -plane.mass_kg * plane.derivative(thrust_off)[3] / np.cos(x[7])
    power = force * speed / efficiency + 8  # illustrative motor efficiency and avionics watts
    return dict(row, pitch_deg=np.degrees(x[7]), throttle=u[0], elevator=u[2],
                residual=np.linalg.norm(plane.derivative(u)[3:]), endurance_min=60 * battery_wh / power,
                max_real_pole=float(np.max(np.linalg.eigvals(A[3:, 3:]).real)))


def transition(profile="trainer"):
    """Illustrative quad-plane experiment with continuous lift transfer during acceleration."""
    plane = trainer(hybrid=True, profile=profile)
    if plane.elevons:
        target, controls = trim(plane, 18., 60.)
    plane.reset([0, 0, -60] + [0]*9)
    for k in range(1501 if plane.elevons else 701):
        x = plane.state()
        pitch = np.clip(-.035/.83 - 1.7*x[7] - .35*x[10], -1., 1.)
        u = [.65, 0, pitch, 0, 0, 0, 0]
        if plane.elevons:
            u[0] = np.clip(controls[0] + .06*(18-x[3]), 0., 1.)
            u[1] = np.clip(controls[1] + 2*(target[6]-x[6]) - .4*x[9], -1., 1.)
            u[2] = np.clip(controls[2] + 5*(target[7]-x[7]) - .8*x[10], -1., 1.)
        # Feed forward the vertical load the wing alone cannot carry.
        down = plane.derivative(u)[5]
        u[6] = np.clip((down + 1.6*x[5] + .7*(x[2]+60))*plane.mass_kg/125, 0., 1.)
        loads = plane.loads(u)
        yield k * .01, -x[2], x[3], loads["lift_n"], loads["rotor_n"]
        plane.advance(u, .01)


def runway(friction=.65, grade=0., roughness=0.):
    plane = kestrel_py().Trainer(friction=friction, grade=grade, roughness=roughness)
    plane.reset([0, 0, -.5, 10, 0, 1, 0, 0, 0, 0, 0, 0])
    plane.advance([0,0,0,0,0,1,0], 10.)
    landing = plane.landing()
    plane.reset([0,0,-.28,0,0,0,0,0,0,0,0,0])
    for _ in range(400):
        rotate = 0.2 if plane.state()[3] > 13 else 0.
        plane.advance([1,0,rotate,0,.3,0,0], .05)
        if plane.landing()["takeoff_m"] >= 0:
            break
    return dict(landing, takeoff_m=plane.landing()["takeoff_m"])


def maneuvers():
    """Three runs from identical trim. Mechanical energy excludes motor and battery losses."""
    for maneuver in ("level", "bank", "glide"):
        plane = trainer()
        _, controls = trim(plane, 20., 100.)
        for k in range(401):
            x = plane.state()
            cmd = controls.copy()
            if maneuver == "bank":
                # Roll toward a mild bank and damp the roll rate.
                cmd[1] = np.clip(.7*(np.deg2rad(15)-x[6]) - .16*x[9], -.3, .3)
            elif maneuver == "glide":
                cmd[0] = 0.
            loads = plane.loads(cmd)
            energy = 8*(.5*np.dot(x[3:6], x[3:6])-9.80665*x[2])
            yield dict(maneuver=maneuver, t_s=k*.01, altitude_m=-x[2], speed_mps=loads["airspeed"],
                       roll_deg=np.degrees(x[6]), pitch_deg=np.degrees(x[7]), down_mps=x[5],
                       mechanical_j=energy, assist_n=loads["rotor_n"])
            plane.advance(cmd, .01)


def write_report(out, plot=False):
    out.mkdir(parents=True, exist_ok=True)
    rows = [performance(speed, height, payload) for payload in (0., 2., 4.) for height in (100, 1500, 3000)
            for speed in range(6, 42, 2)]
    with (out / "envelope.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(dict.fromkeys(k for row in rows for k in row)))
        writer.writeheader()
        writer.writerows(rows)
    plane = trainer()
    x, u = trim(plane, 20., 100.)
    A, B = linearize(plane, x, u)
    np.savez(out / "linearization.npz", x=x, u=u, A=A, B=B, poles=np.linalg.eigvals(A))
    with (out / "response.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["t_s", "elevator", "pitch_rad", "rate_rad_s", "speed_mps"])
        for k in range(500):
            command = u.copy()
            if 50 <= k < 70:
                command[2] += 0.03
            plane.advance(command, .01)
            z = plane.state()
            writer.writerow([(k+1)*.01, command[2], z[7], z[10], np.linalg.norm(z[3:6])])
    with (out / "transition.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["time_s", "height_m", "speed_mps", "wing_lift_n", "rotor_thrust_n"])
        writer.writerows(transition())
    flights = list(maneuvers())
    with (out / "maneuvers.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(flights[0]))
        writer.writeheader()
        writer.writerows(flights)
    report = dict(dry=runway(), wet=runway(.2),
                  sensitivity=[performance(20., 100., lift_slope=slope) for slope in (4., 5., 6.)])
    (out / "runway.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    if plot:
        import matplotlib.pyplot as plt
        fig, axes = plt.subplots(1, 2, figsize=(11, 4), layout="constrained")
        for height in (100, 1500, 3000):
            group = [r for r in rows if r["status"] == "trimmed" and r["altitude_m"] == height and not r["payload_kg"]]
            axes[0].plot([r["speed_mps"] for r in group], [r["throttle"] for r in group], ".-", label=f"{height} m")
        for payload in (0, 2, 4):
            group = [r for r in rows if r["status"] == "trimmed" and r["altitude_m"] == 100 and r["payload_kg"] == payload]
            axes[1].plot([r["speed_mps"] for r in group], [r["endurance_min"] for r in group], ".-", label=f"{payload} kg")
        for ax, ylabel in zip(axes, ("Required throttle", "Illustrative endurance (min)")):
            ax.set(xlabel="True airspeed (m/s)", ylabel=ylabel)
            ax.legend()
            ax.grid(alpha=.2)
        fig.suptitle("Kestrel trainer  /  steady flight")
        fig.savefig(out / "envelope.png", dpi=160)
        plt.close(fig)
        fig, axes = plt.subplots(2, 2, figsize=(10, 6), layout="constrained")
        for ax, key, label in zip(axes.flat, ("speed_mps", "roll_deg", "down_mps", "mechanical_j"),
                                  ("Airspeed (m/s)", "Roll (°)", "Descent (m/s)", "Mechanical energy (J)")):
            for mode in ("level", "bank", "glide"):
                group = [r for r in flights if r["maneuver"] == mode]
                ax.plot([r["t_s"] for r in group], [r[key] for r in group], label=mode)
            ax.set(xlabel="Time (s)", ylabel=label)
            ax.grid(alpha=.2)
            ax.legend()
        fig.savefig(out / "maneuvers.png", dpi=150)
        plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs/trainer"))
    parser.add_argument("--plot", action="store_true")
    args = parser.parse_args()
    write_report(args.out, args.plot)
