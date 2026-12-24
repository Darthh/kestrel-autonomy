"""Replay a real autopilot log through Kestrel's filter and score it against the autopilot's own EKF.

    python -m kestrel_tools.flightlog flight.ulg            # PX4 ULog
    python -m kestrel_tools.flightlog flight.bin            # ArduPilot DataFlash
    python -m kestrel_tools.flightlog --sample px4          # a public sample, fetched into data/flightlogs

The log's IMU, GPS, barometer and magnetometer are written as a kestrel_replay sequence folder
(imu.csv, gps.csv, baro.csv, mag.csv, reference.csv) in Kestrel's frames and units: body FRD,
world NED about the autopilot's own EKF origin, SI units, nanosecond timestamps. The reference
is the autopilot's EKF output (PX4 vehicle_local_position and vehicle_attitude, ArduPilot XKF1 or
NKF1 core 0). It is not truth: the score is how far Kestrel's estimate sits from the autopilot's,
and NEES measures that distance against Kestrel's covariance. The decoders are small readers
of the two published formats; logs are fetched on demand and never committed.
"""

from __future__ import annotations

import argparse
import json
import re
import struct
import subprocess
import sys
import urllib.request
from pathlib import Path

import numpy as np

from . import euroc, metrics, runner

SAMPLES = {  # small public logs, downloaded at test time into data/flightlogs (git-ignored)
    # A public Flight Review log: S500 quadrotor, PX4 v1.12.3, 141 s mission (6 MB).
    "px4": "https://cdn.logs.px4.io/ce57039d-0c26-4e8a-b987-e8d5f13b45b1.ulg",
    "ardupilot": "https://autotest.ardupilot.org/",  # SITL logs from the latest run; the newest Copter replay flight is picked
}
EARTH_RADIUS = 6378137.0
RESULT_FILE = runner.ROOT / "docs" / "results" / "flightlog.json"

# --- PX4 ULog (https://docs.px4.io/main/en/dev_log/ulog_file_format.html) ---

_ULOG_TYPES = {"int8_t": "i1", "uint8_t": "u1", "int16_t": "<i2", "uint16_t": "<u2", "int32_t": "<i4", "uint32_t": "<u4",
               "int64_t": "<i8", "uint64_t": "<u8", "float": "<f4", "double": "<f8", "bool": "u1", "char": "S1"}


def read_ulog(path: Path) -> dict[str, np.ndarray]:
    """Every topic's multi-instance 0, as a NumPy structured array (nested types flattened as
    sub-records, arrays as sub-arrays, padding kept as bytes)."""
    data = Path(path).read_bytes()
    if data[:7] != b"ULog\x01\x12\x35":
        raise ValueError(f"{path}: not a ULog file")
    formats, subscriptions, chunks = {}, {}, {}
    pos = 16
    end = len(data)
    while pos + 3 <= end:
        size, kind = struct.unpack_from("<HB", data, pos)
        body = data[pos + 3:pos + 3 + size]
        pos += 3 + size
        if len(body) < size:
            break  # a truncated last message
        if kind == ord("B") and size >= 40 and body[8] & 1:
            # shortcut: appended data (incompat flag) is not followed; parsing stops where it starts.
            end = min(end, next((o for o in struct.unpack_from("<3Q", body, 16) if o), end))
        elif kind == ord("F"):
            name, fields = body.decode("ascii", "replace").split(":", 1)
            formats[name] = [f.split(" ") for f in fields.strip(";").split(";") if f]
        elif kind == ord("A"):
            multi, msg_id = struct.unpack_from("<BH", body)
            if multi == 0:
                subscriptions[msg_id] = body[3:].decode("ascii", "replace")
        elif kind == ord("D"):
            msg_id = struct.unpack_from("<H", body)[0]
            if msg_id in subscriptions:
                chunks.setdefault(msg_id, []).append(body[2:])

    def dtype(name: str) -> np.dtype:
        fields = []
        for kind, field in formats[name]:
            match = re.fullmatch(r"(\w+)(?:\[(\d+)\])?", kind)
            base = _ULOG_TYPES.get(match[1]) or dtype(match[1])
            fields.append((field, base, (int(match[2]),)) if match[2] else (field, base))
        return np.dtype(fields)

    out = {}
    for msg_id, parts in chunks.items():
        topic = subscriptions[msg_id]
        dt = dtype(topic)
        last = formats[topic][-1]  # older loggers leave a trailing padding field out of the data
        short = dt.itemsize - (dt[last[1]].itemsize if last[1].startswith("_padding") else 0)
        out[topic] = np.frombuffer(b"".join(p[:dt.itemsize].ljust(dt.itemsize, b"\0") for p in parts if len(p) >= short), dtype=dt)
    return out


