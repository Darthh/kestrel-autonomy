"""The table of single sensor faults (kestrel_tools.faults)."""

import json

from kestrel_tools import faults


def test_the_table_covers_every_sensor_and_says_what_happened(tmp_path):
    out = tmp_path / "faults.json"
    assert faults.main(["nominal", "--seeds", "1", "--sensors", "baro", "vo", "--output", str(out), "--report"]) == 0
    table = json.loads(out.read_text(encoding="utf-8"))["faults"]
    assert len(table) == len(faults.cells(("baro", "vo"))) and sum(f["survived"] for f in table) >= len(table) - 2
    by_name = {f["fault"]: f for f in table}
    assert by_name["baro bias 100-220 40"]["noticed"] == 1 and by_name["baro bias 100-220 40"]["median_delay_s"] < 2
    assert by_name["vo scale 100-220 1.5"]["noticed"] == 1 and by_name["vo scale 100-220 1.5"]["worst_error_m"] < 10


def test_a_lost_flight_is_counted_and_explained(capsys):
    # The flight is cut off in the air, so none can have landed.
    assert faults.main(["nominal", "--seeds", "1", "--sensors", "baro", "--set", "duration=150"]) == 1
    printed = capsys.readouterr().out
    assert "0 of 17 flights survived" in printed and "seed 1: " in printed and "missing landed" in printed
