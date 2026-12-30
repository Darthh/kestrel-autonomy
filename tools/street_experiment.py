#!/usr/bin/env python3
"""Run and analyze the Release 1 urban street GNSS experiment sweep.

Sweeps altitude, street width, route heading, sky seed and receiver noise
assumptions alongside an unobstructed control and a covered passage, checks
the simulator's raycast visibility log against analytic wall intersections,
counts overconfident fixes immediately after canyon exit, and writes CSV/JSON
summaries plus a predicted-vs-observed uncertainty plot.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
from kestrel_tools.metrics import CHI2_95_2D  # noqa: E402
from kestrel_tools.runner import find_sim  # noqa: E402

STREET_LEN = 120.0
WALL_THICKNESS = 30.0
WALL_HEIGHT = 60.0
START_OFFSET = -60.0
END_OFFSET = STREET_LEN + 60.0
EXIT_WINDOW_S = 15.0


def _rot(n: float, e: float, heading_deg: float) -> tuple[float, float]:
    rad = math.radians(heading_deg)
    c, s = math.cos(rad), math.sin(rad)
    return c * n - s * e, s * n + c * e


def _rect_building(n0: float, n1: float, e0: float, e1: float, base: float, top: float, heading_deg: float) -> str:
    corners = [_rot(n, e, heading_deg) for n, e in ((n0, e0), (n1, e0), (n1, e1), (n0, e1))]
    flat = " ".join(f"{n:.3f} {e:.3f}" for n, e in corners)
    return f"{base:.3f} {top:.3f} 4 {flat}"


def build_street(width: float, heading_deg: float, covered: bool = False, alt: float = 30.0) -> list[str]:
    half = 0.5 * width
    walls = [
        _rect_building(0.0, STREET_LEN, -(half + WALL_THICKNESS), -half, 0.0, WALL_HEIGHT, heading_deg),
        _rect_building(0.0, STREET_LEN, half, half + WALL_THICKNESS, 0.0, WALL_HEIGHT, heading_deg),
    ]
    if covered:
        roof_base = max(alt + 6.0, 20.0)
        roof_top = max(roof_base + 6.0, WALL_HEIGHT)
        walls.append(_rect_building(30.0, 90.0, -half, half, roof_base, roof_top, heading_deg))
    return walls


def write_scenario(path: Path, *, name: str, alt: float, width: float, heading_deg: float, sky_seed: int,
                   assumed_sigma: float, true_sigma: float, control: bool = False, covered: bool = False,
                   tight: bool = False, reacquire: float = 0.0, duration: float = 80.0) -> None:
    hn, he = _rot(START_OFFSET, 0.0, heading_deg)
    en, ee = _rot(END_OFFSET, 0.0, heading_deg)
    buildings = [] if control else build_street(width, heading_deg, covered=covered, alt=alt)
    lines = [
        f"name = {name}",
        f"duration = {duration}",
        f"altitude = {alt}",
        "cruise_speed = 8",
        f"home = {hn:.3f} {he:.3f}",
        f"waypoints = {hn:.3f} {he:.3f} {alt:.3f}, {en:.3f} {ee:.3f} {alt:.3f}",
        "mission_end = hold",
        "path_planning = 0",
        "safety_monitor = 0",
        "gnss_pseudorange = 1",
        f"gnss_tight = {1 if tight else 0}",
        "gnss_scene_visibility = 1",
        f"gnss_sky_seed = {sky_seed}",
        f"gnss_range_sigma = {assumed_sigma}",
        f"gnss_reacquire = {reacquire}",
        "vo_outages = 0-200",
    ]
    if abs(true_sigma - assumed_sigma) > 1e-12:
        lines.extend([
            "sensor_mismatch = 1",
            f"truth_gnss_range_sigma = {true_sigma}",
        ])
    if buildings:
        lines.append("buildings = " + "   ".join(buildings))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _ray_hits_aabb(origin: np.ndarray, direction: np.ndarray, low: np.ndarray, high: np.ndarray, max_range: float = 2000.0) -> bool:
    t0, t1 = 0.0, max_range
    for i in range(3):
        if abs(direction[i]) < 1e-12:
            if origin[i] < low[i] or origin[i] > high[i]:
                return False
        else:
            inv = 1.0 / direction[i]
            a, b = (low[i] - origin[i]) * inv, (high[i] - origin[i]) * inv
            t0 = max(t0, min(a, b))
            t1 = min(t1, max(a, b))
            if t0 > t1:
                return False
    return t0 <= max_range


def verify_analytic_visibility(telemetry: list[dict[str, str]], vis_rows: list[dict[str, str]], width: float, max_checks: int = 400) -> tuple[int, int]:
    """Compare C++ gnss_visibility.csv against independent axis-aligned wall slabs (heading=0)."""
    half = 0.5 * width
    boxes = [
        (np.array([0.0, -(half + WALL_THICKNESS), -WALL_HEIGHT]), np.array([STREET_LEN, -half, 0.0])),
        (np.array([0.0, half, -WALL_HEIGHT]), np.array([STREET_LEN, half + WALL_THICKNESS, 0.0])),
    ]
    tel_t = np.array([float(r["t"]) for r in telemetry])
    tel_p = np.array([[float(r["px"]), float(r["py"]), float(r["pz"])] for r in telemetry])
    checked = 0
    mismatches = 0
    for row in vis_rows[:: max(1, len(vis_rows) // max_checks)]:
        t = float(row["t"])
        idx = int(np.argmin(np.abs(tel_t - t)))
        if abs(tel_t[idx] - t) > 0.02:
            continue
        p = tel_p[idx]
        el = math.radians(float(row["el_deg"]))
        az = math.radians(float(row["az_deg"]))
        los = np.array([math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), -math.sin(el)])
        hit = any(_ray_hits_aabb(p, los, lo, hi) for lo, hi in boxes)
        got = row["blocked"] == "1"
        checked += 1
        if hit != got:
            mismatches += 1
    return checked, mismatches


def load_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def analyze_run(cfg: dict, out_dir: Path) -> tuple[dict, dict[str, np.ndarray]]:
    telemetry = load_csv(out_dir / "telemetry.csv")
    vis = load_csv(out_dir / "gnss_visibility.csv")
    summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))

    t = np.array([float(r["t"]) for r in telemetry])
    pos = np.array([[float(r["px"]), float(r["py"]), float(r["pz"])] for r in telemetry])
    est = np.array([[float(r["ex"]), float(r["ey"]), float(r["ez"])] for r in telemetry])
    pxx = np.array([float(r["pxx"]) for r in telemetry])
    pyy = np.array([float(r["pyy"]) for r in telemetry])

    heading = math.radians(cfg["heading_deg"])
    fwd = np.array([math.cos(heading), math.sin(heading)])
    along = pos[:, :2] @ fwd
    err_h = np.linalg.norm(est[:, :2] - pos[:, :2], axis=1)
    pred_h_rms = np.sqrt(np.maximum(0.0, pxx + pyy))
    pred_h_1d = np.sqrt(np.maximum(0.0, 0.5 * (pxx + pyy)))

    by_t: dict[float, int] = {}
    used_by_t: dict[float, int] = {}
    for row in vis:
        rt = round(float(row["t"]), 3)
        by_t[rt] = by_t.get(rt, 0) + (1 if row["visible"] == "1" else 0)
        used_by_t[rt] = used_by_t.get(rt, 0) + (1 if row["used"] == "1" else 0)
    vis_t = np.array(sorted(by_t))
    vis_count = np.array([by_t[k] for k in vis_t]) if len(vis_t) else np.zeros(0)
    used_count = np.array([used_by_t[k] for k in vis_t]) if len(vis_t) else np.zeros(0)

    dt_vis = 0.2 if len(vis_t) < 2 else float(np.median(np.diff(vis_t)))
    outage_s = float(np.sum(used_count < 4) * dt_vis) if len(used_count) else 0.0

    in_canyon = (along >= 0.0) & (along <= STREET_LEN)
    after_exit_idx = np.flatnonzero(along > STREET_LEN)
    if len(after_exit_idx):
        t_exit = t[after_exit_idx[0]]
        exit_mask = (t >= t_exit) & (t <= t_exit + EXIT_WINDOW_S)
        overconf = int(np.sum(err_h[exit_mask] > CHI2_95_2D * pred_h_1d[exit_mask]))
        exit_samples = int(np.sum(exit_mask))
    else:
        overconf, exit_samples = 0, 0

    mid_mask = np.abs(along - 0.5 * STREET_LEN) <= 5.0
    mid_vis = [by_t[k] for k in (round(float(tt), 3) for tt in t[mid_mask]) if k in by_t]  # the sky is logged less often than the flight

    row = {
        **cfg,
        "outcome": summary["outcome"],
        "end_time": summary["end_time"],
        "visible_min": int(vis_count.min()) if len(vis_count) else -1,
        "visible_mean": round(float(vis_count.mean()), 2) if len(vis_count) else -1.0,
        "visible_mid": round(float(np.mean(mid_vis)), 2) if mid_vis else None,
        "outage_s": round(outage_s, 2),
        "peak_pred_h_rms_m": round(float(pred_h_rms.max()), 3),
        "mean_obs_h_err_m": round(float(err_h.mean()), 3),
        "peak_obs_h_err_m": round(float(err_h.max()), 3),
        "canyon_peak_err_m": round(float(err_h[in_canyon].max()), 3) if np.any(in_canyon) else None,
        "overconfident_post_exit": overconf,
        "post_exit_samples": exit_samples,
    }
    series = {"t": t, "along": along, "err_h": err_h, "pred_h_rms": pred_h_rms, "vis_t": vis_t, "vis_count": vis_count}
    return row, series


def build_cases(quick: bool) -> list[dict]:
    cases = [
        {"name": "control_open_30m", "alt": 30.0, "width": 20.0, "heading_deg": 0.0, "sky_seed": 5, "assumed_sigma": 1.0, "true_sigma": 1.0, "control": True, "covered": False},
        {"name": "street_5m", "alt": 5.0, "width": 20.0, "heading_deg": 0.0, "sky_seed": 5, "assumed_sigma": 1.0, "true_sigma": 1.0, "control": False, "covered": False},
        {"name": "street_30m", "alt": 30.0, "width": 20.0, "heading_deg": 0.0, "sky_seed": 5, "assumed_sigma": 1.0, "true_sigma": 1.0, "control": False, "covered": False},
        {"name": "covered_passage_30m", "alt": 30.0, "width": 20.0, "heading_deg": 0.0, "sky_seed": 5, "assumed_sigma": 1.0, "true_sigma": 1.0, "control": False, "covered": True},
    ]
    if quick:
        return cases
    cases.extend([
        {"name": "street_65m", "alt": 65.0, "width": 20.0, "heading_deg": 0.0, "sky_seed": 5, "assumed_sigma": 1.0, "true_sigma": 1.0, "control": False, "covered": False},
        {"name": "width_12m", "alt": 30.0, "width": 12.0, "heading_deg": 0.0, "sky_seed": 5, "assumed_sigma": 1.0, "true_sigma": 1.0, "control": False, "covered": False},
        {"name": "width_40m", "alt": 30.0, "width": 40.0, "heading_deg": 0.0, "sky_seed": 5, "assumed_sigma": 1.0, "true_sigma": 1.0, "control": False, "covered": False},
        {"name": "heading_45deg", "alt": 30.0, "width": 20.0, "heading_deg": 45.0, "sky_seed": 5, "assumed_sigma": 1.0, "true_sigma": 1.0, "control": False, "covered": False},
        {"name": "heading_90deg", "alt": 30.0, "width": 20.0, "heading_deg": 90.0, "sky_seed": 5, "assumed_sigma": 1.0, "true_sigma": 1.0, "control": False, "covered": False},
        {"name": "sky_seed_11", "alt": 30.0, "width": 20.0, "heading_deg": 0.0, "sky_seed": 11, "assumed_sigma": 1.0, "true_sigma": 1.0, "control": False, "covered": False},
        {"name": "sky_seed_23", "alt": 30.0, "width": 20.0, "heading_deg": 0.0, "sky_seed": 23, "assumed_sigma": 1.0, "true_sigma": 1.0, "control": False, "covered": False},
        {"name": "sigma_under_0.5_vs_2", "alt": 30.0, "width": 20.0, "heading_deg": 0.0, "sky_seed": 5, "assumed_sigma": 0.5, "true_sigma": 2.0, "control": False, "covered": False},
        {"name": "sigma_over_3_vs_2", "alt": 30.0, "width": 20.0, "heading_deg": 0.0, "sky_seed": 5, "assumed_sigma": 3.0, "true_sigma": 2.0, "control": False, "covered": False},
    ])
    return cases


def plot_results(plotted: list[tuple[str, dict[str, np.ndarray]]], out_path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (ax_err, ax_vis) = plt.subplots(2, 1, figsize=(9.5, 6.5), sharex=True)
    for label, s in plotted:
        ax_err.plot(s["along"], s["err_h"], label=f"{label} observed error")
        ax_err.plot(s["along"], s["pred_h_rms"], linestyle="--", alpha=0.8, label=f"{label} predicted RMS")
        vis_along = np.interp(s["vis_t"], s["t"], s["along"]) if len(s["vis_t"]) else np.zeros(0)
        ax_vis.step(vis_along, s["vis_count"], where="post", label=label)
    for ax in (ax_err, ax_vis):
        ax.axvspan(0.0, STREET_LEN, color="#dce5e8", alpha=0.5, label="_nolegend_")
        ax.grid(alpha=0.3)
    ax_err.set_ylabel("Horizontal error / RMS (m)")
    ax_err.set_title("Urban street GNSS sweep: predicted uncertainty vs observed error")
    ax_err.legend(fontsize=7, ncol=2)
    ax_vis.set_ylabel("Direct satellites visible")
    ax_vis.set_xlabel("Distance along street centerline (m)")
    ax_vis.set_ylim(-0.3, 8.5)
    ax_vis.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sim", type=Path, default=None, help="Path to kestrel_sim binary")
    parser.add_argument("--out", type=Path, default=Path("runs/street_experiment"), help="Output directory")
    parser.add_argument("--seed", type=int, default=1, help="Simulation seed")
    parser.add_argument("--quick", action="store_true", help="Run the 4 core conditions only")
    args = parser.parse_args()
    if importlib.util.find_spec("matplotlib") is None:
        parser.error("the plot needs matplotlib: pip install matplotlib")

    sim = args.sim or find_sim("kestrel_sim")
    args.out.mkdir(parents=True, exist_ok=True)
    cases = build_cases(args.quick)
    rows: list[dict] = []
    plotted: list[tuple[str, dict[str, np.ndarray]]] = []
    analytic_total = 0
    analytic_mismatches = 0

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        for cfg in cases:
            cfg_path = tmp_path / f"{cfg['name']}.cfg"
            run_dir = tmp_path / cfg["name"]
            write_scenario(cfg_path, **{k: v for k, v in cfg.items() if k != "name"}, name=cfg["name"])
            subprocess.run([str(sim), str(cfg_path), "--seed", str(args.seed), "--out", str(run_dir)], check=True, stdout=subprocess.DEVNULL)
            row, series = analyze_run(cfg, run_dir)
            if not cfg["control"] and not cfg["covered"] and cfg["heading_deg"] == 0.0 and cfg["alt"] == 30.0:
                checked, bad = verify_analytic_visibility(load_csv(run_dir / "telemetry.csv"), load_csv(run_dir / "gnss_visibility.csv"), cfg["width"])
                analytic_total += checked
                analytic_mismatches += bad
            rows.append(row)
            if cfg["name"] in {"control_open_30m", "street_5m", "street_30m", "covered_passage_30m"}:
                plotted.append((cfg["name"], series))

    summary_json = {"analytic_checks": analytic_total, "analytic_mismatches": analytic_mismatches, "runs": rows}
    (args.out / "summary.json").write_text(json.dumps(summary_json, indent=2) + "\n", encoding="utf-8")
    with (args.out / "summary.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    plot_results(plotted, args.out / "street_sweep.png")

    print(f"Analytic wall checks: {analytic_total - analytic_mismatches}/{analytic_total} matched")
    for r in rows:
        print(f"{r['name']:24s} vis={r['visible_min']}..{r['visible_mean']:.1f} outage={r['outage_s']:5.1f}s "
              f"pred_rms_max={r['peak_pred_h_rms_m']:6.2f}m err_max={r['peak_obs_h_err_m']:6.2f}m "
              f"overconf_exit={r['overconfident_post_exit']}/{r['post_exit_samples']}")
    return 1 if analytic_mismatches else 0


if __name__ == "__main__":
    raise SystemExit(main())
