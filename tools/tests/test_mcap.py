"""MCAP export: topics, counts, frame conversion, and unknown telemetry columns."""

import json
import math

from mcap.reader import make_reader

from kestrel_tools import mcap_export, runner


def read(path):
    with open(path, "rb") as f:
        out = {}
        for _, channel, message in make_reader(f).iter_messages():
            out.setdefault(channel.topic, []).append(json.loads(message.data))
        return out


def test_export_has_every_topic_with_the_right_counts(tmp_path):
    run = runner.run("nominal", 1, tmp_path)
    msgs = read(mcap_export.export(run, tmp_path / "run.mcap"))
    n = len(run.col("t"))
    assert len(msgs["/telemetry"]) == len(msgs["/truth/pose"]) == len(msgs["/estimate/pose"]) == n
    assert len(msgs["/tf"]) == 2 * n
    assert len(msgs["/events"]) == len(run.events)
    first = msgs["/truth/pose"][0]["pose"]["position"]  # NED -> ENU
    assert math.isclose(first["x"], run.col("py")[0]) and math.isclose(first["y"], run.col("px")[0])
    assert math.isclose(first["z"], -run.col("pz")[0])
    assert "horizontal_error" in msgs["/telemetry"][0] and msgs["/telemetry"][0]["behavior"]


def test_unknown_numeric_columns_flow_through(tmp_path):
    run = runner.run("nominal", 1, tmp_path)
    run.telemetry["future_column"] = run.col("t") * 2.0
    msgs = read(mcap_export.export(run, tmp_path / "extra.mcap"))
    assert msgs["/telemetry"][5]["future_column"] == run.col("t")[5] * 2.0


def test_layout_is_valid_json():
    layout = json.loads((runner.ROOT / "docs" / "foxglove" / "kestrel-layout.json").read_text())
    assert "3D!kestrel" in layout["configById"]
