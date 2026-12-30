"""The urban street sweep (tools/street_experiment.py): what it reads from a flight, and what it needs."""
import subprocess
import sys

import pytest

import street_experiment as street
from kestrel_tools import runner


def test_the_middle_of_the_street_has_its_satellites_counted(tmp_path):
    case = street.build_cases(quick=True)[2]
    config, out = tmp_path / "case.cfg", tmp_path / "run"
    street.write_scenario(config, **case)
    subprocess.run([str(runner.find_sim()), str(config), "--seed", "1", "--out", str(out)], check=True, capture_output=True)
    row, _ = street.analyze_run(case, out)
    assert row["visible_min"] <= row["visible_mid"] < 8


def test_says_what_is_missing_before_it_flies(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(street.importlib.util, "find_spec", lambda name: None)
    monkeypatch.setattr(sys, "argv", ["street_experiment.py", "--out", str(tmp_path / "out")])
    with pytest.raises(SystemExit):
        street.main()
    assert "pip install matplotlib" in capsys.readouterr().err and not (tmp_path / "out").exists()
