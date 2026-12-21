"""Sparse stereo SLAM in the first camera frame. Run with python -m kestrel_tools.slam."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np

from .camera import StereoSurvey, StereoTracker
from .contingency import kestrel_py


class StereoMap(StereoTracker):
    """Keep metric landmarks in each keyframe's coordinates, so poses can be corrected."""

    def __init__(self, camera):
        super().__init__(camera.K, camera.baseline, camera.R)
        self.orb = cv2.ORB_create(nfeatures=750, edgeThreshold=16, fastThreshold=10)
        self.matcher = cv2.BFMatcher(cv2.NORM_HAMMING)
        self.keys = []
        self.loaded = 0
        self.pose = None
        self.closures = self.recoveries = 0
        self.last_check = -np.inf
        self.last_fix = -np.inf

    def features(self, left, right):
        points, descriptors = self.orb.detectAndCompute(left, None)
        if not points:
            return [], [], None
        pixels = np.float32([p.pt for p in points])
        uv, xyz, ids = self.triangulate(left, right, pixels)
        return uv, xyz, descriptors[ids]

    def match(self, uv, descriptors, limit):
        best, support = None, 14
        for i, (_, xyz, stored) in enumerate(self.keys[:limit]):
            pairs = self.matcher.knnMatch(stored, descriptors, k=2)
            good = [a for a, b in pairs if a.distance < 0.72 * b.distance and a.distance < 60]
            if len(good) <= support:
                continue
            obj = xyz[[m.queryIdx for m in good]]
            pixels = uv[[m.trainIdx for m in good]]
            ok, r, t, ids = cv2.solvePnPRansac(obj, pixels, self.K, None, reprojectionError=1.5)
            if not ok or ids is None or len(ids) <= support or len(ids) < .6 * len(good):
                continue
            if np.min(np.ptp(pixels[ids.ravel()], axis=0)) < 30:
                continue
            transform = np.eye(4)
            transform[:3, :3] = cv2.Rodrigues(r)[0]
            transform[:3, 3] = t.ravel()
            if np.any((obj[ids.ravel()] @ transform[2, :3] + t[2, 0]) <= 0):
                continue
            # Require an actual return, not just overlap with a wide field of view.
            if self.pose is not None and np.linalg.norm(t) > 2.5:
                continue
            best = i, self.keys[i][0] @ np.linalg.inv(transform)
            support = len(ids)
        return best

    def close(self, index, target):
        # Spread the rigid correction over the intervening poses, fixing the matched anchor.
        correction = target @ np.linalg.inv(self.pose)
        angle = cv2.Rodrigues(correction[:3, :3])[0]
        index = max(index, self.loaded - 1)
        for j in range(index + 1, len(self.keys)):
            fraction = (j - index) / (len(self.keys) - index)
            step = np.eye(4)
            step[:3, :3] = cv2.Rodrigues(angle * fraction)[0]
            step[:3, 3] = correction[:3, 3] * fraction
            pose = self.keys[j][0]
            pose[:] = step @ pose
        self.closures += 1

    def observe(self, t, left, right):
        velocity = super().observe(t, left, right)
        self.fixed = False
        if self.delta is None:
            self.pose = None
        elif self.pose is not None:
            self.pose = self.pose @ self.delta
        if self.prev is None or t - self.last_check < .19:
            return velocity
        self.last_check = t
        uv, xyz, descriptors = self.features(left, right)
        if len(uv) < 25 or np.median(xyz[:, 2]) < 3.:
            return velocity
        if not self.keys:
            self.pose = np.eye(4)
        elif self.pose is None:
            found = self.match(uv, descriptors, len(self.keys))
            if not found:
                return velocity
            self.pose = found[1]
            self.recoveries += 1
            self.fixed = True
        elif len(self.keys) >= 4 and t - self.last_fix > 1.:
            found = self.match(uv, descriptors, len(self.keys) - 3)
            if found and np.linalg.norm(found[1][:3, 3] - self.pose[:3, 3]) <= 4.:
                i, target = found
                self.close(i, target)
                self.pose = target
                self.fixed = True
        if self.fixed:
            self.last_fix = t
        if not self.keys or np.linalg.norm(self.pose[:3, 3] - self.keys[-1][0][:3, 3]) >= 1.5:
            self.keys.append((self.pose.copy(), xyz, descriptors))
        return velocity

    def landmarks(self):
        return np.vstack([xyz @ pose[:3, :3].T + pose[:3, 3] for pose, xyz, _ in self.keys])

    def save(self, path, world_from_map):
        if not self.keys:
            raise ValueError("no keyframes to save")
        poses, points, descriptors = zip(*self.keys)
        np.savez_compressed(path, world_from_map=world_from_map, poses=poses, landmarks=self.landmarks(),
                            points=np.vstack(points), descriptors=np.vstack(descriptors),
                            counts=[len(p) for p in points])

    def load(self, path):
        """Restore local metric landmarks and the original NED anchor for a new flight."""
        if self.keys or self.prev is not None:
            raise ValueError("load a map before observing any frames")
        with np.load(path, allow_pickle=False) as data:
            anchor, poses, counts = data["world_from_map"], data["poses"], data["counts"]
            points, descriptors = data["points"], data["descriptors"]
        if (counts.ndim != 1 or not len(counts) or counts.dtype.kind not in "iu" or
                np.any(counts < 25) or np.any(counts > 750) or counts.sum() != len(points) or
                points.shape != (len(points), 3) or descriptors.shape != (len(points), 32) or
                descriptors.dtype != np.uint8 or not np.isfinite(points).all() or np.any(points[:, 2] <= 0) or
                poses.shape != (len(counts), 4, 4) or anchor.shape != (4, 4)):
            raise ValueError("invalid stereo keyframes")
        transforms = np.concatenate((anchor[None], poses))
        rotations = transforms[:, :3, :3]
        if (not np.isfinite(transforms).all() or not np.allclose(transforms[:, 3], [0., 0., 0., 1.]) or
                not np.allclose(rotations @ rotations.transpose(0, 2, 1), np.eye(3), atol=1e-6) or
                not np.allclose(np.linalg.det(rotations), 1.)):
            raise ValueError("invalid map transform")
        offsets = np.cumsum(counts)[:-1]
        self.keys = list(zip(poses, np.split(points, offsets), np.split(descriptors, offsets)))
        self.loaded = len(self.keys)
        return anchor


