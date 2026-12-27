"""Aircraft from data sheets: the numbers used come back, and the ones that were not are reported as they are."""
import json

import pytest

pytest.importorskip("kestrel_py")
from kestrel_tools import datasheet, runner  # noqa: E402


def test_published_numbers_come_back_or_are_compared(tmp_path, capsys):
    datasheet.main(["--write", str(tmp_path), "--output", str(tmp_path / "out.json")])
    drones = json.loads((tmp_path / "out.json").read_text())["drones"]
    rows = [r for d in drones for r in d["rows"]]
    for r in rows:
        assert r["simulated"] == pytest.approx(r["published"], rel=0.02 if r["used"] else 0.25), r
    assert sum(not r["used"] for r in rows) == 10
    # Every maker's drone lasts longer cruising slowly than hovering, and the simulated ones do too.
    for d in drones:
        hover, flight = d["rows"][0], d["rows"][1]
        assert flight["published"] > hover["published"] and flight["simulated"] > hover["simulated"]
    assert "published numbers that set nothing" in capsys.readouterr().out
    for d in drones:  # the profiles in models/ are what the command writes
        written, shipped = tmp_path / f"{d['id']}.cfg", datasheet.SHEETS.parent / f"{d['id']}.cfg"
        assert written.read_text() == shipped.read_text()


def test_the_rotor_power_model_is_asked_for_and_plans_the_way_home(tmp_path):
    short = ("survey = 20 -20 80 20", "survey_spacing = 20", "altitude = 20")
    plain = runner.run("nominal", 1, tmp_path / "plain", short)
    power = runner.run("nominal", 1, tmp_path / "power", (*short, "rotor_merit = 0.65"))
    assert plain.summary["outcome"] == power.summary["outcome"] == "completed"
    assert power.col("battery")[-1] > plain.col("battery")[-1]  # cruising slowly costs less than a hover, not more
    for bad in ("rotor_merit = 1.5", "rotor_aero = 0"):
        with pytest.raises(RuntimeError):
            runner.run("nominal", 1, tmp_path / "bad", ("rotor_merit = 0.65", bad))
