import numpy as np
import pytest

from kestrel_tools import envelope


@pytest.fixture
def plane():
    try:
        return envelope.trainer()
    except ImportError:
        pytest.skip("requires kestrel_py")


def test_trim_glide_and_linearization(plane):
    x, u = envelope.trim(plane, 20, 100)
    A, B = envelope.linearize(plane, x, u)
    assert A.shape == (12, 12) and B.shape == (12, 4)
    plane.advance(u, 5)
    assert np.allclose(plane.state()[1:], x[1:], atol=1e-5)
    delta = np.arange(12) * 1e-6
    control = np.array([1,1,1,1,0,0,0]) * 1e-5
    plane.reset(x+delta)
    movement = np.asarray(plane.derivative(u+control))
    plane.reset(x)
    assert np.allclose(movement-plane.derivative(u), A@delta+B@control[:4], atol=1e-6)
    u[0] = 0
    plane.advance(u, 1)
    assert plane.state()[3] < 20 and plane.state()[2] > -100
    with pytest.raises(RuntimeError):
        envelope.trim(plane, 4, 100)


def test_level_bank_and_glide(plane):
    results = list(envelope.maneuvers())
    assert all(row["assist_n"] == 0 for row in results)
    end = {row["maneuver"]: row for row in results}
    assert end["level"]["altitude_m"] == pytest.approx(100, abs=.001)
    assert 12 < end["bank"]["roll_deg"] < 18
    assert end["glide"]["mechanical_j"] < results[0]["mechanical_j"]
    assert end["glide"]["altitude_m"] < 99


def test_envelope_and_runway(plane):
    transfer = list(envelope.transition())
    assert transfer[0][-1] > 75 and transfer[-1][-1] < 1
    assert transfer[-1][2] > 20 and min(x[1] for x in transfer) > 59
    dry = envelope.runway()
    wet = envelope.runway(.2)
    assert dry["takeoff_m"] > 0 and wet["rollout_m"] > dry["rollout_m"] > 0
    assert envelope.performance(20, 100, 2)["endurance_min"] < envelope.performance(20, 100)["endurance_min"]
    assert envelope.performance(20, 100)["residual"] < 1e-6
