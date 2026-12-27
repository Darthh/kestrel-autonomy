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


@pytest.mark.skipif(PUBLISHED is None, reason="nothing published")
def test_published_scores_are_what_the_scorer_gives():
    assert PUBLISHED["mission"] == flights.MISSION
    assert score.score(PUBLISHED["runs"], PUBLISHED["mission"]) == PUBLISHED["scores"]


@pytest.mark.skipif(PUBLISHED is None, reason="nothing published")
def test_the_pages_show_the_published_tables():
    for page, text in score.pages(PUBLISHED).items():
        assert page.read_text(encoding="utf-8") == text, f"run python benchmarks/score.py to bring {page.name} up to date"
