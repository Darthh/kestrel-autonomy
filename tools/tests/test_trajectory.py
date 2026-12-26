import numpy as np
import pytest

from kestrel_tools import metrics, runner


def path(scale=1.):
    t = np.arange(31.)
    x, y = np.minimum(t, 15.), np.maximum(t-15., 0.)
    zero, one = np.zeros_like(t), np.ones_like(t)
    # A quarter turn and a translation are invisible to rigid alignment, scale is not.
    columns = dict(t=t, px=x, py=y, pz=zero, ex=-scale*y+5, ey=scale*x-2, ez=zero,
                   qw=one, qx=zero, qy=zero, qz=zero, eqw=one/np.sqrt(2),
                   eqx=zero, eqy=zero, eqz=one/np.sqrt(2))
    return runner.Run("test", 1, {}, columns, [], {})


def test_rigid_alignment_and_body_frame_segment_errors():
    scores = metrics.trajectory(path(), (5, 50))
    assert scores["raw_rmse_m"] > 5
    assert scores["ate_rmse_m"] < 1e-10
    segment = scores["rpe"]["5"]
    assert segment["count"] == 26 and segment["translation_rmse_m"] < 1e-10
    assert segment["rotation_rmse_deg"] < 1e-5
    assert scores["rpe"]["50"]["translation_rmse_m"] is None
    scaled = metrics.trajectory(path(1.2), (5,))
    assert scaled["ate_rmse_m"] > 1
    assert .9 < scaled["rpe"]["5"]["translation_rmse_m"] <= 1.01


def test_trajectory_rejects_missing_orientation_and_invalid_times():
    run = path()
    run.telemetry["t"][1] = 0
    with pytest.raises(ValueError):
        metrics.trajectory(run)
    run = path()
    run.telemetry["eqw"][:] = 0
    run.telemetry["eqz"][:] = 0
    with pytest.raises(ValueError):
        metrics.trajectory(run)
