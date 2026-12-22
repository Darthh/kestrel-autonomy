from pathlib import Path

import numpy as np
import pytest
from kestrel_tools.voxel import VoxelMap, fly, kestrel_py


def test_ray_stops_at_hit_and_keeps_clearance():
    grid = VoxelMap()
    grid.scan(np.array([0., 0., -3.]), np.array([[1., 0., 0.], [0., 1., 0.]]), [4., np.nan])
    assert (4, 0, -3) in grid.occupied and (0, 6, -3) in grid.free
    assert (3, 0, -3) not in grid.free and (6, 0, -3) not in grid.free
    assert grid.free.isdisjoint(grid.blocked)


def test_frontier_and_replan_in_three_dimensions():
    grid = VoxelMap()
    start, goal = (0, 0, -3), (6, 0, -3)
    grid.free.update((x, 0, -3) for x in range(4))
    assert grid.route(start, goal)[-1] == (3, 0, -3)
    grid.free.update((x, 0, z) for x in range(7) for z in range(-6, -2))
    grid.scan(np.array(start), np.array([[1., 0., 0.]]), [3.])
    route = grid.route(start, goal)
    assert route[-1] == goal and (3, 0, -5) in route
    assert set(route) <= grid.free
    assert grid.route((3, 0, -3), goal) == []


def test_denied_flight_and_obstructed_takeoff(tmp_path):
    try:
        kestrel_py()
    except ImportError:
        pytest.skip("requires kestrel_py")
    config = (Path(__file__).parents[2] / "experiments/voxel.cfg").read_text()
    result = fly(config, output=tmp_path / "flight.npz")
    assert result["success"] and not result["contact"]
    with np.load(tmp_path / "flight.npz") as record:
        assert record["path"][:, 2].min() < -5
        assert len(record["occupied"]) > 0
    assert fly("scene_boxes=-2 -2 -3 2 2 -2")["status"] == "blocked"
