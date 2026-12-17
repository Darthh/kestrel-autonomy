import json
import subprocess

import numpy as np
import pytest

from kestrel_tools import flight_checks, profiles, runner


def test_profile_fingerprints(tmp_path):
    def simulate(profile, *extra):
        result = subprocess.run([runner.find_sim(), runner.scenario_path("nominal"), "--out", tmp_path,
                                 "--profile", profile, "--set", "duration=1", *extra],
                                capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError(result.stderr)
        return json.loads((tmp_path / "summary.json").read_text())

    path = runner.ROOT / "models/euroc_drag.cfg"
    a = simulate(path)
    assert a["profile"]["fingerprint"].startswith("fnv1a64:")
    assert a["profile"]["schema"] == 1
    b = simulate(path, "--set", "drag_k=.3")
    assert a["config_fingerprint"] != b["config_fingerprint"] and a["profile"] == b["profile"]
    changed = tmp_path / "changed.cfg"
    changed.write_text(path.read_text().replace("0.15875488458158077", "0.2"))
    assert simulate(changed)["profile"]["fingerprint"] != a["profile"]["fingerprint"]
    with pytest.raises(RuntimeError, match="profile schema"):
        simulate(path, "--set", "profile_schema=2")


def test_projected_drag_and_independent_score(tmp_path):
    for n, k in enumerate((.17, .18)):
        folder = tmp_path / str(n)
        folder.mkdir()
        gt = np.zeros((600, 17))
        gt[:, 0] = np.arange(600)*5e6
        gt[:, 4] = 1.
        gt[:, 8] = np.sin(2*np.pi*np.arange(600)/600)
        gt[:, 14] = .12
        imu = np.zeros((600, 7))
        imu[:, 0] = gt[:, 0]
        imu[:, 4] = .12-k*gt[:, 8]
        imu[:, 6] = 9.81
        np.savetxt(folder/"imu.csv", imu, delimiter=",")
        # Distinct sequences, including the time series in each reference.
        gt[:, 1] += n
        np.savetxt(folder/"groundtruth.csv", gt, delimiter=",")
    a = profiles.euroc_drag(tmp_path/"0", tmp_path/"1")
    assert a["drag_k"] == pytest.approx(.17)
    assert 0 < a["held_out_rmse_mps2"] < a["generic_rmse_mps2"]
    with pytest.raises(ValueError, match="independent"):
        profiles.euroc_drag(tmp_path/"0", tmp_path/"0")


def test_crossing_and_recovery(tmp_path):
    plain, strip = (flight_checks.vision(tmp_path, 1, blank) for blank in (False, True))
    assert plain["rejected_s"] == 0 and 4 < strip["rejected_s"] < 12
    assert strip["restored"] and strip["mean_quality"] < plain["mean_quality"]
    assert strip["gps_fraction"] == 0


def test_flight_weather_metrics(tmp_path):
    cool = flight_checks.weather(tmp_path, 1, 5, 0)
    hot = flight_checks.weather(tmp_path, 1, 35, 1500)
    assert hot["density_kg_m3"] < cool["density_kg_m3"]
    assert hot["assist_mps2"] > cool["assist_mps2"] > 0
    assert hot["charge_pct"] < cool["charge_pct"]
