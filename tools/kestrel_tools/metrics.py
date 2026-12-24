"""Navigation and mission metrics for one run, computed from its telemetry and events."""

from __future__ import annotations

import math

import numpy as np

from .runner import Run, windows

# Two-sided 95 % bounds of a chi-square variable with 3 degrees of freedom: a consistent
# filter's 3-D position NEES should land inside them about 95 % of the time.
NEES_BOUNDS_3DOF = (0.216, 9.348)


def horizontal_error(run: Run) -> np.ndarray:
    return np.hypot(run.col("ex") - run.col("px"), run.col("ey") - run.col("py"))


def horizontal_sigma(run: Run) -> np.ndarray:
    return np.sqrt(run.col("pxx") + run.col("pyy"))


def position_nees(run: Run) -> np.ndarray:
    """Normalized estimation error squared, e' P^-1 e, of the 3-D position at each sample."""
    t = run.telemetry
    e = np.stack([t["ex"] - t["px"], t["ey"] - t["py"], t["ez"] - t["pz"]], axis=1)
    P = np.empty((len(e), 3, 3))
    P[:, 0, 0], P[:, 1, 1], P[:, 2, 2] = t["pxx"], t["pyy"], t["pzz"]
    P[:, 0, 1] = P[:, 1, 0] = t["pxy"]
    P[:, 0, 2] = P[:, 2, 0] = t["pxz"]
    P[:, 1, 2] = P[:, 2, 1] = t["pyz"]
    return np.einsum("ni,ni->n", e, np.linalg.solve(P, e[..., None])[..., 0])


def chi2_quantile(z: float, dof: int) -> float:
    """Chi-square quantile for the standard-normal quantile z (Wilson-Hilferty; good for dof >= 3)."""
    return dof * (1.0 - 2.0 / (9.0 * dof) + z * math.sqrt(2.0 / (9.0 * dof))) ** 3


def ensemble_nees(runs: list[Run]) -> dict:
    """Average NEES across N runs of one scenario at each time step (Bar-Shalom's ANEES test).

    One run's NEES samples are correlated in time, so a single run says little about
    consistency. Averaged over N independent runs, N * ANEES is chi-square with 3N dof.
    """
    n = min(len(r.col("t")) for r in runs)
    anees = np.mean([position_nees(r)[:n] for r in runs], axis=0)
    dof = 3 * len(runs)
    lo, hi = chi2_quantile(-1.95996, dof) / len(runs), chi2_quantile(1.95996, dof) / len(runs)
    return {
        "t": runs[0].col("t")[:n],
        "anees": anees,
        "bounds": (lo, hi),
        "inside": float(np.mean((anees > lo) & (anees < hi))),
        "mean": float(np.mean(anees)),
    }


def swarm_metrics(data: dict) -> dict:
    """Coverage and re-auction results of one kestrel_swarm run (its swarm.json)."""
    done_by = data["lane_done_by"]
    failed = {a["id"]: a["failed_at"] for a in data["agent_runs"] if a["failed_at"] is not None}
    # Lanes a failed agent still held when it went silent, later finished by someone else.
    reassigned = set()
    for agent, failed_at in failed.items():
        held = [lanes for t, who, lanes in data["assignments"] if who == agent and t <= failed_at]
        if held:
            reassigned |= {lane for lane in held[-1] if done_by[lane] not in (-1, agent)}
    finished = [t for t in data["lane_done_at"] if t >= 0]
    runs = data["agent_runs"]
    # Ground-vehicle tracking: error of each track against a vehicle while drones are tasked
    # (from 60 s, once they are up, until the first heads home). Tracks carry no identity, so
    # every second they are matched to vehicles one to one, nearest first.
    until = data.get("tracking_until", float("inf"))
    logs = data.get("targets", [])
    errors = []
    for q in range(len(logs[0]) if logs else 0):
        if not 60.0 <= logs[0][q][0] <= until:
            continue
        d = np.array([[np.hypot(tr[q][3] - v[q][1], tr[q][4] - v[q][2]) for v in logs] for tr in logs])
        used_tr, used_v = set(), set()
        for flat in np.argsort(d, axis=None, kind="stable"):
            i, j = divmod(int(flat), len(logs))
            if i not in used_tr and j not in used_v:
                used_tr.add(i)
                used_v.add(j)
                errors.append(d[i, j])
    track_err = np.array(errors)
    alerts = {}  # daa_alerts: s at each level, and the shortest warning of any encounter that raised or needed it
    for k, level in enumerate(("preventive", "corrective", "warning")):
        leads = [e["lead"][k] for e in data.get("encounters", []) if e["lead"][k] is not None]
        alerts |= {f"{level}_time": data["alert_time"][k] if "alert_time" in data else None, f"{level}_lead": min(leads, default=None)}
    return {
        "track_error_mean": float(track_err.mean()) if track_err.size else None,
        "custody": float(np.mean(track_err < 20.0)) if track_err.size else None,
        "min_separation": data.get("min_separation"),
        "intruder_miss": data.get("intruder_miss"),
        "well_clear_lost": data.get("well_clear_lost"),
        **alerts,
        "link_delivery": data.get("link_delivery"),
        "max_nav_error": max((a.get("max_error", 0.0) for a in runs), default=0.0),
        "agents_completed": sum(a["outcome"] == "completed" for a in runs) / len(runs),
        "nav_degraded": sum(a["outcome"] == "rth:nav_degraded" for a in runs),
        "shot_down": sum(a["outcome"] == "shot_down" for a in runs),
        "range_fusions": sum(a.get("range_fusions", 0) for a in runs),
        "lanes": len(done_by),
        "lanes_completed": sum(a >= 0 for a in done_by) / len(done_by),
        "duplicate_lanes": data["duplicate_lanes"],
        "reassigned": len(reassigned),
        "coverage_time": max(finished) if len(finished) == len(done_by) else None,
        "outcomes": {a["id"]: a["outcome"] for a in data["agent_runs"]},
    }


