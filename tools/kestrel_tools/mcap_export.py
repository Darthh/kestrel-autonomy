"""Export a run as MCAP for Foxglove Studio.

    python -m kestrel_tools.mcap_export runs/nominal/1 -o nominal.mcap
    python -m kestrel_tools.mcap_export --scenario gps_vo_loss --seed 3 -o loss.mcap

Topics (JSON encoding; Foxglove recognises the foxglove.* schemas by name):
  /tf               foxglove.FrameTransform  world -> truth, world -> estimate
  /truth/pose       foxglove.PoseInFrame
  /estimate/pose    foxglove.PoseInFrame
  /scene            foxglove.SceneUpdate     route, fence, no-fly zones, paths, 3-sigma ellipse
  /events           foxglove.Log             decisions and sensor changes
  /telemetry        kestrel.Telemetry        every telemetry column, plus horizontal error and sigma

Kestrel works in NED; Foxglove's 3D panel expects ENU, so x = east, y = north, z = up.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import tempfile
from pathlib import Path

import numpy as np
from mcap.writer import Writer

from . import metrics, runner

WARNING_KINDS = {"rth", "emergency", "gps_rejected", "gps_spoof_detected", "imu_fault", "nav_channel_switch", "yaw_backup", "safety_override"}
PATH_PERIOD = 10.0      # s between cumulative path updates (each carries the whole path so far)
ELLIPSE_PERIOD = 0.5    # s between 3-sigma ellipse updates


def _stamp(t: float) -> dict:
    sec = int(math.floor(t))
    return {"sec": sec, "nsec": int(round((t - sec) * 1e9))}


def _enu(north: float, east: float, down: float) -> dict:
    return {"x": float(east), "y": float(north), "z": float(-down)}


def _yaw_quat(yaw_ned: float) -> dict:
    yaw = math.pi / 2.0 - yaw_ned  # NED yaw (from north, clockwise) -> ENU yaw (from east, counter-clockwise)
    return {"x": 0.0, "y": 0.0, "z": math.sin(yaw / 2.0), "w": math.cos(yaw / 2.0)}


def _line(entity_id: str, t: float, points: list[dict], rgba: tuple, loop: bool = False, thickness: float = 2.0) -> dict:
    return {
        "timestamp": _stamp(t), "frame_id": "world", "id": entity_id, "lifetime": {"sec": 0, "nsec": 0},
        "frame_locked": False, "metadata": [],
        "lines": [{"type": 1 if loop else 0, "pose": {"position": _enu(0, 0, 0), "orientation": {"x": 0, "y": 0, "z": 0, "w": 1}},
                   "thickness": thickness, "scale_invariant": True, "points": points,
                   "color": dict(zip("rgba", rgba)), "colors": [], "indices": []}],
        "arrows": [], "cubes": [], "spheres": [], "cylinders": [], "triangles": [], "texts": [], "models": [],
    }


def _circle(north: float, east: float, radius: float, altitude: float, n: int = 72) -> list[dict]:
    return [_enu(north + radius * math.cos(a), east + radius * math.sin(a), -altitude)
            for a in np.linspace(0.0, 2.0 * math.pi, n, endpoint=False)]


def _ellipse(north: float, east: float, down: float, cov: np.ndarray, n: int = 24) -> list[dict]:
    vals, vecs = np.linalg.eigh(cov)
    axes = vecs * (3.0 * np.sqrt(np.maximum(vals, 0.0)))
    return [_enu(north + p[0], east + p[1], down)
            for p in (axes @ np.array([math.cos(a), math.sin(a)]) for a in np.linspace(0.0, 2.0 * math.pi, n, endpoint=False))]


def export(run: runner.Run, out: Path) -> Path:
    tel = run.telemetry
    t = tel["t"]
    numeric = [k for k in tel if k not in runner.TEXT_COLUMNS]
    err = metrics.horizontal_error(run)
    sig = metrics.horizontal_sigma(run)
    alt = run.summary.get("altitude", 40.0)
    ns = lambda s: int(round(s * 1e9))  # noqa: E731

    with open(out, "wb") as f:
        w = Writer(f)
        w.start(profile="", library="kestrel")
        channels = {}
        for topic, schema in [("/tf", "foxglove.FrameTransform"), ("/truth/pose", "foxglove.PoseInFrame"),
                              ("/estimate/pose", "foxglove.PoseInFrame"), ("/scene", "foxglove.SceneUpdate"),
                              ("/events", "foxglove.Log"), ("/telemetry", "kestrel.Telemetry")]:
            schema_id = w.register_schema(name=schema, encoding="jsonschema",
                                          data=json.dumps({"title": schema, "type": "object"}).encode())
            channels[topic] = w.register_channel(topic=topic, message_encoding="json", schema_id=schema_id)

        def put(topic: str, time: float, msg: dict) -> None:
            w.add_message(channel_id=channels[topic], log_time=ns(time), publish_time=ns(time), data=json.dumps(msg).encode())

        # Static scene: planned route, fence, home, no-fly zones.
        home = tel["px"][0], tel["py"][0]  # the flight starts on its pad
        route = [_enu(n, e, -alt) for n, e in (home, *run.summary.get("waypoints", []), home)]
        static = [_line("route", t[0], route, (0.6, 0.6, 0.6, 1.0), thickness=1.0),
                  _line("fence", t[0], _circle(*home, run.summary.get("fence_radius", 800.0), 0.0), (0.9, 0.3, 0.3, 1.0), loop=True)]
        for i, (n, e, r, *_) in enumerate(run.summary.get("no_fly_zones", [])):
            static.append(_line(f"no_fly_{i}", t[0], _circle(n, e, r, alt), (0.95, 0.45, 0.2, 1.0), loop=True))
        put("/scene", t[0], {"deletions": [], "entities": static})

        next_path, next_ellipse = t[0], t[0]
        for i, ti in enumerate(t):
            truth = _enu(tel["px"][i], tel["py"][i], tel["pz"][i])
            est = _enu(tel["ex"][i], tel["ey"][i], tel["ez"][i])
            for child, pos, yaw in (("truth", truth, tel["yaw"][i]), ("estimate", est, tel["eyaw"][i])):
                put("/tf", ti, {"timestamp": _stamp(ti), "parent_frame_id": "world", "child_frame_id": child,
                                "translation": pos, "rotation": _yaw_quat(yaw)})
            put("/truth/pose", ti, {"timestamp": _stamp(ti), "frame_id": "world", "pose": {"position": truth, "orientation": _yaw_quat(tel["yaw"][i])}})
            put("/estimate/pose", ti, {"timestamp": _stamp(ti), "frame_id": "world", "pose": {"position": est, "orientation": _yaw_quat(tel["eyaw"][i])}})
            row = {k: (float(tel[k][i]) if np.isfinite(tel[k][i]) else None) for k in numeric}
            row.update(horizontal_error=float(err[i]), horizontal_sigma=float(sig[i]),
                       **{k: str(tel[k][i]) for k in runner.TEXT_COLUMNS if k in tel})
            put("/telemetry", ti, row)
            if ti >= next_ellipse:
                next_ellipse += ELLIPSE_PERIOD
                cov = np.array([[tel["pxx"][i], tel["pxy"][i]], [tel["pxy"][i], tel["pyy"][i]]])
                put("/scene", ti, {"deletions": [], "entities": [
                    _line("uncertainty", ti, _ellipse(tel["ex"][i], tel["ey"][i], tel["ez"][i], cov), (0.95, 0.45, 0.2, 0.9), loop=True)]})
            if ti >= next_path or i == len(t) - 1:
                next_path += PATH_PERIOD
                put("/scene", ti, {"deletions": [], "entities": [
                    _line("truth_path", ti, [_enu(tel["px"][j], tel["py"][j], tel["pz"][j]) for j in range(i + 1)], (0.15, 0.49, 0.88, 1.0)),
                    _line("estimate_path", ti, [_enu(tel["ex"][j], tel["ey"][j], tel["ez"][j]) for j in range(i + 1)], (0.96, 0.45, 0.19, 1.0))]})

        for e in run.events:
            put("/events", e["t"], {"timestamp": _stamp(e["t"]), "level": 3 if e["kind"] in WARNING_KINDS or e["kind"].endswith("_lost") else 2,
                                    "message": f"{e['kind']}: {e['detail']}" if e["detail"] else e["kind"],
                                    "name": "kestrel", "file": "", "line": 0})
        w.finish()
    return out


def export_sensor_only(run: runner.Run, out: Path, scoring_out: Path | None = None, *,
                       calibration: dict | None = None, imu_samples: np.ndarray | None = None,
                       vo_samples: np.ndarray | None = None, gnss_obs: list[dict] | None = None) -> Path:
    """Export raw observations only (no truth, estimate, events or fault labels); write truth/labels separately.

    The caller passes the samples: main() takes the IMU's from a flight that was recorded with kestrel_sim --sensors."""
    if not any(s is not None and len(s) for s in (imu_samples, vo_samples, gnss_obs)):
        raise ValueError("no sensor samples to write: fly with kestrel_sim --sensors, or pass imu_samples, vo_samples or gnss_obs to export_sensor_only()")
    tel = run.telemetry
    t = tel["t"]
    ns = lambda s: int(round(float(s) * 1e9))  # noqa: E731
    with open(out, "wb") as f:
        w = Writer(f)
        w.start(profile="", library="kestrel-sensor-only")
        channels = {}
        for topic, schema in [("/calibration", "kestrel.Calibration"), ("/imu", "kestrel.ImuSample"),
                              ("/vo", "kestrel.VoSample"), ("/gnss", "kestrel.GnssObs")]:
            schema_id = w.register_schema(name=schema, encoding="jsonschema",
                                          data=json.dumps({"title": schema, "type": "object"}).encode())
            channels[topic] = w.register_channel(topic=topic, message_encoding="json", schema_id=schema_id)

        def put(topic: str, time: float, msg: dict) -> None:
            w.add_message(channel_id=channels[topic], log_time=ns(time), publish_time=ns(time), data=json.dumps(msg).encode())

        calib = calibration or {"frame": "NED", "units": "SI", "scenario": run.scenario}
        put("/calibration", float(t[0]) if len(t) else 0.0, calib)
        if imu_samples is not None:
            for row in np.asarray(imu_samples, dtype=float):
                put("/imu", float(row[0]), {"t": float(row[0]), "gyro": [float(v) for v in row[1:4]],
                                            "accel": [float(v) for v in row[4:7]]})
        if vo_samples is not None:
            for row in np.asarray(vo_samples, dtype=float):
                put("/vo", float(row[0]), {"t": float(row[0]), "v": [float(v) for v in row[1:4]]})
        for obs in gnss_obs or ():
            put("/gnss", float(obs.get("t", 0.0)), obs)
        w.finish()

    if scoring_out is not None:
        scoring = {
            "sensor_mcap_sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
            "scenario": run.scenario,
            "seed": run.seed,
            "truth": {k: [float(v) for v in tel[k]] for k in ("t", "px", "py", "pz", "vx", "vy", "vz", "yaw") if k in tel},
            "fault_events": run.events,
            "outcome": run.summary.get("outcome"),
        }
        scoring_out.write_text(json.dumps(scoring, indent=2) + "\n", encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export a Kestrel run as MCAP for Foxglove.")
    parser.add_argument("run_dir", nargs="?", type=Path, help="a folder written by kestrel_sim")
    parser.add_argument("--scenario", help="run this scenario first instead of reading run_dir")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--sensor-only", action="store_true", help="only the raw IMU samples of a run folder that kestrel_sim --sensors wrote, without truth, estimate or events")
    parser.add_argument("--scoring-out", type=Path, help="separate JSON for truth and fault labels")
    parser.add_argument("-o", "--out", type=Path)
    args = parser.parse_args(argv)
    if args.scenario:
        with tempfile.TemporaryDirectory(prefix="kestrel-mcap-") as tmp:
            run = runner.run(args.scenario, args.seed, Path(tmp))
    elif args.run_dir:
        run = runner.load_run(args.run_dir)
    else:
        parser.error("give a run folder or --scenario")
    out = args.out or Path(f"{run.scenario}_{run.seed}.mcap")
    if args.sensor_only:
        recorded = args.run_dir / "sensors/mav0/imu0/data.csv" if args.run_dir else None
        imu = np.loadtxt(recorded, delimiter=",", ndmin=2) * [1e-9, 1, 1, 1, 1, 1, 1] if recorded and recorded.is_file() else None
        try:
            export_sensor_only(run, out, args.scoring_out, imu_samples=imu)
        except ValueError as e:
            parser.error(str(e))
    else:
        export(run, out)
    print(f"wrote {out} ({out.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
