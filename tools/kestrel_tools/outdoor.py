"""The camera navigation of `camera_flight`, on photos that a real aircraft took outdoors.

    python -m kestrel_tools.outdoor data/vpair/vpair_sample --output docs/results/outdoor.json   # 20 s

The photos are the VPAIR sample (https://zenodo.org/records/6473989, 861 MB, for research): 199 pictures about 45 m apart,
taken straight down from a light aircraft 320 m over the Rhine valley, each with its position and attitude, and the same
views rendered from an older orthophoto and an elevation model. The rendered views become the map. The photos go through
the code that flies `camera_flight`: corners, tracks and a velocity from each pair, and a match with the map.

The sample has no IMU log and no times. So the turn between two photos and the height come from the aircraft's own
navigation, as does the speed at the start, and a velocity is judged by the distance it gives between two photos.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from .camera_flight import kestrel_py

FOCAL, GRID_NORTH = 757.95, math.radians(-1.33)  # of the 800 x 600 pictures, fitted to the rendered views alone (`calibrate`)
SCALE = 0.4  # to the 320 x 240 of the flights
CELL = 4.4  # m, the map's pixels, as in the flights
STEP = 40.0  # m, the elevation map's
DT = 0.5  # s, made up: only the distance between two photos counts
FIX_INFLATION = 2.2  # as in the flights: fixes close together share the map's error
GATE = 13.8  # chi-square, 2 degrees of freedom, 0.1 %


def rotation(roll: float, pitch: float, yaw: float) -> np.ndarray:
    (cr, cp, cy), (sr, sp, sy) = np.cos([roll, pitch, yaw]), np.sin([roll, pitch, yaw])
    return np.array([[cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr], [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr], [-sp, cp * sr, cp * cr]])


def turn_vector(R: np.ndarray) -> np.ndarray:
    angle = math.acos(np.clip((np.trace(R) - 1) / 2, -1, 1))
    axis = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]])
    return axis * (0.5 if angle < 1e-6 else angle / (2 * math.sin(angle)))


def poses(folder: Path) -> tuple[np.ndarray, np.ndarray]:
    """North, east, down in metres around the middle of the track, and body-to-local rotations."""
    rows = list(csv.DictReader(open(folder / "poses_query.txt", encoding="utf-8")))
    ecef = np.array([[float(r[k]) for k in "xyz"] for r in rows])
    a, e2 = 6378137.0, 6.69437999014e-3
    lon, flat = np.arctan2(ecef[:, 1], ecef[:, 0]), np.hypot(ecef[:, 0], ecef[:, 1])
    lat = np.arctan2(ecef[:, 2], flat * (1 - e2))
    for _ in range(8):
        n = a / np.sqrt(1 - e2 * np.sin(lat) ** 2)
        height = flat / np.cos(lat) - n
        lat = np.arctan2(ecef[:, 2], flat * (1 - e2 * n / (n + height)))
    middle = len(rows) // 2
    (sl, cl), (so, co) = (np.sin(lat[middle]), np.cos(lat[middle])), (np.sin(lon[middle]), np.cos(lon[middle]))
    ne = (ecef - ecef[middle]) @ np.array([[-sl * co, -sl * so, cl], [-so, co, 0]]).T
    turned = np.array([rotation(float(r["roll"]), float(r["pitch"]), float(r["yaw"]) + GRID_NORTH) for r in rows])
    return np.column_stack([ne, -height]), turned


def picture(folder: Path, kind: str, i: int) -> np.ndarray:
    from PIL import Image

    return np.array(Image.open(folder / kind / f"{i + 1:05d}.png").convert("L"))


def calibrate(folder: Path, p: np.ndarray) -> tuple[float, float]:
    """Focal length and how far the views' north is off true north, from rendered views only: corners followed from one
    view to the next, whose depths and positions are known."""
    kestrel = kestrel_py()

    def pair(i):
        a, b = picture(folder, "reference_views", i), picture(folder, "reference_views", i + 1)
        depth, corners, moved = np.load(folder / "reference_views" / f"depth_{i + 1:05d}.npy", allow_pickle=False), kestrel.find_corners(a, 40), p[i + 1] - p[i]
        z = depth[corners[:, 1].round().astype(int).clip(0, 599), corners[:, 0].round().astype(int).clip(0, 799)]
        found = kestrel.track_points(a, b, corners, corners + np.outer(750 / z, (-moved[1], moved[0])))
        ok = found[:, 2] > 0
        return np.column_stack([corners[ok], found[ok, :2], z[ok], np.repeat(moved[None], ok.sum(), 0)])

    with ThreadPoolExecutor(8) as pool:
        x, y, u, v, z, north, east, down = np.vstack(list(pool.map(pair, range(0, len(p) - 1, 4)))).T

    def miss(q):
        n, e = math.cos(q[1]) * north + math.sin(q[1]) * east, math.cos(q[1]) * east - math.sin(q[1]) * north
        return np.concatenate([((x - 399.5) * z - e * q[0]) / (z - down) + 399.5 - u, ((y - 299.5) * z + n * q[0]) / (z - down) + 299.5 - v])

    q = np.array([750.0, 0.0])
    for _ in range(40):
        r = miss(q)
        J = np.column_stack([(miss(q + (0.01, 0)) - r) / 0.01, (miss(q + (0, 1e-5)) - r) / 1e-5])
        w = 1 / (1 + (r / 0.5) ** 2)
        q -= np.linalg.lstsq(J * w[:, None], r * w, rcond=None)[0]
    return float(q[0]), float(q[1])


def build_map(folder: Path, p: np.ndarray) -> dict:
    """The rendered views, laid on the ground by their depths: grey levels and heights."""
    span = 2 * (np.abs(p[:, :2]).max() + 400)
    size, side = math.ceil(span / CELL), 2 * math.ceil(span / 2 / STEP) + 1
    span = size * CELL
    row, col = np.mgrid[0:600:2, 0:800:2]
    ray_n, ray_e = -(row - 299.5) / FOCAL, (col - 399.5) / FOCAL
    ray_n, ray_e = math.cos(GRID_NORTH) * ray_n - math.sin(GRID_NORTH) * ray_e, math.sin(GRID_NORTH) * ray_n + math.cos(GRID_NORTH) * ray_e

    def view(i):
        depth = np.load(folder / "reference_views" / f"depth_{i + 1:05d}.npy", allow_pickle=False)[::2, ::2].astype(float)
        return (p[i, 0] + ray_n * depth).ravel(), (p[i, 1] + ray_e * depth).ravel(), (-p[i, 2] - depth).ravel(), picture(folder, "reference_views", i)[::2, ::2].ravel()

    grey, seen, up, looked = np.zeros(size * size), np.zeros(size * size), np.zeros(side * side), np.zeros(side * side)
    with ThreadPoolExecutor(8) as pool:
        for n, e, h, g in pool.map(view, range(len(p))):
            at = ((span / 2 - n) / CELL).astype(int) * size + ((e + span / 2) / CELL).astype(int)
            grey += np.bincount(at, g, size * size)
            seen += np.bincount(at, minlength=size * size)
            node = np.rint(n / STEP + side // 2).astype(int) * side + np.rint(e / STEP + side // 2).astype(int)
            up += np.bincount(node, h, side * side)
            looked += np.bincount(node, minlength=side * side)
    return {"grey": spread(grey, seen, size).round().astype(np.uint8), "span": span, "heights": spread(up, looked, side)}


def spread(total: np.ndarray, count: np.ndarray, size: int) -> np.ndarray:
    """Means on a grid. Cells that nothing fell into take their neighbours' mean, ring by ring, and in the end the overall one."""
    value, known = np.where(count > 0, total / np.maximum(count, 1), 0.0).reshape(size, size), (count > 0).reshape(size, size)
    overall = value[known].mean()
    for _ in range(12):
        w, v = np.pad(known.astype(float), 1), np.pad(value * known, 1)
        near = sum(np.roll(w, s, (0, 1)) for s in ((0, 1), (0, -1), (1, 0), (-1, 0)))[1:-1, 1:-1]
        mean = sum(np.roll(v, s, (0, 1)) for s in ((0, 1), (0, -1), (1, 0), (-1, 0)))[1:-1, 1:-1] / np.maximum(near, 1)
        fill = ~known & (near > 0)
        value[fill], known = mean[fill], known | fill
    value[~known] = overall
    return value


