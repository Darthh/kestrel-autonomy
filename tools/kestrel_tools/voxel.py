"""Explore free space toward a goal using only LiDAR and estimated poses."""
import argparse
import json
from collections import deque
from itertools import product
from pathlib import Path

import numpy as np

from .contingency import kestrel_py
from .geometry import lidar_rays

BEAMS = lidar_rays(19, 72, (-72, 72)).reshape(-1, 3)
RANGE = 8.
NEIGHBOURS = [step for step in product((-1, 0, 1), repeat=3) if sum(map(abs, step)) == 1]
MARGIN = np.array(list(product((-1, 0, 1), repeat=3)))


def cell(p):
    return tuple(np.rint(p).astype(int).tolist())


def inside(p):
    return max(abs(p[0]), abs(p[1])) <= 24 and -12 <= p[2] <= -2


class VoxelMap:
    """One-metre NED cells. Unobserved cells and a shell around each hit are off limits."""

    def __init__(self):
        self.free = set()
        self.occupied = set()
        self.blocked = set()

    def scan(self, position, rays, ranges):
        distances = np.asarray(ranges, float)
        if (distances.shape != (len(rays),) or np.any((distances < 0) | (distances > RANGE))
                or not np.isfinite(position).all() or not np.isfinite(rays).all()):
            raise ValueError("invalid scan")
        hits = np.isfinite(distances)
        ends = position + rays[hits] * distances[hits, None]
        seen = set(map(tuple, np.rint(ends).astype(int).tolist()))
        new = seen - self.occupied
        if new:
            self.occupied.update(new)
            shell = np.asarray(list(new))[:, None] + MARGIN
            self.blocked.update(map(tuple, shell.reshape(-1, 3).tolist()))
        steps = np.arange(.0, RANGE, .4)
        i, j = np.where(steps < np.nan_to_num(distances, nan=RANGE)[:, None])
        clear = np.rint(position + steps[j, None] * rays[i]).astype(int)
        self.free.update(map(tuple, clear.tolist()))
        self.free.difference_update(self.blocked)

    def route(self, start, goal):
        """Shortest known path, else the reachable frontier closest to the goal."""
        if not inside(start) or not inside(goal) or start not in self.free:
            return []
        parent = {start: None}
        queue = deque([start])
        best, score = None, float("inf")
        while queue:
            p = queue.popleft()
            if p == goal:
                best = p
                break
            for dx, dy, dz in NEIGHBOURS:
                q = p[0] + dx, p[1] + dy, p[2] + dz
                if q in parent or not inside(q) or q in self.blocked:
                    continue
                if q in self.free:
                    parent[q] = p
                    queue.append(q)
                elif p != start:
                    distance = sum((a - b)**2 for a, b in zip(p, goal))
                    if distance < score:
                        best, score = p, distance
        path = []
        while best is not None:
            path.append(best)
            best = parent[best]
        return path[::-1]


def fly(config, goal=(18, 0, -3), seed=1, output=None):
    if not inside(goal):
        raise ValueError("goal outside survey volume")
    world = kestrel_py().World(config, seed, [(0., 0.)], visual_odometry=True)
    grid = VoxelMap()
    trace = []
    status = "timeout"
    for _ in range(200):
        s = world.sample()[0]
        p = np.asarray(s["p"])
        trace.append(p)
        if world.collision:
            break
        if np.linalg.norm(goal - p) < .55:
            status = "estimated_arrival"
            break
        if world.time < 3.:
            overhead, _ = world.scan(0, [(0., 0., -1.)], 5., (0., 0., -.1))
            if np.isfinite(overhead[0]) and overhead[0] < 4. + p[2]:
                status = "blocked"
                break
            delta = np.array([0., 0., -3.]) - p
        else:
            w, x, y, z = s["attitude"]
            skew = np.array([[0., -z, y], [z, 0., -x], [-y, x, 0.]])
            rotation = np.eye(3) + 2 * (w * skew + skew @ skew)
            ranges, _ = world.scan(0, BEAMS, RANGE)
            grid.scan(p, BEAMS @ rotation.T, ranges)
            path = grid.route(cell(p), goal)
            if not path:
                status = "blocked"
                break
            target = path[min(1, len(path) - 1)]
            if len(path) > 2 and np.array_equal(np.subtract(path[2], target), np.subtract(target, path[0])):
                target = path[2]
            delta = target - p
        command = np.clip(1.4 * delta - .35 * np.array(s["v"]), -2., 2.)
        world.step([command], ticks=40)
    if world.collision:
        status = "collision"
    if output:
        np.savez_compressed(output, path=trace, occupied=sorted(grid.occupied), free=sorted(grid.free))
    error = np.linalg.norm(goal - np.asarray(world.sample()[0]["truth"]))
    return {"status": status, "time": world.time, "occupied": len(grid.occupied), "free": len(grid.free),
            "contact": world.collision, "goal_error_m": float(error), "success": status == "estimated_arrival" and bool(error <= 1.)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", type=Path)
    parser.add_argument("--goal", type=int, nargs=3, default=(18, 0, -3))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    print(json.dumps(fly(args.scenario.read_text(), tuple(args.goal), output=args.output)))
