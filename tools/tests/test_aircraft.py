"""Aircraft presets of the live ground station: each flies its survey at the cruise speed it
cites, with its illustrative energy model enabled."""

import json
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest

from kestrel_tools import dashboard, runner

MODELS = json.loads((runner.ROOT / "dashboard" / "live" / "aircraft.json").read_text(encoding="utf-8"))["models"]
REAL = [m for m in MODELS if m["lines"]]


@pytest.fixture(scope="module")
def flights(tmp_path_factory):
    root = tmp_path_factory.mktemp("aircraft")

    def fly(model):
        cfg = root / f"live_{model['id']}.cfg"
        cfg.write_text("\n".join([dashboard.SANDBOX, *model["lines"], "expect_lanes_completed = 1", "expect_completed_min = 1", "expect_min_separation_min = 10"]), encoding="utf-8")
        return runner.run_swarm(str(cfg), 1, root)

    with ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 1)) as pool:
        yield {model["id"]: pool.submit(fly, model) for model in REAL}


@pytest.mark.parametrize("model", REAL, ids=[m["id"] for m in REAL])
def test_each_aircraft_flies_its_survey_at_its_cruise_speed(model, flights):
    data = flights[model["id"]].result()
    assert len(data["checks"]) == 3 and all(c.passed for c in data["checks"]), [str(c) for c in data["checks"]]
    assert all(0 < a["battery"] < 100 for a in data["agent_runs"])
    track = np.array(data["agent_runs"][0]["track"])
    speed = np.hypot(np.diff(track[:, 1]), np.diff(track[:, 2])) / np.diff(track[:, 0])
    assert abs(np.percentile(speed, 90) - model["cruise_ms"]) < 0.2 * model["cruise_ms"]