class Track:
    """What the drone would carry: its position and the camera's steady velocity error (body frame), with their covariance."""

    def __init__(self, start: np.ndarray, speed: float):
        self.x, self.P = np.r_[start, 0.0, 0.0], np.diag([1.0, 1.0, (0.02 * speed) ** 2, (0.02 * speed) ** 2])

    def move(self, v: np.ndarray, cov: np.ndarray, R: np.ndarray) -> None:
        F = np.eye(4)
        F[:2, 2:] = -R[:2, :2] * DT
        self.x[:2] += (R[:2, :2] @ (v[:2] - self.x[2:]) + R[:2, 2] * v[2]) * DT
        self.P = F @ self.P @ F.T
        self.P[:2, :2] += (R @ cov @ R.T)[:2, :2] * DT**2

    def fix(self, z: np.ndarray, cov: np.ndarray) -> bool:
        S = self.P[:2, :2] + cov
        off = z - self.x[:2]
        if off @ np.linalg.solve(S, off) > GATE:
            return False
        K = self.P[:, :2] @ np.linalg.inv(S)
        self.x += K @ off
        self.P = self.P - K @ self.P[:2, :]
        return True


def replay(folder: Path, p: np.ndarray, R: np.ndarray, ground: dict, use_map: bool, prior: float = 20.0) -> dict:
    """The whole track in one go. Without the map it only has the camera's velocity; with it, a fix from every second photo."""
    kestrel = kestrel_py()
    nav = kestrel.FrameReplay(focal=FOCAL * SCALE, centre=(159.5, 119.5), width=320, height=240, map=ground["grey"], water=np.zeros((2, 2), np.uint8),
                              span=ground["span"], heights=ground["heights"].ravel().tolist(), step=STEP, mount_error=math.radians(0.1))
    from PIL import Image

    rng = np.random.default_rng(1)
    true_v = (p[1] - p[0]) / DT
    track, v = Track(p[0, :2], np.linalg.norm(true_v)), true_v
    out = {"steps": [], "fixes": [], "looks": [], "elsewhere": 0, "path": []}
    for i in range(len(p)):
        frame = np.array(Image.fromarray(picture(folder, "queries", i)).resize((320, 240), Image.Resampling.BOX))
        turned = turn_vector(R[i - 1].T @ R[i]) if i else np.zeros(3)
        half = R[i - 1] @ rodrigues(0.5 * turned) if i else R[0]
        sigma = math.sqrt(track.P[:2, :2].trace() / 2)
        got = nav.look(10 + i * DT, frame, np.r_[track.x[:2], p[i, 2]], R[i], v, min(sigma, 50.0), turned, DT if i else 0.0)
        if i:
            step = p[i] - p[i - 1]
            if got is not None:
                body, cov, tracks = got
                track.move(body, cov, half)
                v = half @ body
                error = half.T @ (v * DT - step)
                if i > 1:  # the first pair was looked for where its own true speed puts it
                    out["steps"].append([i, *error, math.sqrt(np.trace(cov[:2, :2]) / 2) * DT, float(np.linalg.norm(step)), tracks])
            else:
                track.x[:2] += (v * DT)[:2]  # nothing seen: as before, and less sure
                track.P[:2, :2] += np.eye(2) * 5.0**2
        if use_map:
            away = rng.normal(0, prior, 2)  # the matcher alone, asked from a wrong place
            look = nav.match(np.r_[p[i, :2] + away, p[i, 2]], R[i], np.eye(2) * prior**2)
            out["looks"].append([i, look["ok"], *(look["position"] - p[i, :2] if look["ok"] else (math.nan, math.nan)), look["peak"], look["runner_up"], look["reason"]])
            wrong = p[(i + len(p) // 3) % len(p), :2]  # and from a place 2 to 6 km away, where nothing can be right
            out["elsewhere"] += nav.match(np.r_[wrong + away, p[i, 2]], R[i], np.eye(2) * prior**2)["ok"]
            if i % 2 == 0:
                look = nav.match(np.r_[track.x[:2], p[i, 2]], R[i], track.P[:2, :2])
                taken = look["ok"] and track.fix(look["position"], FIX_INFLATION * look["cov"])
                out["fixes"].append([i, look["ok"], taken])
        out["path"].append(track.x[:2] - p[i, :2])
    return out


def rodrigues(w: np.ndarray) -> np.ndarray:
    angle = np.linalg.norm(w)
    if angle < 1e-9:
        return np.eye(3)
    x, y, z = w / angle
    K = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + math.sin(angle) * K + (1 - math.cos(angle)) * K @ K


def study(folder: Path) -> dict:
    p, R = poses(folder)
    ground = build_map(folder, p)
    camera, mapped = replay(folder, p, R, ground, False), replay(folder, p, R, ground, True)
    length = float(np.linalg.norm(np.diff(p, axis=0), axis=1).sum())
    s = np.array(camera["steps"])
    share = s[:, 1:3] / s[:, 5:6]
    good = [x for x in mapped["looks"] if x[1]]
    off = np.array([math.hypot(x[2], x[3]) for x in good])
    ends = {name: np.linalg.norm(np.array(r["path"]), axis=1) for name, r in (("camera", camera), ("with_map", mapped))}
    return {
        "photos": len(p), "track_m": round(length), "height_above_ground_m": 320,
        "velocity": {"pairs": len(p) - 2, "solved": len(s), "tracks_median": float(np.median(s[:, 6])),
                     "error_rms_percent": [round(100 * float(x), 2) for x in np.sqrt((share**2).mean(axis=0))],
                     "error_mean_percent": [round(100 * float(x), 2) for x in share.mean(axis=0)]},
        "map": {"tries": len(mapped["looks"]), "asked_from_m": 20, "fixes": len(good), "error_median_m": round(float(np.median(off)), 1) if good else None,
                "error_mean_north_east_m": [round(float(np.mean([x[j] for x in good])), 1) for j in (2, 3)] if good else None,
                "error_90_percent_m": round(float(np.percentile(off, 90)), 1) if good else None, "false_fixes_over_15_m": int((off > 15).sum()),
                "fixes_when_asked_kilometres_away": mapped["elsewhere"],
                "refused": {r: sum(x[6] == r for x in mapped["looks"]) for r in sorted({x[6] for x in mapped["looks"]} - {""})}},
        "whole_track": {name: {"error_rms_m": round(float(np.sqrt((e**2).mean())), 1), "worst_m": round(float(e.max()), 1), "end_m": round(float(e[-1]), 1),
                               "end_percent": round(100 * float(e[-1]) / length, 2)} for name, e in ends.items()}
        | {"fixes_taken": sum(x[2] for x in mapped["fixes"]), "fixes_asked": len(mapped["fixes"])},
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folder", type=Path, help="the unpacked vpair_sample")
    ap.add_argument("--output", type=Path, help="write the scores as JSON")
    ap.add_argument("--calibrate", action="store_true", help="only fit the lens again")
    args = ap.parse_args(argv)
    if args.calibrate:
        focal, north = calibrate(args.folder, poses(args.folder)[0])
        print(f"focal {focal:.2f} pixels, the views' north {math.degrees(north):.2f} degrees off true north")
        return 0
    result = study(args.folder)
    print(json.dumps(result, indent=1))
    if args.output:
        args.output.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