# --- ArduPilot DataFlash (https://ardupilot.org/dev/docs/code-overview-adding-a-new-log-message.html) ---

_DF_TYPES = {"b": ("i1", 1), "B": ("u1", 1), "h": ("<i2", 1), "H": ("<u2", 1), "i": ("<i4", 1), "I": ("<u4", 1),
             "f": ("<f4", 1), "d": ("<f8", 1), "n": ("S4", 1), "N": ("S16", 1), "Z": ("S64", 1), "c": ("<i2", 0.01),
             "C": ("<u2", 0.01), "e": ("<i4", 0.01), "E": ("<u4", 0.01), "L": ("<i4", 1e-7), "M": ("u1", 1),
             "q": ("<i8", 1), "Q": ("<u8", 1), "a": (("<i2", (32,)), 1)}


def read_dataflash(path: Path) -> dict[str, dict[str, np.ndarray]]:
    """Every message type as columns (scaled: degrees for L, x0.01 for c/C/e/E), plus "_offset":
    where each message sits in the file, to order messages that carry no timestamp."""
    data = Path(path).read_bytes()
    formats = {128: ("FMT", 89, "BBnNZ", ["Type", "Length", "Name", "Format", "Columns"])}
    chunks: dict[int, list[bytes]] = {}
    offsets: dict[int, list[int]] = {}
    pos = 0
    while pos + 3 <= len(data):
        if data[pos] != 0xA3 or data[pos + 1] != 0x95:
            pos = data.find(b"\xa3\x95", pos + 1)  # resynchronise after corruption
            if pos < 0:
                break
            continue
        kind = data[pos + 2]
        if kind not in formats:
            pos += 1
            continue
        length = formats[kind][1]
        body = data[pos + 3:pos + length]
        if len(body) < length - 3:
            break
        if kind == 128:
            t, n, name, fmt, cols = struct.unpack("<BB4s16s64s", body)
            formats[t] = (name.rstrip(b"\0").decode(), n, fmt.rstrip(b"\0").decode(), cols.rstrip(b"\0").decode().split(","))
        else:
            chunks.setdefault(kind, []).append(body)
            offsets.setdefault(kind, []).append(pos)
        pos += length
    out = {}
    for kind, parts in chunks.items():
        name, _, fmt, cols = formats[kind]
        try:
            dt = np.dtype([(c, _DF_TYPES[f][0]) for c, f in zip(cols, fmt)])
        except (KeyError, ValueError, TypeError):
            continue  # a format this reader does not know: not one replay needs
        if dt.itemsize != formats[kind][1] - 3:
            continue
        rec = np.frombuffer(b"".join(parts), dtype=dt)
        out[name] = {c: rec[c] * _DF_TYPES[f][1] if _DF_TYPES[f][1] != 1 else rec[c] for c, f in zip(cols, fmt)}
        out[name]["_offset"] = np.array(offsets[kind])
    return out


# --- conversion to a kestrel_replay sequence ---


def _ned(lat, lon, alt, origin):
    """Local NED about origin (lat, lon in degrees, alt in m), flat-earth: fine over a few km."""
    lat0, lon0, alt0 = origin
    return np.column_stack([np.radians(lat - lat0) * EARTH_RADIUS,
                            np.radians(lon - lon0) * EARTH_RADIUS * np.cos(np.radians(lat0)), -(alt - alt0)])


