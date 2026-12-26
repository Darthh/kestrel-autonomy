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


def test_world_motor_failure_clock(native):
    commands = [[.62]*4]
    healthy, failed = [native.World(CALM + "rotor_model=1\n" + extra, 42, [(0, 0)])
                       for extra in ("", "motor_failures=1@.501")]
    # The actuator change is applied at the first step starting at or after .501 s.
    assert failed.step(commands, 101, True) == healthy.step(commands, 101, True)
    assert failed.events == []
    assert failed.step(commands, 40, True)[0]["truth"] != healthy.step(commands, 40, True)[0]["truth"]
    assert failed.events == [dict(key="motor_failures", requested_s=.501, applied_s=.505,
                                  active=True, rotor=1)]


def test_world_sensor_fault_windows(native):
    config = ("gyro_stuck=.4-.8\ngyro_stuck_axis=1\nbaro_frozen=.4-.8\nmag_outages=.4-.8\n"
              "gps_outages=.4-.8\n")
    world = native.World(CALM + config, 42, [(0, 0)])
    samples = [world.step([[.58]*4], motors=True)[0] for _ in range(161)]
    # Aids use sample times [.4,.8). Gyro samples describe intervals starting in [.4,.8).
    for key in ("gps_valid", "mag_valid"):
        assert samples[78][key] and samples[159][key]
        assert not any(s[key] for s in samples[79:159])
    assert samples[78]["gps"] == samples[158]["gps"] != samples[159]["gps"]
    assert len({s["baro"] for s in samples[79:159]}) == 1
    assert samples[158]["baro"] != samples[159]["baro"]
    assert len({s["gyro"][1] for s in samples[80:160]}) == 1
    assert samples[79]["gyro"][1] != samples[80]["gyro"][1] != samples[160]["gyro"][1]
    assert samples[80]["gyro"][0] != samples[81]["gyro"][0]
    for key in ("gyro_stuck", "baro_frozen", "mag_outages", "gps_outages"):
        assert [(e["requested_s"], e["applied_s"], e["active"]) for e in world.events if e["key"] == key] == [
            (.4, .4, True), (.8, .8, False)]


def test_world_sensor_offsets_and_isolation(native):
    config = ("gyro_offsets=.1-.6\ngyro_offset=.2\nbaro_biases=.1-.6\nbaro_bias=2\n"
              "mag_disturbances=.1-.6\nmag_disturbance=.15\ngps_glitches=.1-.6\ngps_glitch_offset=8\n"
              "gps_spoofs=.1-.6\ngps_spoof_rate=2\n")
    world, nominal = [native.World(CALM + extra, 42, [(0, 0)]) for extra in (config, "")]
    a, b = [w.step([[.58]*4], 80, True)[0] for w in (world, nominal)]
    assert a["truth"] == b["truth"]
    assert a["gyro"][2] - b["gyro"][2] == pytest.approx(.2)
    assert a["baro"] - b["baro"] == pytest.approx(2)
    assert a["mag_yaw"] - b["mag_yaw"] == pytest.approx(.15)
    np.testing.assert_allclose(np.subtract(a["gps"], b["gps"]), [8, .6, 0])


@pytest.mark.parametrize("setting", [
    "link_losses=1-2", "vo_outages=1-2", "agent_failures=0@1", "sat_faults=1-2",
    "airspeed_faults=1-2", "gps_jammers=0 0 5", "comm_drop=.2", "nav_channels=2",
    "adsb_drop=.2", "sat_fault_rate=1", "airspeed_fault_scale=.3",
])
def test_world_rejects_unsupported_faults(native, setting):
    key = setting.split("=")[0]
    with pytest.raises(ValueError, match=f"World.*{key}"):
        native.World(CALM + setting, 1, [(0, 0)])


def test_world_sampling_clock_and_independent_noise(native):
    # Neither enabling delayed VO nor dropping a GPS fix should change the
    # forcing on an open-loop vehicle, even with gusts and a non-default clock.
    world = native.World("gps_outages=.15-.25\nvo_outages=.11-.16", 42, [(0, 0)], 250, True)
    reference = native.World("link_losses=none", 42, [(0, 0)], 250)
    for _ in range(10):
        state, baseline = [w.step([[.63]*4], 25, True)[0] for w in (world, reference)]
        for key in ("wind", "truth", "velocity", "gyro", "accel", "baro", "mag_yaw"):
            assert state[key] == baseline[key]
    assert [(e["key"], e["applied_s"], e["active"]) for e in world.events] == [
        ("vo_outages", .152, True), ("gps_outages", .2, True),
        ("vo_outages", .2, False), ("gps_outages", .4, False)]


@pytest.mark.parametrize("hz,override", [(200, None), (250, None), (1000, None), (1000, .08)])
def test_world_rotors_noise_density(native, hz, override):
    config = CALM + "imu_profile=rotors\n" + (f"accel_noise={override}" if override else "")
    world = native.World(config, 42, [(0, 0)], hz)
    samples = [world.step([[0.]*4], motors=True)[0] for _ in range(2000)]
    # Differencing removes the turn-on bias while preserving independent white noise.
    for key, scale in (("accel", override or .004*np.sqrt(hz)), ("gyro", np.deg2rad(70/3600)*np.sqrt(hz))):
        sigma = np.diff([s[key] for s in samples], axis=0).std()/np.sqrt(2)
        assert sigma == pytest.approx(scale, rel=.06)


def test_world_imu_noise_scale_is_filter_only(native):
    worlds = [native.World(CALM + f"imu_profile=mems\nimu_noise_scale={scale}", 42, [(0, 0)]) for scale in (1, 16)]
    a, b = [w.step([[.58]*4], 200, True)[0] for w in worlds]
    for key in ("truth", "accel", "gyro", "velocity"):
        assert a[key] == b[key]
    assert a["p"] != b["p"]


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
