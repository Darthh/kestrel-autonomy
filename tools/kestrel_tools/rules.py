"""Pass/fail checks. Every `expect_<rule> = <limit>` line in a scenario file is one check."""

from __future__ import annotations

from dataclasses import dataclass

from . import metrics
from .runner import Run

# rule -> (label, metric, comparison). "max": metric <= limit, "min": metric >= limit.
RULES = {
    "outcome": ("Mission outcome", "outcome", "equals"),
    "landing_error_max": ("Landing distance from home (m)", "landing_error", "max"),
    "rmse_max": ("Horizontal RMSE with GPS (m)", "rmse_h_gps", "max"),
    "denied_error_max": ("Worst horizontal error without GPS (m)", "max_err_denied", "max"),
    "glitch_error_max": ("Worst horizontal error during GPS glitch (m)", "max_err_glitch", "max"),
    "rth_after_link_loss_max": ("Return-home decision after link loss (s)", "rth_after_link_loss", "max"),
    "rth_after_vo_loss_max": ("Return-home decision after VO loss (s)", "rth_after_vo_loss", "max"),
    "min_battery": ("Lowest battery level (%)", "min_battery", "min"),
    "fence_respected": ("Furthest true distance from home (m)", "max_range", "fence"),
    "landing_within_3sigma": ("Landing error within 3-sigma", "landing_error", "3sigma"),
    "max_error_max": ("Worst horizontal error (m)", "max_err", "max"),
    "rmse_all_max": ("Horizontal RMSE, whole flight (m)", "rmse_h", "max"),
    "rmse_all_min": ("Horizontal RMSE, attack had an effect (m)", "rmse_h", "min"),
    "max_error_min": ("Worst horizontal error, attack had an effect (m)", "max_err", "min"),
    "vertical_error_max": ("Worst vertical error (m)", "max_err_v", "max"),
    "yaw_error_max_deg": ("Worst yaw error (deg)", "yaw_max_err_deg", "max"),
    "wind_error_max": ("Wind estimate RMS error (m/s)", "wind_rmse", "max"),
    "spoof_detected_within": ("Spoofing detected after it started (s)", "spoof_detect_delay", "max"),
    "imu_fault_within": ("IMU fault detected after it started (s)", "imu_fault_delay", "max"),
    "nav_switch_within": ("Changed over to a spare navigation channel after the IMU fault (s)", "nav_switch_delay", "max"),
    "motor_fdi_within": ("Failed rotor isolated from the IMU after it failed (s)", "motor_fdi_delay", "max"),
    "motor_isolated": ("The rotor isolated is the one that failed", "motor_isolated_right", "true"),
    "payload_delivered": ("Slung load released and on the ground", "payload_delivered", "true"),
    "drop_error_max": ("Load's landing point from the drop point (m)", "drop_error", "max"),
    "max_swing_max_deg": ("Worst cable angle in flight while carrying (deg)", "max_swing_deg", "max"),
    "release_swing_max_deg": ("Cable angle at the release (deg)", "release_swing_deg", "max"),
    "motor_false_alarms_max": ("Rotor failures detected before any happened", "motor_false_alarms", "max"),
    "events": ("Events that must occur", "event_kinds", "contains"),
    "nfz_respected": ("Closest approach to a no-fly zone edge (m)", "nfz_clearance", "positive"),
    "targets_found_min": ("Share of people found", "targets_found", "min"),
    "false_tracks_max": ("Confirmed tracks with nobody there", "false_tracks", "max"),
    "geolocation_error_max": ("Worst target-location error (m)", "geolocation_error_max", "max"),
    "geolocation_within_3sigma": ("Target errors inside the tracker's 3-sigma", "geolocation_within_3sigma", "min"),
    "gps_denied_time_max": ("Time without GPS (s)", "gps_denied_time", "max"),
    "gps_denied_time_min": ("Time without GPS, jammer in the way (s)", "gps_denied_time", "min"),
    "touchdown_on": ("What it came down on", "touchdown_on", "equals"),
    "touchdown_room_min": ("Nearest building where it came down (m)", "touchdown_room", "min"),
    "touchdown_slope_max_deg": ("Slope of the ground it came down on (deg)", "touchdown_slope_deg", "max"),
    "landed_on_deck": ("Came down on the ship's deck", "on_deck", "true"),
    "touchdown_speed_max": ("Touchdown speed relative to the deck (m/s)", "touchdown_speed", "max"),
    "touchdown_tilt_max_deg": ("Deck tilt at touchdown (deg)", "touchdown_tilt_deg", "max"),
    "wave_offs_max": ("Wave-offs before landing", "wave_offs", "max"),
}

