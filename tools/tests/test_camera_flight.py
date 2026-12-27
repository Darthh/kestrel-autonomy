"""Flights on camera frames: what reaches the filter, and the front end from Python."""
from pathlib import Path

import numpy as np
import pytest

kestrel_py = pytest.importorskip("kestrel_py")
from kestrel_tools import atlas, camera_flight, runner  # noqa: E402

EUROC = Path(__file__).resolve().parents[2] / "data" / "euroc" / "V1_02_medium"


def config(*overrides):
    atlas.decode("mission-bay")
    atlas.decode_camera("mission-bay")
    return runner.scenario_path("camera_flight").read_text(encoding="utf-8") + "\n" + "\n".join(overrides)


def test_the_velocity_model_never_reaches_the_drone():
    """However wrong the model of the camera's velocity, a flight on frames stays the same to the last bit."""
    flights = [kestrel_py.Flight(config(*extra), 3) for extra in ((), ("vo_sigma = 50",))]
    for flight in flights:
        flight.advance(14)
    assert flights[0].estimated_pose() == flights[1].estimated_pose()
    assert flights[0].truth() == flights[1].truth()
    view = flights[0].camera()
    assert view["velocities"] > 50 and view["frame"].shape == (240, 320)
    # What it did fly on was right.
    position, estimate = np.array(flights[0].truth()[0]), np.array(flights[0].estimated_pose()[0])
    assert np.linalg.norm(position - estimate) < 6


def test_the_model_does_steer_a_flight_without_frames():
    flights = [kestrel_py.Flight(config("camera_flight = 0", *extra), 3) for extra in ((), ("vo_sigma = 5",))]
    for flight in flights:
        flight.advance(14)
    assert flights[0].camera() is None
    assert flights[0].estimated_pose() != flights[1].estimated_pose()


def test_corners_follow_a_shift_and_give_a_velocity():
    from PIL import Image

    rng = np.random.default_rng(2)
    ground = np.asarray(Image.fromarray(rng.integers(0, 256, (80, 100), np.uint8)).resize((400, 320), Image.Resampling.BICUBIC))
    before, after = ground[40:280, 40:360], ground[44:284, 37:357]  # four pixels up, three to the right
    corners = kestrel_py.find_corners(before)
    found = kestrel_py.track_points(before, after, corners, corners)
    ok = found[:, 2] > 0
    assert ok.sum() > 80 and np.abs(np.median(found[ok, :2] - corners[ok], axis=0) - (3, -4)).max() < 0.05
    middle, height = np.array([159.5, 119.5]), 80.0
    points = np.column_stack([(corners[ok] - middle) / 160 * height, np.full(ok.sum(), height)])
    velocity, cov, inliers = kestrel_py.solve_velocity(points, (found[ok, :2] - middle) / 160, 0.1, np.eye(3), 1e-5, 160)
    assert np.allclose(velocity, (-3 * height / 160 / 0.1, 4 * height / 160 / 0.1, 0), atol=0.5)
    assert inliers > 80 and np.all(np.linalg.eigvalsh(cov) > 0)


def test_a_flight_on_frames_needs_a_map():
    with pytest.raises(Exception, match="camera_flight needs an atlas map_source"):
        kestrel_py.Flight("camera_flight = 1", 1)


@pytest.mark.skipif(not (EUROC / "cam0").is_dir(), reason="EuRoC images not fetched")
def test_the_same_code_measures_a_real_drone():
    result = camera_flight.euroc(EUROC)["kestrel"]
    assert result["velocities"] > 0.99 * result["frames"] and result["rms_norm"] < 0.07