def _euler_to_quat(roll, pitch, yaw):
    cr, sr, cp, sp, cy, sy = (f(a / 2) for a in (roll, pitch, yaw) for f in (np.cos, np.sin))
    return np.column_stack([cr * cp * cy + sr * sp * sy, sr * cp * cy - cr * sp * sy,
                            cr * sp * cy + sr * cp * sy, cr * cp * sy - sr * sp * cy])


def _nearest(t_from, t_to):
    """Index into t_from of the sample nearest each t_to."""
    i = np.clip(np.searchsorted(t_from, t_to), 1, len(t_from) - 1)
    return np.where(np.abs(t_from[i - 1] - t_to) <= np.abs(t_from[i] - t_to), i - 1, i)


def _write(path: Path, t_us, *columns) -> None:
    t_ns = np.asarray(t_us, dtype=np.int64) * 1000
    table = np.column_stack([np.asarray(c, dtype=float).reshape(len(t_ns), -1) for c in columns])
    keep = np.all(np.isfinite(table), axis=1)
    with open(path, "w", encoding="utf-8", newline="") as f:
        for t, row in zip(t_ns[keep], table[keep]):
            f.write(f"{t}," + ",".join(f"{v:.9g}" for v in row) + "\n")


def convert_ulog(path: Path, out: Path) -> Path:
    topics = read_ulog(path)
    need = ("sensor_combined", "vehicle_local_position", "vehicle_attitude")
    missing = [t for t in need if t not in topics]
    gps = topics.get("sensor_gps", topics.get("vehicle_gps_position"))
    mag = topics.get("vehicle_magnetometer")
    baro = topics.get("vehicle_air_data")
    if missing or gps is None or mag is None or baro is None:
        raise ValueError(f"{path}: needs {need}, a GPS topic, vehicle_magnetometer and vehicle_air_data")
    out.mkdir(parents=True, exist_ok=True)
    imu = topics["sensor_combined"]
    _write(out / "imu.csv", imu["timestamp"], imu["gyro_rad"], imu["accelerometer_m_s2"])
    lpos = topics["vehicle_local_position"]
    lpos = lpos[lpos["xy_valid"].astype(bool) & lpos["z_valid"].astype(bool) & (lpos["ref_timestamp"] > 0)]
    if not len(lpos):
        raise ValueError(f"{path}: the autopilot never had a valid local position")
    att = topics["vehicle_attitude"]
    q = att["q"][_nearest(att["timestamp"].astype(float), lpos["timestamp"].astype(float))]
    _write(out / "reference.csv", lpos["timestamp"], np.column_stack([lpos["x"], lpos["y"], lpos["z"]]), q,
           np.column_stack([lpos["vx"], lpos["vy"], lpos["vz"]]))
    origin = (float(lpos["ref_lat"][-1]), float(lpos["ref_lon"][-1]), float(lpos["ref_alt"][-1]))
    gps = gps[gps["fix_type"] >= 3]
    if "latitude_deg" in gps.dtype.names:
        lat, lon, alt = gps["latitude_deg"], gps["longitude_deg"], gps["altitude_msl_m"]
    else:
        lat, lon, alt = gps["lat"] * 1e-7, gps["lon"] * 1e-7, gps["alt"] * 1e-3
    _write(out / "gps.csv", gps["timestamp"], _ned(lat, lon, alt, origin))
    _write(out / "baro.csv", baro["timestamp"], baro["baro_alt_meter"])
    _write(out / "mag.csv", mag["timestamp"], mag["magnetometer_ga"])
    return out


