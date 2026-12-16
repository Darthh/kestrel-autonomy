import numpy as np
import pytest

from kestrel_tools.contingency import kestrel_py
from kestrel_tools.flight_env import FlightEnv, SPEED, TASKS, vector_env
from kestrel_tools.geometry import buildings, depth_camera, point_cloud

CALM = "wind_speed=0\nwind_gust=0\ngps_sigma_h=0.25\ngps_sigma_v=0.4\n"
WALL = "scene_boxes=4 -1 -8 4.1 1 0\n"


@pytest.fixture
def native():
    try:
        return kestrel_py()
    except ImportError:
        pytest.skip("requires kestrel_py")


def test_scene_import():
    ring = [[0, .0001], [.0001, .0001], [.0001, .0002], [0, .0001]]
    data = {"type": "FeatureCollection", "features": [
        {"geometry": {"type": "Polygon", "coordinates": [ring]}, "properties": {"height": 12}}]}
    values = [float(v) for v in buildings(data, (0., 0.)).split("=")[1].split()]
    np.testing.assert_allclose(values, [11.119, 0, -12, 22.239, 11.119, 0], atol=.001)
    with pytest.raises(ValueError):
        buildings(data, (10., 10.))
    ring.pop()
    with pytest.raises(ValueError):
        buildings(data, (0., 0.))


def test_matching_sensors_and_contact(native):
    w = native.World(CALM + WALL, 2, [(0, 0)])
    cloud, ids = point_cloud(w, channels=3, columns=8, elevation=(-15., 15.))
    depth, labels = depth_camera(w)
    assert ids[1, 0] == labels[30, 40] == 1
    assert depth[30, 40] == cloud[1, 0, 0] == 4
    assert 0 in ids and -1 in labels and np.isnan(cloud[1, 4]).all()
    for _ in range(4):
        w.step([[4, 0, -1]], ticks=200)
        if w.collision:
            break
    assert "object 1" in w.collision
    with pytest.raises(RuntimeError):
        w.step([[0, 0, 0]])


def test_direct_and_batched_trajectory_agree(native):
    direct = native.World(CALM, 11, [(0, 0)])
    fleet = native.World(CALM, 11, [(0, 0), (15, 3)])
    for u in ([[0, 0, -1]], [[5, 0, -1]], [[1, 0, 0]], [[0, 0, 0]]):
        for _ in range(20):
            one = direct.step(u)[0]
        first = fleet.step(u + [[0, 1, -2]], ticks=20)[0]
        for key in ("time_s", "p", "v", "gyro", "truth", "charge"):
            assert first[key] == one[key]


def test_atomic_actions_and_pair_collision(native):
    w = native.World(CALM + "gps_outages=0.1-0.5\n", 5, [(-2, 0), (2, 0)])
    for commands in ([[1, 1, 0]], [[0]*3, [0, np.nan, 0]], [[0]*3, [0, 0, 21]]):
        with pytest.raises(ValueError):
            w.step(commands)
        assert w.time == 0
    commands = [[3, 0, -1], [-3, 0, -1]]
    s = w.step(commands, ticks=40)
    assert w.time == .2 and not any(b["gps_valid"] for b in s)
    assert s[0]["gyro"] != s[1]["gyro"]
    assert all(b["saturated"] and b["time_s"] == w.time for b in s)
    for _ in range(3):
        w.step(commands, ticks=200)
        if w.collision:
            break
    assert "collided" in w.collision
    with pytest.raises(ValueError):
        native.World(WALL, 1, [(4, 0)])


@pytest.mark.parametrize("task", TASKS)
def test_exercises_with_feedback(native, task):
    env = FlightEnv(task, agents=2, config=CALM)
    obs, _ = env.reset(seed=2)
    for _ in range(600):
        assert env.observation_space.contains(obs)
        action = np.clip((.72*obs[:, :3] - .15*obs[:, 3:6])/SPEED, -1, 1)
        if task in ("landing", "survey"):
            action[obs[:, -1] > (.8 if task == "survey" else .4), 2] = .32
        obs, reward, term, trunc, info = env.step(action)
        assert np.isfinite(reward)
        if term or trunc:
            break
    assert info["success"] and info["completion"] == 1.


@pytest.mark.parametrize("parallel", [False, True])
def test_vector_rollouts(native, parallel):
    env = vector_env(2, parallel, controls="motors", horizon=1)
    try:
        obs, _ = env.reset(seed=42)
        assert obs.shape == (2, 1, 16)
        action = np.full((2, 1, 4), .65)
        obs, _, _, truncated, _ = env.step(action)
        assert truncated.all() and not np.array_equal(obs[0], obs[1])
        env.reset(seed=42)
        np.testing.assert_array_equal(obs, env.step(action)[0])
    finally:
        env.close()
