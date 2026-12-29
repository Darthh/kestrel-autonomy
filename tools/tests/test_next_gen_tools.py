"""Tests for next-gen Python mechanics: difficulty, GNSS ingest, adapters, adaptive search, renderer bridge, profiles."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
from mcap.reader import make_reader

from kestrel_tools import (
    adaptive_search,
    difficulty,
    external_adapters,
    gnss_ingest,
    profile_library,
    renderer_bridge,
)


def test_difficulty_ranks_high_rise_harder_than_nominal():
    nom = difficulty.describe_difficulty("nominal")
    hr = difficulty.describe_difficulty("env_high_rise")
    assert hr["obstacles"] >= 2
    assert hr["difficulty_score"] > nom["difficulty_score"]
    assert hr["sky_view_factor"] < nom["sky_view_factor"]
    unmapped = difficulty.describe_difficulty("unmapped_buildings")
    assert unmapped["sky_view_factor"] < 1.0


def test_gnss_ingest_rinex_gnsslogger_urbannav_and_mcap(tmp_path: Path):
    rinex = tmp_path / "sample.rnx"
    rinex.write_text(
        "     3.05           OBSERVATION DATA    M                   RINEX VERSION / TYPE\n"
        "G    3 C1C D1C S1C                                          SYS / # / OBS TYPES\n"
        "                                                            END OF HEADER\n"
        "> 2026 12 29 12 00 00.0000000  0  1\n"
        "G01  21234567.123      1234.560        42.000\n"
        "> 2026 12 29 12 00 00.2500000  0  1\n"
        "G01  21234568.123      1234.560        42.000\n",
        encoding="utf-8",
    )
    recs = gnss_ingest.parse_rinex3_obs(rinex)
    assert len(recs) == 2 and recs[0]["sat"] == "G01"
    assert math.isclose(recs[0]["pseudorange_m"], 21234567.123, rel_tol=1e-9)
    assert math.isclose(recs[1]["t"], 0.25, abs_tol=1e-6)

    gl = tmp_path / "gnss_log.txt"
    gl.write_text(
        "Raw,0,1000000000,0,0,-500000000000,0,0,0,0,0,5,0,0,500930000000,0,38.5\n"
        "Raw,0,1000000000,0,0,1000000000,0,0,0,0,0,6,0,0,604799930000000,0,35.0\n"
        "Raw,0,1000000000,0,0,0,0,0,0,0,0,7,0,0,100000000000,0,20.0\n",
        encoding="utf-8",
    )
    g_recs = gnss_ingest.parse_gnsslogger_raw(gl)
    assert [r["sat"] for r in g_recs] == ["G05", "G06"]
    assert g_recs[0]["cn0_dbhz"] == 38.5
    assert math.isclose(g_recs[1]["pseudorange_m"], 0.07 * gnss_ingest.SPEED_OF_LIGHT, rel_tol=1e-9)

    un = tmp_path / "urbannav.csv"
    un.write_text("t,prn,pseudorange_m,doppler_hz,cn0_dbhz\n0.2,3,20000000.5,500.0,35.0\n", encoding="utf-8")
    u_recs = gnss_ingest.parse_urbannav_csv(un)
    assert len(u_recs) == 1 and u_recs[0]["sat"] == "G03"

    mcap_path = gnss_ingest.write_gnss_mcap(recs + u_recs, tmp_path / "obs.mcap")
    with open(mcap_path, "rb") as f:
        topics = [ch.topic for _, ch, _ in make_reader(f).iter_messages()]
    assert topics == ["/gnss", "/gnss", "/gnss"]


def test_external_adapter_reports_unavailable_honestly(tmp_path: Path):
    adapter = external_adapters.make_command_adapter("openvins_missing", ["definitely_not_installed_xyz"])
    res = adapter(tmp_path / "sensors.mcap", tmp_path / "scoring.json")
    assert res["status"] == "unavailable"

    mcap_path = gnss_ingest.write_gnss_mcap([{"t": 0.0, "sat": "G01", "pseudorange_m": 2e7}], tmp_path / "s.mcap")
    scoring_path = tmp_path / "scoring.json"
    scoring_path.write_text(json.dumps({"truth": {"t": [0.0], "px": [0.0], "py": [0.0], "pz": [0.0]}}), encoding="utf-8")
    dummy = external_adapters.make_command_adapter(
        "dummy_ok",
        [sys.executable, "-c", "import sys; open(sys.argv[1],'w').write('0.0 0.0 0.0 0.0 0.0 0.0 0.0 1.0\\n')", "{out}"],
    )
    ok = dummy(mcap_path, scoring_path)
    assert ok["outcome"] == "completed" and ok["time_outside_bound_s"] is None


def test_adaptive_search_finds_min_failure_and_writes_regression_cfg(tmp_path: Path):
    res = adaptive_search.find_min_failure(
        "nominal", "wind_speed", 0.0, 12.0, tmp_path / "adapt",
        seed=1, max_error_m=0.1, steps=3, base_overrides=("duration=5",),
    )
    assert res["found"] is True
    assert Path(res["regression_cfg"]).is_file()
    assert json.loads((tmp_path / "adapt" / "min_failure.json").read_text(encoding="utf-8"))["found"] is True


def test_renderer_bridge_and_profile_library(tmp_path: Path):
    bridge = renderer_bridge.make_loopback_renderer(lambda r: (1.0, 0.0, 0.0))
    ok_resp = bridge.request_frame(renderer_bridge.RenderFrameRequest(0.1, (0, 0, -10), (1, 0, 0, 0), contrast=0.8))
    dark_resp = bridge.request_frame(renderer_bridge.RenderFrameRequest(0.2, (0, 0, -10), (1, 0, 0, 0), contrast=0.1))
    assert ok_resp.ok and ok_resp.v_body == (1.0, 0.0, 0.0)
    assert not dark_resp.ok and dark_resp.quality == 0

    import socket
    import threading
    with socket.socket() as srv:
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]

        def close_now():
            conn, _ = srv.accept()
            conn.close()

        t = threading.Thread(target=close_now, daemon=True)
        t.start()
        eof_resp = renderer_bridge.RendererBridge(port=port).request_frame(
            renderer_bridge.RenderFrameRequest(0.3, (0, 0, -10), (1, 0, 0, 0))
        )
        t.join(timeout=2.0)
    assert not eof_resp.ok and eof_resp.quality == 0

    prof = profile_library.get_profile("icm42688p")
    assert prof.frozen and prof.gyro_noise < profile_library.get_profile("bmi088").gyro_noise
    rng = np.random.default_rng(1)
    t = np.arange(2000) / 200.0
    csv_path = tmp_path / "prearm.csv"
    np.savetxt(csv_path, np.column_stack([t, rng.normal(0, 0.002, (2000, 3)), rng.normal(0, 0.04, (2000, 3))]), delimiter=",")
    fitted = profile_library.fit_from_prearm_csv(csv_path, 200.0, name="pixhawk_test", out_path=tmp_path / "fitted.json")
    assert fitted.frozen and (tmp_path / "fitted.json").is_file()
