"""Flights on camera frames alone (camera_flight = 1): how well they go, what the camera saw, and the same code on real frames.

    python -m kestrel_tools.camera_flight study --output docs/results/camera_flight.json   # about 5 minutes on 24 cores
    python -m kestrel_tools.camera_flight strip runs/camera_flight.jpg                     # what it saw and tracked
    python -m kestrel_tools.camera_flight euroc data/euroc/V1_02_medium                    # frames that a real drone took

The study flies the scenario camera_flight over a longer survey, each seed in its own wind and light, and the same
flights again on the velocity model that a flight uses otherwise. Then come harder places and conditions. Everything
is scored against the simulator's truth, which the drone never gets.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from . import atlas, runner
from .contingency import kestrel_py

SCENARIO = "camera_flight"
LONG = ("survey=-300 900 300 1200", "duration=900", "fence_radius=1900")
TORREY = ("map_source=atlas:torrey-pines", "home=0 0", "duration=900", "fence_radius=1900")
# The velocity model that camera_flight takes the place of, at its own rate and with its own errors, and its map matching.
MODEL = ("camera_flight=0", "vo_rate=20", "vo_bias_sigma=0.15", "vo_scale_sigma=0.02")
FALSE_FIX = 15.0  # m


def weather(seed: int) -> tuple[str, ...]:
    """A wind and a light of its own for each seed: up to 10 m/s, and from full daylight down to a hundredth of it."""
    rng = np.random.default_rng(seed)
    wind = rng.uniform(0, 10)
    return (f"wind_speed={wind:.1f}", f"wind_from={rng.uniform(0, 360):.0f}", f"wind_gust={0.3 + 0.2 * wind:.1f}", f"light={10 ** rng.uniform(-2, 0):.3f}")


CONDITIONS = {
    "camera": ("Mission Bay, each flight in its own wind and light", LONG, 24, True),
    "velocity_model": ("The same flights on the velocity model", LONG + MODEL, 24, True),
    "hills": ("Torrey Pines: bluffs and canyons, 130 m of relief", TORREY + ("survey=300 200 900 900",), 12, True),
    "dark": ("Three thousandths of daylight, as after sunset", LONG + ("light=0.003",), 12, False),
    "crooked_camera": ("A camera mounted 0.5 degrees off per axis instead of 0.1", LONG + ("camera_mount_error=0.5",), 12, False),
    "open_sea": ("A survey 700 to 1,500 m out over the sea", TORREY + ("survey=-300 -1500 0 -700",), 12, False),
}


def frames(folder: Path, telemetry_height) -> dict[str, np.ndarray]:
    table = np.genfromtxt(folder / "camera.csv", delimiter=",", names=True)
    out = {name: table[name] for name in table.dtype.names}
    out["height"] = telemetry_height(out["t"])
    return out


def rms(x) -> float:
    return float(np.sqrt(np.mean(np.square(x)))) if len(x) else math.nan


def places(looks: list[dict]) -> dict:
    """Where the camera gave a velocity, and how good a one, by what was in the picture."""
    f = {name: np.concatenate([look[name] for look in looks]) for name in looks[0]}
    up = f["height"] > 10
    turning = f["turn"] > math.radians(10)
    kinds = {"all": up, "land": up & (f["water"] < 0.1), "shore": up & (f["water"] >= 0.1) & (f["water"] <= 0.9), "open_water": up & (f["water"] > 0.9),
             "turning": up & turning, "below_10_m": ~up & (f["height"] > 2)}
    out = {}
    for kind, at in kinds.items():
        seen = at & np.isfinite(f["vx"])
        error = np.column_stack([f[f"v{a}"] - f[f"tv{a}"] for a in "xyz"])[seen]
        sigma = np.column_stack([f[f"s{a}"] for a in "xyz"])[seen]
        out[kind] = {"frames": int(at.sum()), "with_velocity": round(float(seen.sum() / max(at.sum(), 1)), 3),
                     "tracks": round(float(f["tracks"][at].mean()), 0) if at.any() else None,
                     "error_rms_mps": round(rms(error), 3) if len(error) else None,
                     "stated_sigma_mps": round(rms(sigma), 3) if len(error) else None}
    tried, fixed = f["map_tried"] > 0, np.isfinite(f["map_en"])
    off = np.hypot(f["map_en"], f["map_ee"])[fixed]
    return {"velocity": out, "map": {"tries": int(tried.sum()), "fixes": int(fixed.sum()), "false_fixes": int((off > FALSE_FIX).sum()),
                                     "error_median_m": round(float(np.median(off)), 2) if len(off) else None}}


def fly(name: str, out: Path, pool: ThreadPoolExecutor) -> dict:
    about, overrides, seeds, own_weather = CONDITIONS[name]
    runs = list(pool.map(lambda seed: runner.run(SCENARIO, seed, out / name, overrides + (weather(seed) if own_weather else ())), range(1, seeds + 1)))
    metric = lambda key: [r.metrics[key] for r in runs if r.metrics.get(key) is not None]
    result = {"about": about, "settings": list(overrides), "flights": len(runs), "completed": sum(r.summary["outcome"] == "completed" for r in runs),
              "outcomes": sorted({r.summary["outcome"] for r in runs}),
              "camera_doubted": sum(any(e["kind"] == "camera_doubted" for e in r.events) for r in runs),  # by the drone's own check
              "position_rms_m": round(rms(metric("rmse_h")), 2), "worst_error_m": round(max(metric("max_err")), 1),
              "landing_error_m": {"mean": round(float(np.mean(metric("landing_error"))), 1), "worst": round(max(metric("landing_error")), 1)},
              "nees_mean": round(float(np.mean(metric("nees_mean"))), 2), "within_3_sigma": round(float(np.mean(metric("within_3sigma"))), 3)}
    looks = [frames(out / name / SCENARIO / str(r.seed), lambda t, r=r: np.interp(t, r.col("t"), -r.col("pz"))) for r in runs
             if (out / name / SCENARIO / str(r.seed) / "camera.csv").is_file()]
    return result | (places(looks) if looks else {})


def study(output: Path | None, only: list[str]) -> dict:
    kestrel = kestrel_py()
    with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(max(1, (runner.os.cpu_count() or 2) // 2)) as pool:
        results = {}
        for name in only or CONDITIONS:
            r = results[name] = fly(name, Path(folder), pool)
            seen = f", velocity in {r['velocity']['all']['with_velocity']:.0%} of frames" if "velocity" in r else ""
            print(f"{name:15} {r['completed']}/{r['flights']} completed, {r['position_rms_m']} m rms, worst {r['worst_error_m']} m, "
                  f"landing {r['landing_error_m']['mean']} m, NEES {r['nees_mean']}{seen}", flush=True)
    atlas.decode_camera("mission-bay")
    flight = kestrel.Flight(runner.scenario_path(SCENARIO).read_text(encoding="utf-8"), 1)
    flight.advance(120)
    view = flight.camera()
    data = {"scenario": SCENARIO, "camera": "320 x 240 pixels, 90 degrees across, 10 frames a second", "conditions": results,
            "onboard_ms_per_frame": round(1e3 * view["seconds"] / view["frames"], 1)}
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    return data


def map_photo(site: str, north: np.ndarray, east: np.ndarray) -> np.ndarray:
    """The atlas's own photo at local points, as AtlasSite::greyAt reads it: the drone's map."""
    folder = atlas.decode(site)
    meta = json.loads((folder / "site.json").read_text())
    (lat, lon), (west, south, east_edge, north_edge) = meta["base"], meta["bounds3857"]
    photo = np.fromfile(folder / "aerial.gray", np.uint8)
    size = math.isqrt(len(photo))
    north_degree, east_degree = atlas.degrees(lat)
    x = 6378137.0 * np.radians(lon + east / east_degree)
    y = 6378137.0 * np.arcsinh(np.tan(np.radians(lat + north / north_degree)))
    col = np.clip(((x - west) / (east_edge - west) * size).astype(int), 0, size - 1)
    row = np.clip(((north_edge - y) / (north_edge - south) * size).astype(int), 0, size - 1)
    return photo.reshape(size, size)[row, col]


def strip(output: Path, seed: int = 1, times=(60.0, 97.0, 150.0, 285.0)) -> None:
    """The frames at some times of one flight with their tracks, over the same ground on the drone's map."""
    from PIL import Image, ImageDraw, ImageFont

    config = runner.scenario_path(SCENARIO).read_text(encoding="utf-8")
    site = runner.scenario_config(SCENARIO)["map_source"].removeprefix("atlas:")
    atlas.decode_camera(site)
    flight = kestrel_py().Flight(config, seed)
    font, scale, columns = ImageFont.load_default(20), 1.25, []
    for t in times:
        flight.advance(t - flight.time())
        view, (p, q, _) = flight.camera(), flight.truth()
        height, width = view["frame"].shape
        size = round(width * scale), round(height * scale)
        picture = Image.fromarray(view["frame"]).convert("RGB").resize(size, Image.Resampling.BICUBIC)
        draw = ImageDraw.Draw(picture)
        for x0, y0, x1, y1, used in view["tracks"]:
            a, b = np.array([x0, y0]) * scale, np.array([x1, y1]) * scale
            draw.line([*(b + 4 * (a - b)), *b], fill=(90, 230, 120) if used else (255, 90, 70), width=1)  # four frames long
            draw.ellipse([*(b - 1.5), *(b + 1.5)], fill=(90, 230, 120) if used else (255, 90, 70))
        yaw = math.atan2(2 * (q[0] * q[3] + q[1] * q[2]), 1 - 2 * (q[2] ** 2 + q[3] ** 2))
        ahead = -(np.arange(size[1]) - size[1] / 2)[:, None] / scale / 160 * -p[2]
        right = (np.arange(size[0]) - size[0] / 2)[None, :] / scale / 160 * -p[2]
        known = map_photo(site, p[0] + ahead * math.cos(yaw) - right * math.sin(yaw), p[1] + ahead * math.sin(yaw) + right * math.cos(yaw))
        column = Image.new("RGB", (size[0], 2 * size[1] + 30), (16, 18, 22))
        column.paste(picture, (0, 24))
        column.paste(Image.fromarray(known).convert("RGB"), (0, 30 + size[1]))
        tracked = f"{int(view['tracks'][:, 4].sum())} tracks" if view["velocity"] else "no velocity"
        ImageDraw.Draw(column).text((4, 3), f"{t:.0f} s, {-p[2]:.0f} m up: {tracked}", fill=(235, 235, 235), font=font)
        columns.append(column)
    wide = Image.new("RGB", (sum(c.width for c in columns) + 6 * (len(columns) - 1), columns[0].height), (16, 18, 22))
    x = 0
    for column in columns:
        wide.paste(column, (x, 0))
        x += column.width + 6
    output.parent.mkdir(parents=True, exist_ok=True)
    wide.save(output, quality=82)