def sar_metrics(summary: dict) -> dict:
    """Match confirmed tracks to true targets (nearest first, one to one), within 20 m or,
    for people who may have walked on since they were seen, the track's own 3 sigma."""
    targets = np.array(summary.get("sar_targets", []), dtype=float).reshape(-1, 2)
    tracks = np.array(summary.get("sar_tracks", []), dtype=float).reshape(-1, 4)
    if not len(targets):
        return {}
    pairs = sorted((np.hypot(*(tr[:2] - tg)), i, j) for i, tr in enumerate(tracks) for j, tg in enumerate(targets))
    used_tr, used_tg, errors, within = set(), set(), [], []
    for d, i, j in pairs:
        if d > max(20.0, 3.0 * tracks[i][2]) or i in used_tr or j in used_tg:
            continue
        used_tr.add(i)
        used_tg.add(j)
        errors.append(d)
        within.append(d <= 3.0 * tracks[i][2])
    return {
        "targets_found": len(used_tg) / len(targets),
        "false_tracks": len(tracks) - len(used_tr),
        "geolocation_error_max": max(errors) if errors else None,
        "geolocation_error_mean": float(np.mean(errors)) if errors else None,
        "geolocation_within_3sigma": float(np.mean(within)) if within else None,
    }


def ship_metrics(ship: dict | None) -> dict:
    """Touchdown on a ship's deck: where, how hard, how tilted, after how many wave-offs."""
    if not ship:
        return {"on_deck": None, "touchdown_speed": None, "touchdown_tilt_deg": None, "wave_offs": None}
    landed = ship["touched_down"]
    return {
        "on_deck": bool(ship["on_deck"]) and landed,
        "touchdown_speed": float(ship["rel_speed"]) if landed else None,
        "touchdown_tilt_deg": float(ship["tilt_deg"]) if landed else None,
        "wave_offs": int(ship["wave_offs"]),
    }


def payload_metrics(run: Run) -> dict:
    """A slung load's delivery: where it came down against the deliver skill's drop point."""
    p = run.summary.get("payload")
    if not p:
        return {"payload_delivered": None, "drop_error": None, "max_swing_deg": None, "release_swing_deg": None}
    args = [float(v) for v in run.config.get("skill_args", "").split()]
    landed = bool(p["released"] and p["landed"])
    return {
        "payload_delivered": landed,
        "drop_error": float(np.hypot(p["landed_at"][0] - args[0], p["landed_at"][1] - args[1])) if landed and len(args) >= 2 else None,
        "max_swing_deg": float(p["max_swing_deg"]),
        "release_swing_deg": float(p["release_swing_deg"]) if p["released"] else None,
    }


def touchdown_metrics(summary: dict) -> dict:
    """What the drone really came down on: open ground, a road, water, a building ... None while it never came down."""
    down = summary.get("came_down") or {}
    return {
        "touchdown_on": down.get("on"),
        "touchdown_room": down.get("room"),
        "touchdown_slope_deg": down.get("slope_deg"),
    }


def first_event(run: Run, kind: str) -> dict | None:
    return next((e for e in run.events if e["kind"] == kind), None)


def _delay(event: dict | None, start: float | None) -> float | None:
    # A premature alarm is a failed timing check, even if another alarm follows.
    return event["t"] - start if event and start is not None and event["t"] >= start else None


def _rms(x: np.ndarray) -> float | None:
    return float(np.sqrt(np.mean(np.square(x)))) if len(x) else None


def _max(x: np.ndarray) -> float | None:
    return float(np.max(x)) if len(x) else None


