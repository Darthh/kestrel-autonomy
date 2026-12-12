"""Aircraft presets of the live ground station: each flies its survey at the cruise speed it
cites, with its illustrative energy model enabled."""

import json

import numpy as np
import pytest

from kestrel_tools import dashboard, metrics, runner

MODELS = json.loads((runner.ROOT / "dashboard" / "live" / "aircraft.json").read_text(encoding="utf-8"))["models"]
REAL = [m for m in MODELS if m["lines"]]


@pytest.mark.parametrize("model", REAL, ids=[m["id"] for m in REAL])
def test_each_aircraft_flies_its_survey_at_its_cruise_speed(model, tmp_path):
    cfg = tmp_path / f"live_{model['id']}.cfg"
    cfg.write_text(dashboard.SANDBOX + "\n".join(model["lines"]) + "\n", encoding="utf-8")
    data = runner.run_swarm(str(cfg), 1, tmp_path)
    m = metrics.swarm_metrics(data)
    assert all(0 < a["battery"] < 100 for a in data["agent_runs"])
    assert m["lanes_completed"] == 1.0 and m["agents_completed"] == 1.0, m["outcomes"]
    track = np.array(data["agent_runs"][0]["track"])
    speed = np.hypot(np.diff(track[:, 1]), np.diff(track[:, 2])) / np.diff(track[:, 0])
    assert abs(np.percentile(speed, 90) - model["cruise_ms"]) < 0.2 * model["cruise_ms"]