def euroc(sequence: Path) -> dict:
    """The flights' own corners, tracks and velocities on a EuRoC sequence's stereo frames, and OpenCV's beside them."""
    from .stereo_vo import StereoOdometry, compare

    kestrel = kestrel_py()

    class OwnFrontEnd(StereoOdometry):
        def __init__(self, folder):
            super().__init__(folder)
            imu = np.loadtxt(folder / "imu.csv", delimiter=",", comments="#")
            self.imu_t, gyro = imu[:, 0], imu[:, 1:4]
            still = gyro[:200]  # the first second, before take-off
            self.angle = np.vstack([np.zeros(3), np.cumsum((gyro - still.mean(axis=0)) * 0.005, axis=0)])
            self.to_body = self.T_B_C0[:3, :3] @ self.R_rect.T
            self.velocity = np.zeros(3)

        def points3d(self, left, right):
            corners = kestrel.find_corners(left, 28)
            found = kestrel.track_points(left, right, corners, corners - (15, 0))
            disparity = corners[:, 0] - found[:, 0]
            ok = (found[:, 2] > 0) & (np.abs(corners[:, 1] - found[:, 1]) < 1.5) & (disparity > 1.0)
            z = self.K[0, 0] * self.baseline / np.where(ok, disparity, 1.0)
            ok &= z < self.max_depth
            xyz = np.column_stack([(corners[:, 0] - self.K[0, 2]) * z / self.K[0, 0], (corners[:, 1] - self.K[1, 2]) * z / self.K[1, 1], z])
            return corners[ok], xyz[ok]

        def motion(self, prev_left, next_left, pts, xyz):
            import cv2

            dt = (self.interval[1] - self.interval[0]) * 1e-9
            first, last = np.searchsorted(self.imu_t, self.interval)
            turn = cv2.Rodrigues(self.to_body.T @ (self.angle[last] - self.angle[first]))[0]  # next rectified camera to the one before
            if len(pts) < 20:
                return None, len(pts)
            ahead = (xyz - self.velocity * dt) @ turn
            guess = ahead[:, :2] / ahead[:, 2:] * self.K[0, 0] + self.K[:2, 2]
            inside = np.all((guess > 20) & (guess < np.array(next_left.shape[::-1]) - 20), axis=1)
            found = kestrel.track_points(prev_left, next_left, pts, np.where(inside[:, None], guess, pts))
            ok = found[:, 2] > 0
            solved = kestrel.solve_velocity(xyz[ok], (found[ok, :2] - self.K[:2, 2]) / self.K[0, 0], dt, turn, 0.002 * math.sqrt(0.005 * dt), self.K[0, 0])
            if solved is None:
                self.velocity = np.zeros(3)
                return None, int(ok.sum())
            self.velocity = np.asarray(solved[0])
            T = np.eye(4)
            T[:3, :3], T[:3, 3] = turn, self.velocity * dt
            return T, solved[2]

    out = {}
    with tempfile.TemporaryDirectory() as folder:
        for name, kind in (("kestrel", OwnFrontEnd), ("opencv", StereoOdometry)):
            file = Path(folder) / f"{name}.csv"
            out[name] = kind(sequence).run(sequence, file)
            out[name].update(compare(sequence, file))
    return {"sequence": sequence.name} | out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("study")
    one.add_argument("--output", type=Path)
    one.add_argument("--only", nargs="+", choices=CONDITIONS, default=[])
    two = commands.add_parser("strip")
    two.add_argument("output", type=Path)
    two.add_argument("--seed", type=int, default=1)
    three = commands.add_parser("euroc")
    three.add_argument("sequence", type=Path)
    three.add_argument("--output", type=Path, help="the study's file, to add the scores to")
    args = parser.parse_args(argv)
    if args.command == "study":
        study(args.output, args.only)
    elif args.command == "strip":
        strip(args.output, args.seed)
    else:
        scores = euroc(args.sequence)
        print(json.dumps(scores, indent=1))
        if args.output:
            data = json.loads(args.output.read_text(encoding="utf-8"))
            args.output.write_text(json.dumps(data | {"real_frames": scores}, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