def compute(run: Run) -> dict:
    t = run.col("t")
    err = horizontal_error(run)
    sigma = horizontal_sigma(run)
    gps = run.col("gps") > 0.5
    nees = position_nees(run)
    lo, hi = NEES_BOUNDS_3DOF
    yaw_err = np.degrees(np.angle(np.exp(1j * (run.col("eyaw") - run.col("yaw")))))

    in_glitch = np.zeros_like(t, dtype=bool)
    for start, end in windows(run.config, "gps_glitches"):
        in_glitch |= (t >= start) & (t < end)

    airborne = -run.col("pz") > 2.0
    wind_err = np.hypot(run.col("wn") - run.col("twn"), run.col("we") - run.col("twe"))[airborne] if "wn" in run.telemetry else np.array([])
    spoof_detected = first_event(run, "gps_spoof_detected")
    spoof_windows = windows(run.config, "gps_spoofs")
    imu_fault = first_event(run, "imu_fault")
    motor_failed = first_event(run, "motor_failure")
    motor_detected = first_event(run, "motor_failure_detected")
    gyro_windows = windows(run.config, "gyro_stuck")
    imu_windows = gyro_windows + windows(run.config, "gyro_offsets")

    # Closest the true path came to the edge of any no-fly zone active at that moment (negative = inside).
    clearance = []
    for north, east, radius, active_from, *until in run.summary.get("no_fly_zones", []):
        active = t >= active_from
        if until and until[0] is not None:  # legacy summaries had only a start time
            active &= t < until[0]
        if active.any():
            clearance.append(np.min(np.hypot(run.col("px") - north, run.col("py") - east)[active]) - radius)

    rth = first_event(run, "rth")
    rth_time = rth["t"] if rth else None
    link_lost = first_event(run, "link_lost")
    vo_lost = first_event(run, "vo_lost")

    ship = run.summary.get("ship")
    home = [float(v) for v in run.config.get("home", "0 0").split()]  # the launch pad, north east
    landing_error = run.summary.get("landing_error")
    # Older summaries only recorded touchdown for ships. Require a landing event for those runs.
    if "landing_error" not in run.summary and first_event(run, "landed"):
        if ship:
            landing_error = float(ship["deck_offset"]) if ship["touched_down"] else None
        else:
            landing_error = math.hypot(run.col("px")[-1] - home[0], run.col("py")[-1] - home[1])
    return {
        **ship_metrics(ship),
        **payload_metrics(run),
        **touchdown_metrics(run.summary),
        "outcome": run.summary["outcome"],
        "end_time": float(run.summary["end_time"]),
        "rmse_h": _rms(err),
        "rmse_h_gps": _rms(err[gps]),
        "max_err": _max(err),
        "max_err_denied": _max(err[~gps]),
        "gps_denied_time": round(float(np.diff(t, append=run.summary["end_time"])[~gps].sum()), 9),
        "max_err_glitch": _max(err[in_glitch]),
        "max_err_v": _max(np.abs(run.col("ez") - run.col("pz"))),
        "yaw_max_err_deg": _max(np.abs(yaw_err)),
        "wind_rmse": _rms(wind_err[-600:]),  # last 60 s airborne, after the estimate has settled
        "spoof_detect_delay": _delay(spoof_detected, spoof_windows[0][0] if spoof_windows else None),
        "imu_fault_delay": _delay(imu_fault, gyro_windows[0][0] if gyro_windows else None),
        "nav_switch_delay": _delay(first_event(run, "nav_channel_switch"), min(w[0] for w in imu_windows) if imu_windows else None),
        "motor_fdi_delay": _delay(motor_detected, motor_failed["t"] if motor_failed else None),
        # Details start "rotor <i> ...".
        "motor_isolated_right": bool(motor_failed and motor_detected and motor_failed["detail"].split()[1] == motor_detected["detail"].split()[1]),
        "motor_false_alarms": sum(1 for e in run.events if e["kind"] == "motor_failure_detected" and (not motor_failed or e["t"] < motor_failed["t"])),
        "event_kinds": sorted({e["kind"] for e in run.events}),
        "nfz_clearance": float(min(clearance)) if clearance else None,
        "safety_overrides": int(run.summary.get("safety_overrides", 0)),
        **sar_metrics(run.summary),
        "max_sigma_h": _max(sigma),
        "nees_mean": float(np.mean(nees)),
        "nees_in_bounds": float(np.mean((nees > lo) & (nees < hi))),
        "within_3sigma": float(np.mean(err <= 3.0 * sigma)),
        "yaw_rmse_deg": _rms(yaw_err),
        "landing_error": landing_error,
        "landing_sigma": float(sigma[-1]) if landing_error is not None else None,
        "max_range": _max(np.hypot(run.col("px") - home[0], run.col("py") - home[1])),
        "fence_radius": float(run.summary["fence_radius"]),
        "min_battery": float(np.min(run.col("battery"))),
        "rth_reason": rth["detail"].split(":")[0] if rth else None,
        "rth_time": rth_time,
        "rth_after_link_loss": _delay(rth, link_lost["t"] if link_lost else None),
        "rth_after_vo_loss": _delay(rth, vo_lost["t"] if vo_lost else None),
        "gps_rejections": sum(e["kind"] == "gps_rejected" for e in run.events),
        "waypoints_reached": sum(e["kind"] == "waypoint" for e in run.events),
        "waypoints_total": len(run.summary["waypoints"]),
    }
