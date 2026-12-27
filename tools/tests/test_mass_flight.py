"""Many drones at once (kestrel_tools.mass_flight): the same flight as the full simulator, and a learner that runs."""
from pathlib import Path

import numpy as np
import pytest

wp = pytest.importorskip("warp")
from kestrel_tools import mass_flight as mass  # noqa: E402

DEVICES = ["cpu"] + ["cuda:0"] * wp.is_cuda_available()


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("aircraft", [None, "survey_quad", "crazyflie_2x"])
def test_it_flies_as_the_full_simulator_does(aircraft, device):
    native = pytest.importorskip("kestrel_py")
    lines = (Path(__file__).parents[2] / "models" / f"{aircraft}.cfg").read_text(encoding="utf-8") if aircraft else "rotor_model = 1\n"
    world = native.World("wind_speed = 0\nwind_gust = 0\nrotor_aero = 0\nground_effect = 0\n" + lines, 1, [(0, 0)])
    many = mass.MassFlight(3, aircraft, device)
    rng, hover, flew = np.random.default_rng(3), 1 / many.aircraft["thrust_to_weight"], False
    for k in range(100):  # off the pad, tumbling a little more all the time, for 2 s
        power = np.clip((1.25 if k < 25 else 1.0) * hover * rng.uniform(0.98, 1.02, 4), 0, 1)
        one = world.step([power.tolist()], ticks=4, motors=True)[0]
        many.step(np.tile(power, (3, 1)).astype(np.float32), 4)
        for i in (0, 2):
            np.testing.assert_allclose(many.place.numpy()[i], one["truth"], atol=2e-3)
            np.testing.assert_allclose(many.velocity.numpy()[i], one["velocity"], atol=4e-3)
            turn = many.attitude.numpy()[i][[3, 0, 1, 2]]
            np.testing.assert_allclose(turn * np.sign(turn @ one["quaternion"]), one["quaternion"], atol=5e-4)
        flew |= not one["ground"]
    assert flew


def test_every_drone_can_be_a_little_different():
    same, varied = mass.MassFlight(200, device="cpu"), mass.MassFlight(200, device="cpu", spread=0.2, wind=5.0, seed=4)
    power = np.full((200, 4), 0.6, np.float32)
    for each in (same, varied):
        each.step(power, 200)
    assert np.ptp(same.place.numpy(), axis=0).max() == 0
    assert np.ptp(varied.place.numpy()[:, 2]) > 1 and np.ptp(varied.place.numpy()[:, 0]) > 0.3
    rows = varied.craft.numpy()
    assert 1.2 <= rows["mass"].min() < 1.3 and 1.7 < rows["mass"].max() <= 1.8 and np.hypot(*rows["wind"].T[:2]).max() <= 5
    again = mass.MassFlight(200, device="cpu", spread=0.2, wind=5.0, seed=4)
    again.step(power, 200)
    np.testing.assert_array_equal(again.place.numpy(), varied.place.numpy())
    crazyflie = mass.profile("crazyflie_2x")
    assert mass.profile(crazyflie) == crazyflie  # as a saved pilot carries it: numbers, never a path or a scenario line
    sneaky = {**crazyflie, "mass_kg": "1\nprofile = //elsewhere/x"}, {**crazyflie, "arm_m": float("nan")}, {**crazyflie, "inertia": [1.0]}
    for bad in (dict(count=0), dict(count=2, spread=1.0), dict(count=2, aircraft="no such aircraft"), *(dict(count=2, aircraft=s) for s in sneaky)):
        with pytest.raises((ValueError, FileNotFoundError)):
            mass.MassFlight(**{"device": "cpu", **bad})
    with pytest.raises(ValueError):
        same.step(np.zeros((200, 3), np.float32))


def test_a_drone_that_crashes_or_runs_out_of_time_starts_again():
    world = mass.Goals(300, device="cpu", seed=2)
    world.age.zero_()
    ends = crashes = 0
    for k in range(mass.EPISODE + 1):
        world.act(np.full((300, 4), 0.45, np.float32))  # not enough to stay up
        over, crashed = world.over.numpy(), world.crashed.numpy()
        assert np.all(over >= crashed) and np.isfinite(world.seen.numpy()).all() and np.isfinite(world.reward.numpy()).all()
        ends, crashes = ends + over.sum(), crashes + crashed.sum()
        assert np.all(world.age.numpy()[over > 0] == 0)
    assert crashes > 200 and ends >= crashes
    assert (world.reward.numpy()[world.crashed.numpy() > 0] == -2).all()


def test_the_learner_runs_and_its_pilot_flies_the_full_simulator(tmp_path):
    torch = pytest.importorskip("torch")
    pytest.importorskip("kestrel_py")
    said = []
    pilot = mass.train(count=64, rounds=2, device="cpu", log=said.append)
    miss, crashed = mass.score(pilot, count=64, device="cpu")
    assert len(miss) == round(64 * (1 - crashed))
    legs = mass.check(pilot, flights=1)
    assert legs.shape == (3, 2)
    saved = {"aircraft": mass.profile("crazyflie_2x"), "weights": pilot.state_dict()}
    torch.save(saved, tmp_path / "pilot.pt")
    assert mass.load(tmp_path / "pilot.pt")[1]["mass_kg"] == 0.0328
    for aircraft in ("crazyflie_2x", "//elsewhere/share/x.cfg", None, ["a"]):  # a saved pilot never names a file to read
        torch.save({**saved, "aircraft": aircraft}, tmp_path / "bad.pt")
        with pytest.raises(ValueError):
            mass.load(tmp_path / "bad.pt")
