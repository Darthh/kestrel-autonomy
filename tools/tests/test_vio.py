import numpy as np
import pytest
from kestrel_tools.camera import StereoSurvey
from kestrel_tools.contingency import kestrel_py


def test_prediction_is_in_previous_to_current_camera_coordinates():
    camera = StereoSurvey()
    camera.predict_pose(0., {"p": (0., 0., 0.), "q": (1., 0., 0., 0.)})
    camera.predict_pose(.05, {"p": (1., 0., 0.), "q": (1., 0., 0., 0.)})
    assert np.allclose(camera.tracker.motion_prior[:3, 3], [-1., 0., 0.])
    camera.predict_pose(1., {"p": (2., 0., 0.), "q": (1., 0., 0., 0.)})
    assert camera.tracker.motion_prior is None


def test_vio_propagates_on_imu_alone_then_accepts_stereo():
    try:
        sim = kestrel_py()
    except ImportError:
        pytest.skip("requires kestrel_py")
    flight = sim.Flight("gps_outages=0-100\naltitude=10\n", 1)
    camera = StereoSurvey()
    texture = camera.texture.copy()
    camera.texture.fill(128)
    flight.set_vio(camera)
    flight.advance(2)
    inertial = flight.vio_state()
    assert inertial["p"][2] < -1 and inertial["updates"] == 0
    camera.texture = texture
    flight.advance(2)
    assert 0 < flight.vio_state()["updates"] <= camera.accepted
    with pytest.raises(ValueError):
        flight.set_vio(camera)
