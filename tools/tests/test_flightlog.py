"""Real autopilot logs: the two decoders offline, and Kestrel against PX4's and ArduPilot's EKFs on
public sample logs, fetched at test time (skipped offline)."""

import io
import struct

import numpy as np
import pytest

from kestrel_tools import flightlog, runner


def _ulog_message(kind: str, body: bytes) -> bytes:
    return struct.pack("<HB", len(body), ord(kind)) + body


def test_ulog_reader_decodes_nested_types_arrays_and_dropped_trailing_padding(tmp_path):
    data = b"ULog\x01\x12\x35\x01" + struct.pack("<Q", 0)
    data += _ulog_message("F", b"inner:float a;int16_t b;")
    data += _ulog_message("F", b"topic:uint64_t timestamp;float[3] v;inner n;uint8_t[2] _padding0;")
    data += _ulog_message("A", struct.pack("<BH", 0, 7) + b"topic")
    data += _ulog_message("A", struct.pack("<BH", 1, 8) + b"topic")  # a second instance, ignored
    for i in range(3):
        record = struct.pack("<Q3ffh", 1000 * i, i, 2 * i, 3 * i, 0.5 * i, -i)
        data += _ulog_message("D", struct.pack("<H", 7) + record + (b"\0\0" if i == 0 else b""))  # padding only sometimes
        data += _ulog_message("D", struct.pack("<H", 8) + record)
    path = tmp_path / "t.ulg"
    path.write_bytes(data)
    topic = flightlog.read_ulog(path)["topic"]
    assert list(topic["timestamp"]) == [0, 1000, 2000]
    assert np.array_equal(topic["v"][2], [2, 4, 6])
    assert list(topic["n"]["a"]) == [0.0, 0.5, 1.0] and list(topic["n"]["b"]) == [0, -1, -2]


def test_dataflash_reader_scales_columns_and_resynchronises_after_garbage(tmp_path):
    fmt = struct.pack("<BB4s16s64s", 129, 3 + 18, b"TST", b"QfLc", b"TimeUS,Val,Lat,Cen")
    data = b"\xa3\x95\x80" + fmt
    for i in range(4):
        data += b"\xa3\x95\x81" + struct.pack("<Qfih", 10 * i, 1.5 * i, -353629380, 250)
        if i == 1:
            data += b"\x00\xa3\x17garbage"
    path = tmp_path / "t.bin"
    path.write_bytes(data)
    tst = flightlog.read_dataflash(path)["TST"]
    assert list(tst["TimeUS"]) == [0, 10, 20, 30]
    assert list(tst["Val"]) == [0.0, 1.5, 3.0, 4.5]
    assert tst["Lat"][0] == pytest.approx(-35.362938) and tst["Cen"][0] == pytest.approx(2.5)
    assert np.all(np.diff(tst["_offset"]) > 0)


def test_local_frame_is_north_east_down_about_the_origin():
    origin = (47.0, 8.0, 400.0)
    ned = flightlog._ned(np.array([47.001]), np.array([8.001]), np.array([410.0]), origin)[0]
    assert ned[0] == pytest.approx(111.3, abs=0.2) and ned[1] == pytest.approx(75.9, abs=0.2) and ned[2] == -10.0


def _dataflash(**messages) -> bytes:
    """A log with these messages: name=(format, columns, rows)."""
    out = b""
    for kind, (name, (layout, columns, rows)) in enumerate(messages.items(), start=1):
        size = 3 + struct.calcsize("<" + layout)
        out += b"\xa3\x95\x80" + struct.pack("<BB4s16s64s", kind, size, name.encode(), layout.encode(), columns.encode())
        out += b"".join(b"\xa3\x95" + bytes([kind]) + struct.pack("<" + layout, *row) for row in rows)
    return out


def test_the_sample_is_the_newest_autotest_log_that_can_be_replayed(tmp_path, monkeypatch):
    gps = ("QB", "TimeUS,Status", [(t * 1_000_000, 3) for t in range(0, 120, 10)])
    ekf_input = {"RFRH": ("Q", "TimeUS", [(0,)]), "RISI": ("f", "DVX", [(0.0,)])}
    server = {
        "ArduCopter-Replay-00000001.BIN": (6e6, _dataflash(GPS=gps, **ekf_input)),
        "ArduCopter-Replay-00000002.BIN": (6e6, _dataflash(GPS=gps)),  # another test's flight: no full-rate IMU
        "ArduCopter-Replay-00000003.BIN": (6e6, _dataflash(GPS=(*gps[:2], gps[2][:3]), **ekf_input)),  # 20 s of GPS
        "ArduCopter-Replay-00000004.BIN": (1e5, b""),  # a stub
    }

    def urlopen(request, timeout):
        name = getattr(request, "full_url", request).rsplit("/", 1)[-1]
        size, body = server.get(name, (0, "".join(f'<a href="{n}">' for n in server).encode()))
        reply = io.BytesIO(body)
        reply.headers = {"Content-Length": str(int(size))}
        return reply

    monkeypatch.setattr(flightlog.urllib.request, "urlopen", urlopen)
    assert flightlog.fetch_sample("ardupilot", tmp_path).name == "ArduCopter-Replay-00000001.BIN"
    assert len(list(tmp_path.iterdir())) == 1  # the ones it turned down are not left for next time
    del server["ArduCopter-Replay-00000001.BIN"]
    with pytest.raises(OSError, match="no ArduCopter replay flight"):
        flightlog.fetch_sample("ardupilot", tmp_path / "none")


def _replay(kind, tmp_path, scales):
    try:
        runner.find_sim("kestrel_replay")
        log = flightlog.fetch_sample(kind)
    except FileNotFoundError:
        pytest.skip("kestrel_replay not built")
    except OSError as e:
        pytest.skip(f"sample log not reachable: {e}")
    return {(r["imu_noise_scale"], r["mode"]): r for s in scales for r in flightlog.evaluate(log, tmp_path, ("aided",), s)}


def test_kestrel_follows_px4s_ekf_on_a_real_flight_once_the_imu_noise_is_honest(tmp_path):
    rows = _replay("px4", tmp_path, (1.0, 64.0))
    assert rows[(1.0, "aided")]["rms_h"] > 20.0  # simulated-IMU noise: overconfident, gates out the GPS, diverges
    tuned = rows[(64.0, "aided")]
    assert tuned["rms_h"] < 3.0 and tuned["rms_vel"] < 2.5 and 1.5 < tuned["anees"] < 6.0


def test_kestrel_follows_ardupilots_ekf_on_an_autotest_flight(tmp_path):
    rows = _replay("ardupilot", tmp_path, (4.0,))
    r = rows[(4.0, "aided")]
    assert r["duration"] > 60.0 and r["rms_h"] < 3.0 and r["rms_v"] < 1.0 and r["anees"] < 8.0
