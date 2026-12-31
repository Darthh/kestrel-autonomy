"""The simulator comparison: the reference is right, and what is published is what the scorer gives."""
import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
if not (ROOT / "benchmarks/score.py").is_file():
    pytest.skip("needs the source tree", allow_module_level=True)
sys.path.insert(0, str(ROOT / "benchmarks"))
import flights  # noqa: E402
import score  # noqa: E402

PUBLISHED = json.loads(score.RESULTS.read_text(encoding="utf-8")) if score.RESULTS.is_file() else None


def test_the_reference_climbs_as_newton_says():
    plant, share = flights.Textbook(), 1.1
    for _ in range(500):
        state = plant.step(np.full(4, flights.HOVER * math.sqrt(share)))
    # Rotor speed closes on what was asked for with the motor's time constant: r(t) = b - (b - 1) exp(-t / tau).
    b, tau, t = math.sqrt(share), flights.TAU, 2.0
    fall = 1 - math.exp(-t / tau)
    speed = (b * b * t - 2 * b * (b - 1) * tau * fall + (b - 1)**2 * tau / 2 * (1 - math.exp(-2 * t / tau)) - t) * flights.G
    assert -state.v[2] == pytest.approx(speed, rel=1e-6)
    assert np.allclose(state.v[:2], 0) and np.allclose(state.w, 0)


def test_the_reference_is_fine_enough():
    ends = []
    for substeps in (2, 8):
        plant = flights.Textbook(wind=(0.0, 5.0))
        speeds = flights.HOVER * np.array([1.0, 1.001, 1.002, 1.0])
        for _ in range(125):
            state = plant.step(speeds, substeps)
        ends.append(np.concatenate(state))
    assert np.abs(ends[0] - ends[1]).max() < 1e-7


def test_a_flight_along_the_path_is_scored_by_hand():
    mission = json.loads(json.dumps(flights.MISSION))
    mission["survey"].update(waypoints=[[0, 0], [100, 0]], height_m=20.0)
    rows = [[t, 5.0 * t - 10, 1.0, -20.0, 0.1 * t] for t in range(30)]
    run = {"simulator": "x", "case": "survey", "columns": ["t", "n", "e", "d", "wh"], "rows": rows}
    got = score.score([run], mission)["survey"]["x"]
    # A metre to the side throughout. Only the samples at 2 s and 22 s are within 4 m of a corner.
    assert (got["rms_m"], got["max_m"], got["seconds"], got["top_m_s"]) == (1.0, 1.0, 20.0, 5.0)
    assert got["energy_wh"] == pytest.approx(2.0)


def test_the_path_starts_at_the_first_corner_and_not_on_the_way_to_it():
    mission = json.loads(json.dumps(flights.MISSION))
    mission["survey"].update(waypoints=[[0, 0], [100, 0]], height_m=20.0)
    joining = [[t / 10, 0.0, 6.0 - t / 2, -20.0] for t in range(12)]  # from the side: within 4 m long before it is on the path
    along = [[1.2 + t / 5, float(t), 0.0, -20.0] for t in range(101)]
    got = score.score([{"simulator": "x", "case": "survey", "columns": ["t", "n", "e", "d"], "rows": joining + along}], mission)["survey"]["x"]
    assert got["rms_m"] == got["max_m"] == 0.0


@pytest.mark.skipif(PUBLISHED is None, reason="nothing published")
def test_rotorpys_equations_give_rotorpys_answers():
    """Kestrel with RotorPy's rotors, flown here, against what RotorPy and the textbook gave: solver against solver."""
    pytest.importorskip("kestrel_py")
    import kestrel_plant

    class Inflow(kestrel_plant.KestrelRotorPy):
        extra = f"rotor_aero = 2\nrotor_climb_k = {4 * flights.KD * flights.HOVER / flights.MASS * 2.32 / 1.19}\n"  # as rotorpy_plant.RotorPyInflow

    def flown(plant, case):
        run = {"columns": flights.PHYSICS_COLUMNS, "rows": flights.fly(plant, case)}
        return score.physics(run, next(r for r in PUBLISHED["runs"] if (r["simulator"], r["case"]) == ("Textbook", case)), flights.MISSION)

    assert flown(kestrel_plant.KestrelRotorPy, "speed_step")["rms_m"] < 0.01
    theirs = PUBLISHED["scores"]["climb_4"]["RotorPy-inflow"]["rotor_share"]
    assert flown(Inflow, "climb_4")["rotor_share"] == pytest.approx(theirs, abs=0.001) and theirs > 1.04


@pytest.mark.skipif(PUBLISHED is None, reason="nothing published")
def test_published_scores_are_what_the_scorer_gives():
    assert PUBLISHED["mission"] == flights.MISSION
    assert score.score(PUBLISHED["runs"], PUBLISHED["mission"]) == PUBLISHED["scores"]


@pytest.mark.skipif(PUBLISHED is None, reason="nothing published")
def test_a_flight_that_left_no_file_did_not_finish(monkeypatch):
    monkeypatch.setattr(score, "survey", lambda run, mission: {"finished": True, "rms_m": run["off"]})
    runs = [{"case": f"gps_loss-seed{k}", "simulator": "PX4-Gazebo", "off": float(k)} for k in (1, 2, 3)]
    found = score.score(runs, flights.MISSION)["gps_loss"]["PX4-Gazebo"]
    assert (found["finished"], found["flights"], found["rms_m"]) == (3, flights.MISSION["gps_loss"]["seeds"], 2.0)


def test_the_pages_show_the_published_tables():
    for page, text in score.pages(PUBLISHED).items():
        assert page.read_text(encoding="utf-8") == text, f"run python benchmarks/score.py to bring {page.name} up to date"


def test_px4_refuses_what_a_flight_without_the_camera_ignores(monkeypatch, tmp_path, capsys):
    import px4_gazebo
    monkeypatch.setattr(px4_gazebo, "start", lambda *_: pytest.fail("flew anyway"))
    for option in (("--seed", "2"), ("--lens-cover", "60-70"), ("--stale-window", "60-70"), ("--relocalize-at", "5")):
        monkeypatch.setattr(sys, "argv", ["px4_gazebo.py", str(tmp_path), "survey", *option])
        with pytest.raises(SystemExit):
            px4_gazebo.main()
        assert "need gps_loss" in capsys.readouterr().err
