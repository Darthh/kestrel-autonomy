"""Stereo visual odometry on EuRoC: real body velocities for kestrel_replay.

    python -m kestrel_tools.euroc V1_02_medium --cameras      # fetch both cameras once
    python -m kestrel_tools.stereo_vo data/euroc/V1_02_medium  # writes vo_stereo.csv there

Frame to frame: rectify the stereo pair, track corners from the left image into the right to
get their depth from disparity, track them into the next left image (with a forward-backward
check), and solve the camera's motion with PnP inside RANSAC. The motion is moved into the
IMU body frame with the calibrated extrinsics, and divided by the frame interval: a body-frame
velocity, stamped at the middle of the interval. No IMU data is used, so the result is an
independent measurement for the filter to fuse.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

import numpy as np
import yaml

try:
    import cv2
except ImportError:  # optional: only this tool needs OpenCV
    cv2 = None

MIN_INLIERS = 25
MAX_SPEED = 5.0  # m/s; anything faster is a failed solve, not the vehicle


def calibration(cam_dir: Path):
    data = yaml.safe_load((cam_dir / "sensor.yaml").read_text(encoding="utf-8").replace("%YAML:1.0", ""))
    fu, fv, cu, cv = data["intrinsics"]
    K = np.array([[fu, 0.0, cu], [0.0, fv, cv], [0.0, 0.0, 1.0]])
    D = np.array(data["distortion_coefficients"], dtype=float)
    T_BS = np.array(data["T_BS"]["data"], dtype=float).reshape(4, 4)
    return K, D, T_BS, tuple(data["resolution"])


def frames(cam_dir: Path) -> list[tuple[int, Path]]:
    with open(cam_dir / "data.csv", newline="") as f:
        return [(int(r[0]), cam_dir / "data" / r[1].strip()) for r in csv.reader(f) if r and not r[0].startswith("#")]


class StereoOdometry:
    max_depth = 15.0
    motion_prior = None

    def __init__(self, sequence: Path):
        K0, D0, self.T_B_C0, size = calibration(sequence / "cam0")
        K1, D1, T_B_C1, _ = calibration(sequence / "cam1")
        T_C1_C0 = np.linalg.inv(T_B_C1) @ self.T_B_C0  # cam0 coordinates -> cam1 coordinates
        R0, R1, P0, P1, _, _, _ = cv2.stereoRectify(K0, D0, K1, D1, size, T_C1_C0[:3, :3].copy(),
                                                    T_C1_C0[:3, 3].reshape(3, 1).copy(), alpha=0)
        self.maps = [cv2.initUndistortRectifyMap(K, D, R, P, size, cv2.CV_32FC1) for K, D, R, P in ((K0, D0, R0, P0), (K1, D1, R1, P1))]
        self.K = P0[:3, :3]
        self.baseline = -P1[0, 3] / P1[0, 0]
        self.R_rect = R0  # rectified-left = R0 * cam0
        self.lk = dict(winSize=(21, 21), maxLevel=3, criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.01))

    def rectify(self, path: Path, cam: int) -> np.ndarray:
        image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        return cv2.remap(image, *self.maps[cam], cv2.INTER_LINEAR)

    def points3d(self, left: np.ndarray, right: np.ndarray):
        """Corners in the left image with depth from the right image, in rectified-left coordinates."""
        corners = cv2.goodFeaturesToTrack(left, maxCorners=600, qualityLevel=0.01, minDistance=10)
        if corners is None:
            return np.empty((0, 2), np.float32), np.empty((0, 3))
        pts = corners.reshape(-1, 2).astype(np.float32)
        return self.triangulate(left, right, pts)[:2]

    def triangulate(self, left, right, pts):
        matched, ok, _ = cv2.calcOpticalFlowPyrLK(left, right, pts, None, **self.lk)
        ok = ok.ravel() == 1
        disparity = pts[:, 0] - matched[:, 0]
        ok &= (np.abs(pts[:, 1] - matched[:, 1]) < 1.5) & (disparity > 1.0)
        pts, disparity = pts[ok], disparity[ok]
        f, cx, cy = self.K[0, 0], self.K[0, 2], self.K[1, 2]
        z = f * self.baseline / disparity
        xyz = np.column_stack([(pts[:, 0] - cx) * z / f, (pts[:, 1] - cy) * z / self.K[1, 1], z])
        keep = z < self.max_depth  # far points carry little depth information
        return pts[keep], xyz[keep], np.flatnonzero(ok)[keep]

    def motion(self, prev_left, next_left, pts, xyz):
        """Camera motion between two left frames, as a 4x4 transform in rectified coordinates."""
        if len(pts) < MIN_INLIERS:
            return None, 0
        initial, flags = None, 0
        if self.motion_prior is not None:
            # Project the stereo landmarks into the IMU-predicted next camera.
            predicted = xyz @ self.motion_prior[:3, :3].T + self.motion_prior[:3, 3]
            pixels = predicted @ self.K.T
            valid = pixels[:, 2] > .1
            initial = pts.copy()
            initial[valid] = pixels[valid, :2] / pixels[valid, 2:]
            flags = cv2.OPTFLOW_USE_INITIAL_FLOW
        fwd, ok1, _ = cv2.calcOpticalFlowPyrLK(prev_left, next_left, pts, initial, flags=flags, **self.lk)
        back, ok2, _ = cv2.calcOpticalFlowPyrLK(next_left, prev_left, fwd, None, **self.lk)
        ok = (ok1.ravel() == 1) & (ok2.ravel() == 1) & (np.linalg.norm(back - pts, axis=1) < 0.7)
        if ok.sum() < MIN_INLIERS:
            return None, int(ok.sum())
        found, rvec, tvec, inliers = cv2.solvePnPRansac(xyz[ok], fwd[ok], self.K, None, reprojectionError=1.5,
                                                        iterationsCount=200, flags=cv2.SOLVEPNP_ITERATIVE)
        if not found or inliers is None or len(inliers) < MIN_INLIERS:
            return None, 0 if inliers is None else len(inliers)
        T = np.eye(4)  # points: X_next = R X_prev + t
        T[:3, :3] = cv2.Rodrigues(rvec)[0]
        T[:3, 3] = tvec.ravel()
        return np.linalg.inv(T), len(inliers)  # pose of the next camera in the previous camera's frame

    def run(self, sequence: Path, out: Path) -> dict:
        left_frames, right_frames = frames(sequence / "cam0"), frames(sequence / "cam1")
        right = dict(right_frames)
        A = np.eye(4)
        A[:3, :3] = self.R_rect
        written = skipped = 0
        with open(out, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["#t_ns", "vx", "vy", "vz", "inliers"])
            prev = None
            for t_ns, path in left_frames:
                if t_ns not in right:
                    prev = None
                    continue
                left_img, right_img = self.rectify(path, 0), self.rectify(right[t_ns], 1)
                if prev is not None:
                    t_prev, prev_img, pts, xyz = prev
                    self.interval = t_prev, t_ns
                    T_rect, inliers = self.motion(prev_img, left_img, pts, xyz)
                    dt = (t_ns - t_prev) * 1e-9
                    if T_rect is not None and 0.0 < dt < 0.2:
                        T_cam = np.linalg.inv(A) @ T_rect @ A           # in cam0 coordinates
                        T_body = self.T_B_C0 @ T_cam @ np.linalg.inv(self.T_B_C0)  # body k -> body k+1
                        v = T_body[:3, 3] / dt
                        if np.linalg.norm(v) < MAX_SPEED:
                            w.writerow([(t_prev + t_ns) // 2, f"{v[0]:.5f}", f"{v[1]:.5f}", f"{v[2]:.5f}", inliers])
                            written += 1
                        else:
                            skipped += 1
                    else:
                        skipped += 1
                prev = (t_ns, left_img, *self.points3d(left_img, right_img))
        return {"frames": len(left_frames), "velocities": written, "skipped": skipped}


def compare(sequence: Path, vo_csv: Path) -> dict:
    """RMS difference between the VO velocities and motion capture, in the body frame."""
    gt = np.loadtxt(sequence / "groundtruth.csv", delimiter=",", comments="#")
    rows = np.loadtxt(vo_csv, delimiter=",", skiprows=1)
    t_gt = gt[:, 0]
    errs = []
    for t, vx, vy, vz, _ in rows:
        i = int(np.searchsorted(t_gt, t))
        if i <= 0 or i >= len(t_gt):
            continue
        q = gt[i, 4:8]  # w x y z, body to world
        w_, x, y, z = q
        R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w_), 2 * (x * z + y * w_)],
                      [2 * (x * y + z * w_), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w_)],
                      [2 * (x * z - y * w_), 2 * (y * z + x * w_), 1 - 2 * (x * x + y * y)]])
        v_body = R.T @ gt[i, 8:11]
        errs.append(np.array([vx, vy, vz]) - v_body)
    errs = np.array(errs)
    return {"samples": len(errs), "rms_per_axis": [float(x) for x in np.sqrt((errs ** 2).mean(axis=0))],
            "rms_norm": float(np.sqrt((errs ** 2).sum(axis=1).mean()))}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Stereo visual odometry for one EuRoC sequence.")
    parser.add_argument("sequence", type=Path)
    args = parser.parse_args(argv)
    if cv2 is None:
        raise SystemExit("needs OpenCV: pip install opencv-python-headless")
    out = args.sequence / "vo_stereo.csv"
    stats = StereoOdometry(args.sequence).run(args.sequence, out)
    stats.update(compare(args.sequence, out))
    print(f"wrote {out}: {stats}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