def convert_dataflash(path: Path, out: Path) -> Path:
    log = read_dataflash(path)
    ekf = log.get("XKF1") or log.get("NKF1")
    missing = [m for m in ("IMU", "GPS", "BARO", "MAG") if m not in log]
    if missing or ekf is None:
        raise ValueError(f"{path}: needs IMU, GPS, BARO, MAG and XKF1 or NKF1 (missing {missing or 'EKF output'})")

    def first(msg):  # instance 0 of a message, by its I (or C, for EKF cores) column
        key = "I" if "I" in msg else "C" if "C" in msg else None
        return msg if key is None else {k: v[msg[key] == 0] for k, v in msg.items()}

    imu, gps, baro, mag, ekf = (first(m) for m in (log["IMU"], log["GPS"], log["BARO"], log["MAG"], ekf))
    out.mkdir(parents=True, exist_ok=True)
    if "RISI" in log and "RFRH" in log:
        # A replay log (LOG_REPLAY=1) carries the EKF's own IMU input: delta angles and velocities
        # covering every interval, each after the RFRH frame header that times it. IMU is only a
        # snapshot at the logging rate.
        risi, frames = first(log["RISI"]), log["RFRH"]
        frame = np.searchsorted(frames["_offset"], risi["_offset"]) - 1
        risi = {k: v[frame >= 0] for k, v in risi.items()}
        t_us = frames["TimeUS"][frame[frame >= 0]]
        gyro = np.column_stack([risi[k] / risi["DADT"] for k in ("DAX", "DAY", "DAZ")])
        accel = np.column_stack([risi[k] / risi["DVDT"] for k in ("DVX", "DVY", "DVZ")])
        _write(out / "imu.csv", t_us, gyro, accel)
    else:
        _write(out / "imu.csv", imu["TimeUS"], *(imu[k] for k in ("GyrX", "GyrY", "GyrZ", "AccX", "AccY", "AccZ")))
    origin_msg = log.get("ORGN")
    if origin_msg is None or not np.any(origin_msg["Type"] == 0):
        raise ValueError(f"{path}: no EKF origin (ORGN) message to put GPS in the EKF's frame")
    set_at = np.flatnonzero(origin_msg["Type"] == 0)
    origin = tuple(float(origin_msg[k][set_at[-1]]) for k in ("Lat", "Lng", "Alt"))
    # Before its origin is set the EKF has no GPS and may not have aligned its heading yet.
    ekf = {k: v[ekf["TimeUS"] >= origin_msg["TimeUS"][set_at[0]]] for k, v in ekf.items()}
    q = _euler_to_quat(*(np.radians(ekf[k].astype(float)) for k in ("Roll", "Pitch", "Yaw")))
    _write(out / "reference.csv", ekf["TimeUS"], *(ekf[k] for k in ("PN", "PE", "PD")), q, *(ekf[k] for k in ("VN", "VE", "VD")))
    gps = {k: v[gps["Status"] >= 3] for k, v in gps.items()}
    _write(out / "gps.csv", gps["TimeUS"], _ned(gps["Lat"], gps["Lng"], gps["Alt"], origin))
    _write(out / "baro.csv", baro["TimeUS"], baro["Alt"])
    _write(out / "mag.csv", mag["TimeUS"], *(mag[k] for k in ("MagX", "MagY", "MagZ")))
    return out


def convert(path: Path, out: Path) -> Path:
    return convert_ulog(path, out) if Path(path).suffix.lower() == ".ulg" else convert_dataflash(path, out)


def _replayable(path: Path) -> bool:
    """Whether a DataFlash log has the EKF's own full-rate IMU input (LOG_REPLAY=1) and enough GPS."""
    log = read_dataflash(path)
    if not {"RISI", "RFRH", "GPS"} <= log.keys():
        return False
    fixed = log["GPS"]["TimeUS"][log["GPS"]["Status"] >= 3]
    return len(fixed) > 1 and fixed[-1] - fixed[0] > 90e6