# Checks on all seeds of a scenario together.
ENSEMBLE_RULES = {
    "anees_in_bounds_min": "Share of time ensemble NEES is inside its 95 % bounds",
}


@dataclass
class Check:
    rule: str
    label: str
    passed: bool
    actual: object
    limit: str
    margin: float = 0.0  # how far inside the limit, relative to it: negative means failed


    def __str__(self) -> str:
        actual = f"{self.actual:.2f}" if isinstance(self.actual, float) else str(self.actual)
        return f"{'PASS' if self.passed else 'FAIL'}  {self.label}: {actual} (limit {self.limit})"


def evaluate(run: Run, m: dict | None = None) -> list[Check]:
    """Checks every expectation in the run's scenario file. Unknown expect_ keys raise."""
    m = m if m is not None else metrics.compute(run)
    checks = []
    for key, raw in run.config.items():
        if not key.startswith("expect_"):
            continue
        rule = key.removeprefix("expect_")
        if rule in ENSEMBLE_RULES:
            continue
        if rule not in RULES:
            raise KeyError(f"{run.scenario}.cfg: unknown expectation '{key}'")
        label, metric, kind = RULES[rule]
        actual = m[metric]
        margin = None  # pass/fail checks get +1 or -1 below
        if kind == "equals":
            passed, limit = actual == raw, raw
        elif kind == "contains":
            wanted = [w.strip() for w in raw.split(",") if w.strip()]
            missing = [w for w in wanted if w not in actual]
            passed, limit, actual = not missing, raw, ("missing " + ", ".join(missing)) if missing else "all present"
        elif kind == "true":
            passed, limit = actual is True, "true"
        elif kind == "fence":
            passed, limit = actual is not None and actual < m["fence_radius"], f"< {m['fence_radius']:g}"
            margin = _relative(m["fence_radius"] - actual, m["fence_radius"]) if actual is not None else None
        elif kind == "positive":
            passed, limit = actual is not None and actual > 0.0, "> 0 (never inside)"
            margin = _relative(actual, 10.0) if actual is not None else None
        elif kind == "3sigma":
            if actual is None:
                passed, limit = False, "requires landing"
            else:
                bound = 3.0 * m["landing_sigma"]
                passed, limit = actual <= bound, f"<= {bound:.1f}"
                margin = _relative(bound - actual, bound)
        elif kind == "max":
            passed, limit = actual is not None and actual <= float(raw), f"<= {raw}"
            margin = _relative(float(raw) - actual, float(raw)) if actual is not None else None
        else:
            passed, limit = actual is not None and actual >= float(raw), f">= {raw}"
            margin = _relative(actual - float(raw), float(raw)) if actual is not None else None
        if kind in {"true", "fence", "positive", "3sigma"}:
            expected = raw.strip().lower()
            if expected not in {"yes", "no", "true", "false", "1", "0"}:
                raise ValueError(f"{key} expects a boolean, got {raw!r}")
            if actual is not None and expected in {"no", "false", "0"}:
                passed = not passed
                limit = "false" if kind == "true" else f"not ({limit})"
                margin = -margin if margin is not None else None
        if margin is None:
            margin = 1.0 if passed else -1.0
        else:  # exactly on the limit: the sign follows pass or fail
            margin = max(margin, 0.0) if passed else min(margin, -1e-9)
        checks.append(Check(rule, label, bool(passed), actual, limit, margin))
    return checks


