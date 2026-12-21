from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("mitsuba")
from kestrel_tools.render import RenderedSurvey, fly, kestrel_py

POSE = (0., 0., -9.)
LEVEL = (1., 0., 0., 0.)
BOX = [-1., -1., -3., 1., 1., 0.]


def test_occlusion_and_stereo_motion(tmp_path):
    camera = RenderedSurvey([BOX], output=tmp_path)
    assert camera(0., POSE, LEVEL, 1.) is None
    with np.load(tmp_path / "0000000.npz") as frame:
        assert frame["depth_m"][60, 80] == pytest.approx(6., abs=.06)
        assert frame["depth_m"][15, 15] == pytest.approx(9., abs=.06)
        assert not np.array_equal(frame["left"], frame["right"])
    assert (tmp_path / "0000000.png").is_file()
    v = camera(.05, (.1, 0., -9.), LEVEL, 1.)
    assert v is not None and v[0] == pytest.approx(2., abs=.8)
    assert len(camera.errors) == 1


def test_lighting_changes_observed_images_and_tracking():
    day, dusk, night = [RenderedSurvey([BOX], light=value) for value in ("noon", "sunset", "night")]
    for camera in (day, dusk, night):
        camera(0., POSE, LEVEL, 1.)
    assert day.rgb.mean() > dusk.rgb.mean() > night.rgb.mean()
    assert night(.05, (.1, 0., -9.), LEVEL, 1.) is None


def test_external_scene(tmp_path):
    scene = tmp_path / "wall.xml"
    scene.write_text('<scene version="3.0.0"><shape type="sphere">'
                     '<point name="center" x="0" y="0" z="-4"/>'
                     '<float name="radius" value="2"/></shape></scene>')
    camera = RenderedSurvey(scene=scene)
    _, depth = camera.render(POSE, LEVEL)
    assert depth[60, 80] == pytest.approx(3., abs=.05)
    assert np.isnan(depth[0, 0])


def test_flight_runs_on_pixels():
    try:
        kestrel_py()
    except ImportError:
        pytest.skip("requires kestrel_py")
    result = fly(Path(__file__).parents[2] / "experiments/yard.cfg", 3.5, spp=4)
    assert result["frames"] == 70 and result["velocities"] > 0
    assert np.isfinite(result["velocity_rmse_mps"])
    assert 0 < result["vio_updates"] <= result["velocities"]
    assert np.isfinite(result["vio_relative_rmse_m"])


def test_no_features_no_visual_update():
    camera = RenderedSurvey(water=True)
    camera(0., POSE, LEVEL, 1.)
    assert camera(.05, (.1, 0., -9.), LEVEL, 1.) is None
    camera = RenderedSurvey(shutter_ms=40.)
    camera(0., POSE, LEVEL, 1.)
    camera(.05, (.25, 0., -9.), LEVEL, 1.)
    assert np.isfinite(camera.rgb).all()
    with pytest.raises(ValueError):
        RenderedSurvey(shutter_ms=60.)
