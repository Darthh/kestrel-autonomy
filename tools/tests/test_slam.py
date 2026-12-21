import numpy as np
import pytest
from kestrel_tools.slam import StereoMap, StereoSurvey, fly, kestrel_py


def test_loop_corrects_drift_without_velocity_jump():
    camera = StereoSurvey()
    camera.tracker = tracker = StereoMap(camera)
    for i in range(21):
        camera(i * .1, (i * .4, 0, -10), (1, 0, 0, 0), 1)
    assert not tracker.closures
    tracker.pose[1, 3] += 1.
    before = tracker.keys[2][0].copy()
    for i in range(21, 41):
        velocity = camera(i * .1, ((40 - i) * .4, 0, -10), (1, 0, 0, 0), 1)
        assert abs(velocity[1]) < .5
    assert tracker.closures and np.linalg.norm(tracker.pose[:3, 3]) < .2
    assert not np.allclose(before, tracker.keys[2][0])
    assert np.allclose(tracker.keys[0][0], np.eye(4))
    assert np.isfinite(tracker.landmarks()).all()


def test_recovery_needs_a_verified_place():
    camera = StereoSurvey()
    camera.tracker = tracker = StereoMap(camera)
    pose = (0, 0, -10), (1, 0, 0, 0)
    camera(0., *pose, 1.)
    camera(.1, *pose, 0.)
    assert tracker.pose is None
    unknown, _ = StereoSurvey(seed=42).render(*pose)
    tracker.observe(.5, *unknown)
    assert tracker.pose is None and not tracker.fixed
    assert camera(1., *pose, 1.) is None
    assert tracker.recoveries == 1 and np.linalg.norm(tracker.pose[:3, 3]) < .05


def test_relocalize_with_changed_gain_and_focal_length(tmp_path):
    camera = StereoSurvey()
    camera.tracker = first = StereoMap(camera)
    pose = (0, 0, -10), (1, 0, 0, 0)
    camera(0., *pose, 1.)
    anchor = np.eye(4)
    anchor[:3, 3] = [14., -6., -10.]
    path = tmp_path / "survey.npz"
    first.save(path, anchor)
    second = StereoSurvey(focal=225.)
    second.tracker = revisit = StereoMap(second)
    assert np.array_equal(revisit.load(path), anchor)
    second.texture = (second.texture * .74).astype(np.uint8)
    second(0., *pose, 1.)
    assert revisit.recoveries == 1 and revisit.fixed
    assert np.linalg.norm(revisit.pose[:3, 3]) < .5
    anchor[0, 0] = -1
    first.save(path, anchor)
    with pytest.raises(ValueError):
        StereoMap(camera).load(path)


def test_filter_gate_and_camera_flight():
    try:
        sim = kestrel_py()
    except ImportError:
        pytest.skip("optional pybind11 module")
    flight = sim.Flight("", 1)
    assert not flight.visual_fix(5000., 0., 2.)
    with pytest.raises(ValueError):
        flight.visual_fix(float("nan"), 0., 1.)
    assert fly("altitude=10\n", 4.)["keyframes"] > 1
