"""Tests for next-gen Python mechanics: difficulty, GNSS ingest, adapters, renderer bridge, profiles."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
from mcap.reader import make_reader

from kestrel_tools import (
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
        "E    4 C5X S5X C1X S1X                                      SYS / # / OBS TYPES\n"
        "C    3 C7I C2I S2I                                          SYS / # / OBS TYPES\n"
        "                                                            END OF HEADER\n"
        "> 2026 12 29 12 00 00.0000000  0  1\n"
        "G01  21234567.123      1234.560        42.000\n"
        "> 2026 12 29 12 00 00.2500000  0  4\n"
        "G01  21234568.123      1234.560        42.000\n"
        "E11  24000005.000        31.000    24000001.000        37.000\n"
        "E12  24500005.000        32.000\n"
        "C06  38000007.000    38000002.000        33.000\n",
        encoding="utf-8",
    )
    recs = gnss_ingest.parse_rinex3_obs(rinex)
    assert [r["sat"] for r in recs] == ["G01", "G01", "E11", "E12", "C06"]
    # The lowest band a satellite was measured on, with the signal strength of that same signal.
    assert [(r["code"], r["pseudorange_m"], r["cn0_dbhz"]) for r in recs[2:]] == [
        ("C1X", 24000001.0, 37.0), ("C5X", 24500005.0, 32.0), ("C2I", 38000002.0, 33.0)]
    assert math.isclose(recs[0]["pseudorange_m"], 21234567.123, rel_tol=1e-9)
    assert math.isclose(recs[1]["t"], 0.25, abs_tol=1e-6)

    gl = tmp_path / "gnss_log.txt"
    def raw(sat, constellation, time_ns, full_bias_ns, received_ns, cn0=38.5):
        """One Raw row, with the columns that are not read left empty."""
        row = {2: time_ns, 5: full_bias_ns, 11: sat, 14: received_ns, 16: cn0, 28: constellation}
        return "Raw," + ",".join(str(row.get(i, "")) for i in range(1, 30)) + "\n"

    week = 604800 * 10**9
    bias = -(2400 * week + 7)  # as large as a real one: a float is up to 128 ns off here, which is 38 m
    gl.write_text(
        raw(5, 1, 10**9, bias, 930_000_007)
        + raw(6, 1, 20_000_000, -(2400 * week), week - 50_000_000)  # sent before the week turned over
        + raw(7, 1, 10**9, 0, 100 * 10**9)  # no such range
        + raw(11, 6, 10**9, bias, 920_000_007)
        + raw(21, 5, 20 * 10**9, bias, 5_900_000_007)  # BeiDou's clock runs 14 s behind GPS time
        + raw(195, 4, 10**9, bias, 870_000_007)
        + raw(3, 3, 10**9, bias, 930_000_007),  # GLONASS
        encoding="utf-8",
    )
    g_recs = gnss_ingest.parse_gnsslogger_raw(gl)
    assert [r["sat"] for r in g_recs] == ["G05", "G06", "E11", "C21", "J03"]
    assert g_recs[0]["cn0_dbhz"] == 38.5
    for rec, delay in zip(g_recs, (0.07, 0.07, 0.08, 0.1, 0.13)):
        assert math.isclose(rec["pseudorange_m"], delay * gnss_ingest.SPEED_OF_LIGHT, abs_tol=0.01), rec

    un = tmp_path / "urbannav.csv"
    un.write_text("t,prn,pseudorange_m,doppler_hz,cn0_dbhz\n0.2,3,20000000.5,500.0,35.0\n", encoding="utf-8")
    u_recs = gnss_ingest.parse_urbannav_csv(un)
    assert len(u_recs) == 1 and u_recs[0]["sat"] == "G03"

    mcap_path = gnss_ingest.write_gnss_mcap(recs + u_recs, tmp_path / "obs.mcap")
    with open(mcap_path, "rb") as f:
        topics = [ch.topic for _, ch, _ in make_reader(f).iter_messages()]
    assert topics == ["/gnss"] * 6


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
    assert ok["outcome"] == "completed" and ok["ate_rmse_m"] == 0.0 and ok["time_outside_bound_s"] is None
    scoring_path.write_text(json.dumps({"truth": {}}), encoding="utf-8")
    unscored = dummy(mcap_path, scoring_path)
    assert unscored["ate_rmse_m"] is None and unscored["endpoint_error_m"] is None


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
