"""Matched-seed scene and atmosphere experiments with optional plots."""
import argparse
import csv
from pathlib import Path

import numpy as np

from . import runner


def measure(out, seed, scenario, case, *settings):
    root = out / case
    flight = runner.run(scenario, seed, root, settings)
    data = np.genfromtxt(root / scenario / str(seed) / "environment.csv", delimiter=",", names=True)
    if not np.allclose(data["t"], flight.col("t")):
        raise ValueError("environment and flight samples are out of sync")
    return flight, data


def vision(out, seed, blank):
    case = "blank" if blank else "textured"
    options = ["scene_vision=1"]
    if blank:
        options.append("map_featureless=290 -30 48")
    flight, data = measure(out, seed, "flow_survey", case, *options)
    # Score the third survey strip, away from takeoff and landing.
    use = (data["t"] >= 150) & (data["t"] <= 190)
    if not use.any():
        raise RuntimeError("flight never reached the evaluation interval")
    error = np.hypot(flight.col("ex")-flight.col("px"), flight.col("ey")-flight.col("py"))
    sigma = np.sqrt(flight.col("pxx")+flight.col("pyy"))
    lost = data["texture_rejected"][use].astype(bool)
    return dict(seed=seed, scene=case, outcome=flight.summary["outcome"],
                rejected_s=.1*int(np.sum(lost)), restored=bool(np.any(lost[:-1] & ~lost[1:])),
                mean_quality=np.mean(data["texture_quality"][use]), gps_fraction=np.mean(flight.col("gps_used")[use]),
                peak_error_m=max(error[use]), peak_sigma_m=max(sigma[use]))


def weather(out, seed, temperature, elevation):
    case = f"weather-{temperature}-{elevation}"
    flight, data = measure(out, seed, "vtol_aero_wind", case, "atmosphere=1",
                           f"ambient_temp={temperature}", f"site_elevation={elevation}")
    wing = data["required_lift_mps2"] > 0
    if not wing.any():
        raise RuntimeError("flight never reached wing mode")
    return dict(seed=seed, temp_c=temperature, elevation_m=elevation, outcome=flight.summary["outcome"],
                density_kg_m3=np.mean(data["density_kg_m3"][wing]),
                lift_mps2=np.mean(data["required_lift_mps2"][wing]),
                assist_mps2=np.mean(data["rotor_assist_mps2"][wing]), charge_pct=data["charge_pct"][-1])


def report(out, seeds, plot=False):
    out.mkdir(parents=True, exist_ok=True)
    scenes, air = [], []
    for seed in seeds:
        scenes.extend(vision(out, seed, blank) for blank in (False, True))
        air.extend(weather(out, seed, t, h) for t in (5, 20, 35) for h in (0, 1500))
    for name, rows in (("scenes", scenes), ("weather", air)):
        with (out / f"{name}.csv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    if plot:
        import matplotlib.pyplot as plt
        fig, axs = plt.subplots(2, 2, figsize=(9, 6), layout="constrained")
        for key, label, ax in zip(("density_kg_m3", "lift_mps2", "assist_mps2", "charge_pct"),
                                  ("Air density (kg/m³)", "Required lift (m/s²)",
                                   "Rotor assistance (m/s²)", "Charge left (%)"), axs.flat):
            for h in (0, 1500):
                temps = (5, 20, 35)
                means = [np.mean([v[key] for v in air if v["elevation_m"] == h and v["temp_c"] == t]) for t in temps]
                ax.plot(temps, means, "o-", label=f"{h} m")
            ax.set(xlabel="Temperature (°C)", ylabel=label)
            ax.legend()
            ax.grid(alpha=.2)
        fig.savefig(out / "weather.png", dpi=150)
        plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seeds", type=int, default=1, help="number of matched seeds starting at 1")
    parser.add_argument("--plot", action="store_true")
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("use at least one seed")
    report(args.out, range(1, args.seeds+1), args.plot)
