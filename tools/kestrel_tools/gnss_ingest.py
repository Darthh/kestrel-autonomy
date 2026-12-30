"""Ingest real GNSS observations (RINEX 3, Android GnssLogger CSV, UrbanNav CSV) into sensor-only MCAP."""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path

from mcap.writer import Writer

SPEED_OF_LIGHT = 299792458.0
# Android's ConstellationType: the satellite's letter, what to take off Android's number for it, and how many seconds its
# time of week is behind GPS time. Not read: GLONASS (3), whose time of day needs the leap seconds, and SBAS (2).
CONSTELLATIONS = {1: ("G", 0, 0), 4: ("J", 192, 0), 5: ("C", 0, 14), 6: ("E", 0, 0), 7: ("I", 0, 0)}


def parse_rinex3_obs(path: Path) -> list[dict]:
    """Parse RINEX 3.x epoch headers and pseudorange+Doppler rows of every system (minimal dependency-free reader).

    One pseudorange per satellite: its lowest band, and there the first code by letter (C1C, C1X, C2I, C5X)."""
    obs_types: dict[str, list[str]] = {}
    records: list[dict] = []
    in_header = True
    current_t = 0.0
    t0: float | None = None
    last_sys = ""
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if in_header:
            if "SYS / # / OBS TYPES" in line:
                sys_id = line[0].strip() or last_sys
                last_sys = sys_id
                tokens = line[7:60].split()
                obs_types.setdefault(sys_id, []).extend(tokens)
            elif "END OF HEADER" in line:
                in_header = False
            continue
        if line.startswith(">"):
            parts = line[1:].split()
            if len(parts) >= 6:
                sec = float(parts[5])
                sec_i = int(sec)
                dt = datetime(int(parts[0]), int(parts[1]), int(parts[2]), int(parts[3]), int(parts[4]),
                              sec_i, tzinfo=timezone.utc).timestamp() + (sec - sec_i)
                if t0 is None:
                    t0 = dt
                current_t = dt - t0
            continue
        if len(line) < 19:
            continue
        sat = line[:3].strip()
        types = obs_types.get(line[0], [])
        vals: dict[str, float] = {}
        for idx, code in enumerate(types):
            start = 3 + 16 * idx
            chunk = line[start: start + 14].strip()
            if chunk:
                try:
                    vals[code] = float(chunk)
                except ValueError:
                    pass
        code = min((c for c in vals if c.startswith("C") and vals[c]), default=None)
        if code is not None:
            records.append({"t": current_t, "sat": sat, "code": code, "pseudorange_m": vals[code],
                            "doppler_hz": vals.get("D" + code[1:]), "cn0_dbhz": vals.get("S" + code[1:])})
    return records


def parse_gnsslogger_raw(path: Path) -> list[dict]:
    """Parse Android GnssLogger CSV 'Raw' rows into pseudorange + Cn0 records."""
    records: list[dict] = []
    t0: int | None = None
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not line.startswith("Raw,"):
            continue
        parts = line.split(",")
        try:
            # Whole numbers: FullBiasNanos is about 1.4e18, where a float is up to 128 ns off, 38 m of range.
            time_ns = int(parts[2])
            full_bias_ns = int(parts[5])
            svid = int(parts[11])
            rx_t_ns = int(parts[14])
            cn0 = float(parts[16])
            letter, first, behind_s = CONSTELLATIONS[int(parts[28])]
        except (ValueError, IndexError, KeyError):
            continue
        if t0 is None:
            t0 = time_ns
        week_ns = 604800 * 10**9
        dt_ns = (time_ns - full_bias_ns - behind_s * 10**9 - rx_t_ns) % week_ns
        pr_m = dt_ns * 1e-9 * SPEED_OF_LIGHT
        if not (15_000_000.0 <= pr_m <= 45_000_000.0):
            continue
        records.append({"t": (time_ns - t0) * 1e-9, "sat": f"{letter}{svid - first:02d}", "pseudorange_m": pr_m, "cn0_dbhz": cn0})
    return records


def parse_urbannav_csv(path: Path) -> list[dict]:
    """Parse UrbanNav-style CSV with columns t, prn, pseudorange_m (optional doppler_hz, cn0_dbhz)."""
    records: list[dict] = []
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            records.append({
                "t": float(row["t"]),
                "sat": str(row.get("sat") or f"G{int(row['prn']):02d}"),
                "pseudorange_m": float(row["pseudorange_m"]),
                "doppler_hz": float(row["doppler_hz"]) if row.get("doppler_hz") else None,
                "cn0_dbhz": float(row["cn0_dbhz"]) if row.get("cn0_dbhz") else None,
            })
    return records


def write_gnss_mcap(records: list[dict], out_path: Path, *, source: str = "gnss_ingest") -> Path:
    """Write parsed GNSS observations into a truth-free sensor-only MCAP (/gnss)."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as f:
        w = Writer(f)
        w.start(profile="", library=source)
        schema_id = w.register_schema(name="kestrel.GnssObs", encoding="jsonschema",
                                      data=json.dumps({"title": "kestrel.GnssObs", "type": "object"}).encode())
        chan = w.register_channel(topic="/gnss", message_encoding="json", schema_id=schema_id)
        for rec in records:
            ns = max(0, int(round(float(rec["t"]) * 1e9)))
            w.add_message(channel_id=chan, log_time=ns, publish_time=ns, data=json.dumps(rec).encode())
        w.finish()
    return out_path