def fly(config, seconds, seed=1, output=None, map_in=None, gain=1., focal=240.):
    flight = kestrel_py().Flight(config, seed)
    if not 0 < gain <= 8 or not np.isfinite(focal) or not 0 < seconds < np.inf:
        raise ValueError("invalid gain, focal length or duration")
    camera = StereoSurvey(seed, focal=focal)
    camera.texture = np.clip(camera.texture * gain, 0, 255).astype(np.uint8)
    camera.tracker = slam = StereoMap(camera)
    flight.set_camera(camera)
    anchor = slam.load(map_in) if map_in else None
    fused = 0
    while not flight.done() and flight.time() < seconds - 1e-8:
        before = camera.frames
        flight.advance(.05)
        if before == camera.frames or slam.pose is None:
            continue
        if anchor is None:
            position, (w, x, y, z) = flight.estimated_pose()
            skew = np.array([[0., -z, y], [z, 0., -x], [-y, x, 0.]])
            anchor = np.eye(4)
            anchor[:3, 3] = position
            anchor[:3, :3] = (np.eye(3) + 2 * (w * skew + skew @ skew)) @ camera.R
        if slam.fixed:
            fix = (anchor @ slam.pose)[:3, 3]
            fused += flight.visual_fix(*fix[:2], 2.)
    if output and slam.keys:
        slam.save(output, anchor)
    return {"frames": camera.frames, "keyframes": len(slam.keys), "closures": slam.closures,
                "recoveries": slam.recoveries, "fused": fused, "time": flight.time()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", type=Path)
    parser.add_argument("--seconds", type=float, default=30.)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--map-in", type=Path)
    parser.add_argument("--gain", type=float, default=1.)
    parser.add_argument("--focal", type=float, default=240.)
    args = parser.parse_args()
    print(json.dumps(fly(args.scenario.read_text(), args.seconds, output=args.output,
                         map_in=args.map_in, gain=args.gain, focal=args.focal)))
