"""Paired navigation trials. python -m kestrel_tools.navigation_study routes --seeds 30"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from . import runner
from .gnss_ingest import parse_urbannav_csv


def recovery(run: runner.Run, tolerance: float = 5.0, dwell: float = 2.0) -> list[dict]:
    """Each loss of aid, ending at the next loss or end of flight. Do not count receiver warm-up."""
    tel = run.telemetry
    t, used = tel["t"], tel["gps_used"].astype(bool)
    error = np.hypot(tel["ex"] - tel["px"], tel["ey"] - tel["py"])
    available = tel["gps"].astype(bool)
    for e in run.events:
        if e["kind"] in ("raim_alarm", "raim_clear"):
            alarm = e["kind"] == "raim_alarm"
            available[t >= e["t"]] = False if alarm else tel["gps"][t >= e["t"]]
    starts = np.flatnonzero(used[:-1] & ~used[1:]) + 1
    rows = []
    for i, stop in zip(starts, [*starts[1:], len(t)]):
        signal = next((k for k in range(i, stop) if available[k]), None)
        fix = next((k for k in range(i, stop) if used[k]), None)
        stable = since = None
        if fix is not None:
            for k in range(fix, stop):
                if error[k] > tolerance or not np.isfinite(error[k]):
                    since = None
                elif since is None:
                    since = k
                if since is not None and t[k] - t[since] >= dwell - 1e-8:
                    stable = since
                    break
        rows.append(dict(loss_s=float(t[i]), return_s=None if signal is None else float(t[signal]),
                         first_fix_s=None if fix is None or signal is None else float(t[fix] - t[signal]),
                         stable_s=None if stable is None or signal is None else float(t[stable] - t[signal]),
                         peak_correction_m=float(max(tel["gps_step_m"][i:stop])),
                         peak_error_m=float(max(error[i:stop]))))
    return rows


def visibility_conflicts(run: runner.Run, path: Path) -> int:
    """Count empty satellite epochs falsely reported as fresh fusion."""
    counts: dict[float, int] = {}
    with path.open(newline="") as stream:
        for row in csv.DictReader(stream):
            t = float(row["t"])
            counts[t] = counts.get(t, 0) + int(row["used"])
    return sum(bool(used) and (counts.get(t) == 0 or counts.get(stamp) == 0)
               for t, stamp, used in zip(run.col("t"), run.col("gps_fused_at"), run.col("gps_used")))


def return_rates(path: Path) -> dict:
    """Fraction of expected lidar returns received by 10 m range band."""
    bins: dict[int, list[int]] = {}
    with path.open(newline="") as stream:
        for row in csv.DictReader(stream):
            distance = float(row["target_m"])
            if distance >= 0:
                pair = bins.setdefault(int(distance // 10) * 10, [0, 0])
                pair[0] += int(row["valid"])
                pair[1] += 1
    return {str(d): {"targets": n, "return_rate": hits / n} for d, (hits, n) in sorted(bins.items())}


def percentiles(values):
    if not values:
        return {"samples": 0}
    if not np.isfinite(values).all():
        raise ValueError("non-finite range residual")
    return dict(samples=len(values), median_m=float(np.median(values)), p95_m=float(np.percentile(values, 95)))


def range_residuals(path, *, urban=False):
    """Score aligned ranges against surveyed tag/anchor positions or clock-corrected GNSS geometry."""
    with path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    if not rows:
        raise ValueError("missing observations")
    measured = parse_urbannav_csv(path) if urban else rows
    residuals = []
    last = {}
    gaps = []
    for raw, obs in zip(rows, measured):
        t = float(obs["t"])
        key = obs["sat" if urban else "anchor"]
        if not key or not np.isfinite(t) or (key in last and t <= last[key]):
            raise ValueError("expected ordered observations per satellite or anchor")
        if key in last:
            gaps.append(t - last[key])
        last[key] = t
        if urban and raw.get("expected_m"):
            expected = float(raw["expected_m"])
        else:
            tx, rx = ("sat", "rx") if urban else ("anchor", "tag")
            delta = [float(raw[f"{tx}_{k}"]) - float(raw[f"{rx}_{k}"]) for k in "xyz"]
            expected = np.linalg.norm(delta) + (float(raw["correction_m"]) if urban else 0.)
        distance = float(obs["pseudorange_m" if urban else "range_m"])
        if not distance > 0 or not expected > 0:
            raise ValueError("ranges must be positive")
        residuals.append(distance - expected)
    return dict(**percentiles(residuals), rms_m=float(np.sqrt(np.mean(np.square(residuals)))),
                max_interval_s=max(gaps, default=None))


def camera_scores(path):
    data = np.genfromtxt(path, delimiter=",", names=True, ndmin=1)
    error = np.sqrt(sum((data["v" + axis] - data["tv" + axis]) ** 2 for axis in "xyz"))
    good = np.isfinite(error) & (data["used"] > 0)
    # Time from the first bad velocity to one second of sustained valid tracking.
    bad = np.flatnonzero(good & (error > 1.))
    recovered = None
    if len(bad):
        for i in range(bad[0] + 1, len(data)):
            j = np.searchsorted(data["t"], data["t"][i] + 1. - 1e-8)
            if j < len(data) and np.all(good[i:j+1] & (error[i:j+1] <= 1.)):
                recovered = float(data["t"][i] - data["t"][bad[0]])
                break
    hover = good & (np.hypot(data["tvx"], data["tvy"]) < .5)
    return dict(bad_frames=len(bad), recovery_s=recovered,
                false_motion=int(np.sum(hover & (np.hypot(data["vx"], data["vy"]) > 1.))),
                frames=len(data), tracked=int(good.sum()), moving_tracks=int(data["moving_used"].sum()),
                rejected=int(data["flow_rejected"].sum()), used=int(data["used"].sum()),
                velocity_rmse=float(np.sqrt(np.mean(error[good] ** 2))) if good.any() else None)


ANCHORS = "uwb_anchors=0 -6 2 0 6 10 70 -6 10 70 6 2"
ROOF = "moving_roof=-180 150 4 0 10 5"
STUDIES = {
    "uwb": ("env_warehouse", {"off": (), "spread": (ANCHORS,), "survey": (ANCHORS, "uwb_survey_sigma=0.25"),
                              "cluster": ("uwb_anchors=0 -1 3 0 1 3 1 -1 4 1 1 4",),
                              "failure": (ANCHORS, "uwb_failed=3", "uwb_fail_at=10", "uwb_drop_prob=0.25"),
                              "blocked": ("uwb_anchors=0 -6 2 0 6 10 70 -16 5 70 6 2", "uwb_nlos_bias=4")}),
    "vision": ("camera_flight", {"static": (), "moving": (ROOF,), "reject": (ROOF, "reject_moving=1"),
                                 "narrow": ("moving_roof=-180 150 4 0 5 2", "reject_moving=1")}),
    "reflections": ("env_high_rise", {"random": (), "geometric": ("gnss_specular=1",)}),
    "routes": ("env_coastal_fog", {str(m): (f"nav_aware_routing={m}",) for m in range(3)}),
    "recovery": ("env_railway_tunnel", {"tunnel": (), "slow": ("gnss_reacquire=1.5",), "blend": ("gps_blend_s=1",)}),
    "weather": ("dark_garage", {"clear": (), "fog": ("visibility=60",), "dense": ("visibility=25",),
                                 "rain": ("rain_mm_h=15",)}),
}


def study(name: str, seeds: int, out: Path) -> list[dict]:
    if seeds < 1:
        raise ValueError("at least one seed is required")
    scenario, variants = STUDIES[name]
    rows = []
    for seed in range(1, seeds + 1):
        for variant, settings in variants.items():
            root = out / name / variant
            if name == "weather":
                settings += ("lidar_motion_comp=1",)
            if name == "vision":
                settings += ("duration=20",)
            run = runner.run(scenario, seed, root, settings, ("--lidar-log",) if name == "weather" else ())
            folder = root / scenario / str(seed)
            tel = run.telemetry
            err = np.hypot(tel["px"] - tel["ex"], tel["py"] - tel["ey"])
            row = dict(seed=seed, variant=variant, outcome=run.summary["outcome"],
                       outside_5m_s=float(np.diff(tel["t"])[err[:-1] > 5.].sum()),
                       peak_m=float(max(err)), battery_pct=float(tel["battery"][-1]),
                       duration_s=float(tel["t"][-1]), recovery=recovery(run),
                       distance_m=float(np.hypot(np.diff(tel["px"]), np.diff(tel["py"])).sum()))
            row["unrecovered"] = sum(e["stable_s"] is None for e in row["recovery"])
            if name == "routes":
                row["choices"] = [e["detail"] for e in run.events if e["kind"] == "route_choice"]
            if (folder / "gnss_visibility.csv").exists():
                row["conflicts"] = visibility_conflicts(run, folder / "gnss_visibility.csv")
            if name == "weather":
                row["lidar"] = return_rates(folder / "lidar_scan.csv")
            row["failed_checks"] = [c.rule for c in run.checks if not c.passed]
            if name == "uwb":
                row["uwb"] = run.summary.get("uwb")
                row["peak_vertical_m"] = float(max(abs(tel["pz"] - tel["ez"])))
            if name == "vision":
                row["camera"] = camera_scores(folder / "camera.csv")
            if name == "reflections":
                with (folder / "gnss_visibility.csv").open(newline="") as stream:
                    row["path_excess"] = percentiles([float(r["excess_m"]) for r in csv.DictReader(stream) if int(r["used"])])
            rows.append(row)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=STUDIES)
    parser.add_argument("--seeds", type=int, default=5)
    parser.add_argument("--out", type=Path, default=Path("runs/navigation"))
    parser.add_argument("--urbannav", type=Path, help="Observation CSV with corrected expected_m")
    parser.add_argument("--viral", type=Path, help="Held-out NTU VIRAL tag, anchor and range observations")
    args = parser.parse_args()
    if args.viral and args.study != "uwb":
        parser.error("--viral requires uwb")
    if args.urbannav and args.study != "reflections":
        parser.error("--urbannav requires reflections")
    rows = study(args.study, args.seeds, args.out)
    if args.viral:
        reference = range_residuals(args.viral)
        for row in rows:
            row["observed_residual"] = reference
    if args.urbannav:
        reference = range_residuals(args.urbannav, urban=True)
        for row in rows:
            row["observed_residual"] = reference
            if row["path_excess"]["samples"]:
                row["p95_difference_m"] = row["path_excess"]["p95_m"] - reference["p95_m"]
    path = args.out / f"{args.study}.json"
    path.write_text(json.dumps(rows, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(path)


if __name__ == "__main__":
    main()
