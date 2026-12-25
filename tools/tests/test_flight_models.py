"""Sensor, weather and held-out parameter tests for the optional models."""
import numpy as np
import pytest

from kestrel_tools import profiles, runner


def test_first_order_identification_on_separate_recordings(tmp_path):
    for i in (1, 2):
        dt = np.where(np.arange(100) % 3, .01, .02)  # a log is rarely sampled evenly
        t = np.cumsum(dt) - dt[0]
        cmd = 4 + np.sin(i * t * 6)
        force = [4.]
        for x, held in zip(cmd, dt[1:]):
            force.append(x + (force[-1] - x) * np.exp(-held / .06))
        np.savetxt(tmp_path / str(i), np.column_stack([t, cmd, force, t, -.27*t]), delimiter=",",
                   header="t_s,command_n,thrust_n,speed_mps,drag_mps2", comments="")
    result = profiles.calibrate(tmp_path / "1", tmp_path / "2")
    assert result["motor_tau"] == pytest.approx(.06)
    assert result["drag_k"] == pytest.approx(.27)
    for key, value in result["held_out"].items():
        assert value < result["generic"][key]
    with pytest.raises(ValueError):
        profiles.calibrate(tmp_path / "1", tmp_path / "1")


def test_recorded_weather(tmp_path):
    log = tmp_path / "weather.csv"
    log.write_text("t_s,wind_mps,from_deg,temp_c,pressure_pa,visibility_m,rain_mm_h\n"
                   "50,3,20,15,101325,1000,1\n75,6,35,15,101325,1000,1\n")
    assert "wind_changes = 6 35@25" in profiles.weather(log)


def test_blank_surface_and_opt_in(tmp_path):
    blank = ("map_featureless=0 0 2000",)
    a = runner.run("flow_survey", 1, tmp_path / "default")
    b = runner.run("flow_survey", 1, tmp_path / "blank", blank)
    c = runner.run("flow_survey", 1, tmp_path / "scene", blank + ("scene_vision=1",))
    assert np.array_equal(a.col("px"), b.col("px"))
    assert c.summary["outcome"] == "rth:nav_degraded"
    assert any(e["kind"] == "texture_lost" for e in c.events)


def test_stereo_motion_and_texture_dropout(tmp_path):
    pytest.importorskip("cv2")
    from kestrel_tools.camera import StereoSurvey
    cam = StereoSurvey(output=tmp_path, distortion=.02, blur=.05)
    q = (1, 0, 0, 0)
    assert cam(0, (0, 0, -10), q, 1) is None
    v = cam(.1, (.2, 0, -10), q, 1)
    assert v is not None
    assert v[0] == pytest.approx(2, abs=.5)
    assert cam(.2, (.4, 0, -10), q, 0) is None
    assert np.allclose(np.load(tmp_path / "0000001.npz")["depth_m"], 10)


def test_live_camera_receives_frames():
    pytest.importorskip("cv2")
    from kestrel_tools.camera import StereoSurvey
    from kestrel_tools.contingency import kestrel_py
    try:
        sim = kestrel_py()
    except ImportError:
        pytest.skip("optional pybind11 module")
    flight = sim.Flight("altitude=10\nscene_vision=1\n", 3)
    camera = StereoSurvey(size=(160, 120), focal=128)
    flight.set_camera(camera)
    flight.advance(4)
    assert camera.frames == 80
    assert camera.accepted > 0
