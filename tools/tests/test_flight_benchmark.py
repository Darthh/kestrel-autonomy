import json

import pytest

from kestrel_tools import flight_benchmark


def test_paired_physics_and_filter_report(tmp_path):
    report = flight_benchmark.benchmark(tmp_path, ["nominal"], [3, 1], ["eskf", "ieskf"])
    assert len(report["cases"]) == 4
    for row in report["cases"]:
        assert list(row["per_seed"]) == ["3", "1"]
        assert row["noise_model"] == 2
        assert row["tails"]["landing_error"]["count"] == 2
        assert row["profile"]["status"] == "illustrative"
        assert row["per_seed"]["1"]["landing_error"] >= 0
    assert json.loads((tmp_path/"report.json").read_text()) == report
    assert len(report["binaries"]["kestrel_sim"]) == 64
    with pytest.raises(ValueError, match="empty"):
        flight_benchmark.benchmark(tmp_path, ["nominal"], [1])
    with pytest.raises(ValueError, match="distinct"):
        flight_benchmark.benchmark(tmp_path/"dup", ["nominal"], [3, 3])
    with pytest.raises(ValueError, match="duplicate"):
        flight_benchmark.benchmark(tmp_path/"dup", ["nominal", "nominal"], [1])


def test_clock_sweep_keeps_baseline_and_applied_overrides(tmp_path):
    rows = flight_benchmark.benchmark(tmp_path, ["nominal"], [1], timing=True)["cases"]
    assert len({r["config_sha256"] for r in rows}) == 10
    assert {r["timing"] for r in rows} == {"baseline", "offset", "jitter", "late", "loss"}
    assert all("vo_clock_offset=-0.02" in r["overrides"] for r in rows if r["timing"] == "offset")