def fetch_sample(kind: str, folder: Path = runner.ROOT / "data" / "flightlogs") -> Path:
    """Download one public sample log (once). Raises OSError when offline."""
    folder.mkdir(parents=True, exist_ok=True)
    url = SAMPLES[kind]
    if kind == "ardupilot":
        cached = sorted(folder.glob("ArduCopter-Replay-*.BIN"))
        if cached:
            return cached[-1]
        with urllib.request.urlopen(url, timeout=30) as r:
            index = r.read().decode("utf-8", "replace")
        # The newest replay-test flight. Its number changes with every autotest run, and most logs
        # under this name are stubs or flights without the IMU data, so look inside.
        for name in sorted(set(re.findall(r'href="(ArduCopter-Replay-\d+\.BIN)"', index)), reverse=True):
            with urllib.request.urlopen(urllib.request.Request(url + name, method="HEAD"), timeout=30) as r:
                if not 5e6 <= int(r.headers.get("Content-Length", 0)) <= 4e7:
                    continue
            target = folder / name
            with urllib.request.urlopen(url + name, timeout=120) as r:
                target.write_bytes(r.read())
            if _replayable(target):
                return target
            target.unlink()
        raise OSError("no ArduCopter replay flight in the autotest index")
    target = folder / url.rsplit("/", 1)[-1]
    if not target.exists():
        with urllib.request.urlopen(url, timeout=120) as r:
            target.write_bytes(r.read())
    return target


def score(directory: Path) -> dict:
    """Kestrel against the autopilot's EKF: RMS position and velocity difference, and NEES of the
    position difference under Kestrel's covariance (3 if Kestrel's sigma matches the gap)."""
    run = euroc.load_replay(directory, directory.name, 1)
    d_p = np.column_stack([run.col(f"e{a}") - run.col(f"p{a}") for a in "xyz"])
    d_v = np.column_stack([run.col(f"ev{a}") - run.col(f"v{a}") for a in "xyz"])
    nees = metrics.position_nees(run)
    lo, hi = metrics.NEES_BOUNDS_3DOF
    horizontal = metrics.horizontal_error(run)
    return {"duration": float(run.col("t")[-1]), "rms_h": float(np.sqrt(np.mean(horizontal ** 2))),
            "max_h": float(horizontal.max()), "rms_v": float(np.sqrt(np.mean(d_p[:, 2] ** 2))),
            "rms_vel": float(np.sqrt(np.mean(np.sum(d_v ** 2, axis=1)))), "anees": float(np.mean(nees)),
            "nees_inside": float(np.mean((nees > lo) & (nees < hi)))}


def evaluate(log: Path, out_root: Path = runner.ROOT / "runs" / "flightlog", modes=("aided", "denied"),
             noise_scale: float = 1.0) -> list[dict]:
    sequence = convert(log, runner.ROOT / "data" / "flightlogs" / Path(log).stem)
    replay = runner.find_sim("kestrel_replay")
    rows = []
    for mode in modes:
        out = out_root / Path(log).stem / f"x{noise_scale:g}" / mode
        subprocess.run([str(replay), str(sequence), "--mode", mode, "--imu-noise-scale", str(noise_scale), "--out", str(out)],
                       check=True, capture_output=True, timeout=600)
        rows.append({"log": Path(log).name, "mode": mode, "imu_noise_scale": noise_scale, **score(out)})
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("log", nargs="?", type=Path, help="a .ulg or .bin file")
    parser.add_argument("--sample", choices=sorted(SAMPLES), action="append", help="fetch and replay a public sample log")
    parser.add_argument("--imu-noise-scale", type=float, nargs="+", default=[1.0], help="one replay per value")
    parser.add_argument("--write", action="store_true", help=f"write the rows to {RESULT_FILE.relative_to(runner.ROOT)}")
    args = parser.parse_args(argv)
    logs = ([args.log] if args.log else []) + [fetch_sample(s) for s in args.sample or []]
    if not logs:
        parser.error("give a log file or --sample")
    rows = [row for log in logs for scale in args.imu_noise_scale for row in evaluate(log, noise_scale=scale)]
    for r in rows:
        print(f"{r['log']:40s} x{r['imu_noise_scale']:<4g} {r['mode']:7s} {r['duration']:6.0f} s  horizontal RMS {r['rms_h']:.2f} m (worst {r['max_h']:.2f})  "
              f"vertical {r['rms_v']:.2f} m  velocity {r['rms_vel']:.2f} m/s  ANEES {r['anees']:.2f}  in band {r['nees_inside']:.0%}")
    if args.write:
        RESULT_FILE.write_text(json.dumps({"rows": rows}, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