def _relative(slack: float, limit: float) -> float:
    """Slack as a share of the limit (at least 1 unit), so different checks compare."""
    return float(slack) / max(abs(float(limit)), 1.0)


def robustness(checks: list[Check]) -> float:
    """The smallest margin of a run's checks: below zero, at least one failed."""
    return min((c.margin for c in checks), default=float("inf"))


SWARM_RULES = {
    "lanes_completed": ("Share of lanes completed", "lanes_completed", "min"),
    "duplicate_lanes_max": ("Lanes flown twice", "duplicate_lanes", "max"),
    "duplicate_lanes_min": ("Lanes flown twice", "duplicate_lanes", "min"),
    "coverage_time_max": ("Time until every lane was done (s)", "coverage_time", "max"),
    "reassigned_min": ("Lanes re-auctioned after a failure", "reassigned", "min"),
    "min_separation_min": ("Closest two airborne drones came (m)", "min_separation", "min"),
    "intruder_miss_min": ("Closest the non-cooperative intruder came to a drone (m)", "intruder_miss", "min"),
    "intruder_miss_max": ("Closest the non-cooperative intruder came to a drone (m)", "intruder_miss", "max"),
    "well_clear_lost_max": ("Time drones spent inside the intruder's well-clear volume (s)", "well_clear_lost", "max"),
    "preventive_lead_min": ("Shortest preventive alert before closest approach (s)", "preventive_lead", "min"),
    "corrective_lead_min": ("Shortest corrective alert before closest approach (s)", "corrective_lead", "min"),
    "warning_lead_min": ("Shortest warning alert before closest approach (s)", "warning_lead", "min"),
    "link_delivery_min": ("Share of swarm messages delivered (link budget)", "link_delivery", "min"),
    "link_delivery_max": ("Share of swarm messages delivered (link budget)", "link_delivery", "max"),
    "max_nav_error_max": ("Worst navigation error of any drone (m)", "max_nav_error", "max"),
    "max_nav_error_min": ("Worst navigation error of any drone (m)", "max_nav_error", "min"),
    "completed_min": ("Share of drones that completed", "agents_completed", "min"),
    "nav_degraded_min": ("Drones that turned home for navigation", "nav_degraded", "min"),
    "shot_down_max": ("Drones shot down", "shot_down", "max"),
    "shot_down_min": ("Drones shot down", "shot_down", "min"),
    "range_fusions_min": ("Inter-drone ranges fused", "range_fusions", "min"),
    "custody_min": ("Share of time each vehicle's track is within 20 m", "custody", "min"),
    "track_error_mean_max": ("Mean track error (m)", "track_error_mean", "max"),
}


def evaluate_swarm(data: dict, m: dict | None = None) -> list[Check]:
    """Checks a kestrel_swarm run against its scenario's expect_ lines."""
    m = m if m is not None else metrics.swarm_metrics(data)
    checks = []
    for key, raw in data["config"].items():
        if not key.startswith("expect_"):
            continue
        rule = key.removeprefix("expect_")
        if rule not in SWARM_RULES:
            raise KeyError(f"{data['scenario']}.cfg: unknown swarm expectation '{key}'")
        label, metric, kind = SWARM_RULES[rule]
        actual = m[metric]
        # A metric with no samples (None) fails its check instead of crashing the comparison.
        passed = actual is not None and (actual <= float(raw) if kind == "max" else actual >= float(raw))
        checks.append(Check(rule, label, bool(passed), actual, ("<= " if kind == "max" else ">= ") + raw))
    return checks


def evaluate_ensemble(runs: list[Run], ensemble: dict | None = None) -> list[Check]:
    """Checks that need every seed of one scenario, such as filter consistency."""
    checks = []
    for key, raw in runs[0].config.items():
        rule = key.removeprefix("expect_")
        if key.startswith("expect_") and rule in ENSEMBLE_RULES:
            inside = (ensemble if ensemble is not None else metrics.ensemble_nees(runs))["inside"]
            checks.append(Check(rule, ENSEMBLE_RULES[rule], inside >= float(raw), inside, f">= {raw}"))
    return checks
