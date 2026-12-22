"""Downward stereo simulator and live image-only odometry. Install opencv-python-headless."""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

from .stereo_vo import StereoOdometry


def rotation(q):
    w, x, y, z = q
    skew = np.array([[0., -z, y], [z, 0., -x], [-y, x, 0.]])
    return np.eye(3) + 2 * (w * skew + skew @ skew)


class StereoTracker(StereoOdometry):
    """Rectified camera motion. No position, simulated velocity or ground-truth depth input."""

    def __init__(self, intrinsics, baseline, camera_to_body):
        self.K, self.baseline = intrinsics, baseline
        self.rotation = camera_to_body
        self.max_depth = 80.0
        self.lk = dict(winSize=(19, 19), maxLevel=3)
        self.prev = None
        self.inliers = 0

    def observe(self, t, left, right):
        self.delta = None
        prev = self.prev
        self.inliers = 0
        if left.std() < 6 or right.std() < 6:
            self.prev = None
            return None
        self.prev = (t, left, *self.points3d(left, right))
        if prev is None or not 0 < t - prev[0] < 0.3:
            return None
        transform, self.inliers = self.motion(prev[1], left, prev[2], prev[3])
        if transform is None:
            return None
        v = self.rotation @ transform[:3, 3] / (t - prev[0])
        if np.linalg.norm(v) < 45:
            self.delta = transform
            return tuple(v)
        return None


class StereoSurvey:
    """Pinhole stereo with configurable radial distortion, lens pose and exposure blur.

    Ground is a tiled, textured horizontal plane at launch elevation. Scene contrast
    comes from Kestrel. Truth is used for rendering and optional annotations only.
    """

    def __init__(self, seed=1, size=(320, 240), focal=240., baseline=0.45, mount=(0., 0., 0.),
                 distortion=0., blur=0., output=None):
        w, h = size
        if not (16 <= w <= 4096 and 16 <= h <= 4096 and focal > 0 and baseline > 0 and 0 <= blur <= 1):
            raise ValueError("invalid camera geometry or blur")
        self.K = np.array([[focal, 0., w / 2], [0., focal, h / 2], [0., 0., 1.]])
        self.R = cv2.Rodrigues(np.asarray(mount, float))[0]
        self.baseline, self.blur = baseline, blur
        self.texture = cv2.GaussianBlur(np.random.default_rng(seed).integers(
            0, 256, (1024, 1024), dtype=np.uint8), (3, 3), 0.6)
        self.tracker = StereoTracker(self.K, baseline, self.R)
        self.previous = None
        y, x = np.indices((h, w), np.float32)
        pixels = np.stack([x, y], axis=-1)
        d = np.array([distortion, 0., 0., 0.])
        xy = cv2.undistortPoints(pixels.reshape(-1, 1, 2), self.K, d).reshape(h, w, 2)
        self.rays = np.dstack([xy, np.ones_like(x)])
        self.rectify = cv2.initUndistortRectifyMap(self.K, d, None, self.K, size, cv2.CV_32FC1)
        self.output = Path(output) if output else None
        self.frames = self.accepted = 0
        self.prediction = None
        if self.output:
            self.output.mkdir(parents=True, exist_ok=True)
            (self.output / "camera.json").write_text(json.dumps(dict(K=self.K.tolist(), baseline_m=baseline,
                camera_to_body=self.R.tolist(), distortion=d.tolist(), size=size, seed=seed, blur=blur)))

    def predict_pose(self, t, state):
        """Seed feature search from the independent visual-inertial filter, never renderer pose."""
        current = np.eye(4)
        current[:3, :3] = rotation(state["q"]) @ self.R
        current[:3, 3] = state["p"]
        self.tracker.motion_prior = None
        if self.prediction is not None and 0 < t - self.prediction[0] < .3:
            self.tracker.motion_prior = np.linalg.inv(current) @ self.prediction[1]
        self.prediction = t, current

    def render(self, position, q, contrast=1.):
        R = rotation(q) @ self.R
        rays = self.rays @ R.T.astype(np.float32)
        views = []
        for offset in (0., self.baseline):
            origin = np.asarray(position) + R[:, 0] * offset
            depth = -origin[2] / np.maximum(0.001, rays[:, :, 2])
            valid = (depth > 0.25) & (rays[:, :, 2] > 0.05)
            uv = (origin[:2] + rays[:, :, :2] * depth[:, :, None]) * 12
            im = cv2.remap(self.texture, uv.astype(np.float32), None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)
            im = np.clip(128 + (im.astype(float) - 128) * contrast, 0, 255).astype(np.uint8)
            im[~valid] = 128
            if not views:
                left_depth = np.where(valid, depth, np.nan).astype(np.float32)
            views.append(im)
        raw = views
        if self.previous is not None and self.blur:
            views = [cv2.addWeighted(a, 1-self.blur, b, self.blur, 0) for a, b in zip(raw, self.previous)]
        self.previous = raw
        return views, left_depth

    def __call__(self, t, position, q, contrast):
        images, depth = self.render(position, q, contrast)
        if self.output:
            np.savez_compressed(self.output / f"{self.frames:07}.npz", t=t, position_ned=position,
                                q_wxyz=q, left=images[0], right=images[1], depth_m=depth)
        left, right = [cv2.remap(im, *self.rectify, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE) for im in images]
        self.frames += 1
        v = self.tracker.observe(t, left, right)
        self.accepted += v is not None
        return v


if __name__ == "__main__":
    import argparse
    from .contingency import kestrel_py

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", type=Path)
    parser.add_argument("--seconds", type=float, default=10)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    camera = StereoSurvey(args.seed, output=args.output)
    flight = kestrel_py().Flight(args.scenario.read_text() + "\nscene_vision=1\n", args.seed)
    flight.set_camera(camera)
    flight.advance(args.seconds)
    status = flight.result() if flight.done() else dict(outcome="running", time=flight.time())
    print(json.dumps(dict(frames=camera.frames, velocities=camera.accepted, **status)))
