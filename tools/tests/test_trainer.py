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


def test_x8_trim_and_power_off_glide(plane):
    x8 = envelope.trainer(profile="skywalker_x8")
    assert x8.mass_kg == 3.73
    # Published clean trim and an independent power observation, Tables 13 and 14.
    state, controls = envelope.trim(x8, 18., 100.)
    loads = x8.loads(controls)
    assert np.degrees(loads["alpha"]) == pytest.approx(1.26, abs=.05)
    assert -15*controls[2] == pytest.approx(-.14, abs=.06)
    assert loads["prop_rad_s"] == pytest.approx(508., abs=6.)
    assert loads["thrust_n"] == pytest.approx(6.3, abs=.12)
    assert 18*loads["drag_n"] == pytest.approx(113.9, rel=.03)
    assert np.linalg.norm(x8.derivative(controls)[3:]) < 1e-6
    _, B = envelope.linearize(x8, state, controls)
    assert np.all(B[:, 3] == 0) and B[9, 1] > 0 and B[10, 2] > 0
    x8.advance(controls, 1.)
    np.testing.assert_allclose(x8.state()[1:], state[1:], atol=1e-5)

    state, controls = envelope.glide_trim(x8, 18., 100.)
    loads = x8.loads(controls)
    assert controls[0] == loads["thrust_n"] == 0
    assert 5 < state[3]/state[5] < 7
    power_lost = x8.mass_kg * 9.80665 * state[5]
    assert power_lost == pytest.approx(18 * loads["drag_n"], rel=.01)
    assert np.linalg.norm(x8.derivative(controls)[3:]) < 1e-6
    with pytest.raises(RuntimeError):
        envelope.trim(x8, 5., 100.)


def test_x8_profile_validation_and_transfer(plane):
    with pytest.raises(ValueError, match="profile"):
        envelope.trainer(profile="unknown")
    with pytest.raises(ValueError, match="lift_slope"):
        envelope.trainer(profile="skywalker_x8", lift_slope=6.)
    rows = np.asarray(list(envelope.transition(profile="skywalker_x8")))
    assert rows[0, -1] == pytest.approx(3.73*9.80665, rel=.01)
    assert np.isfinite(rows).all() and rows[-1, -1] < 1.
    assert 17.5 < rows[-1, 2] < 18.5 and np.max(np.abs(rows[:, 1] - 60)) < 1.
    assert rows[-1, 3] == pytest.approx(3.73*9.80665, rel=.05)
