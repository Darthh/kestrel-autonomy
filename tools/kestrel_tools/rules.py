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
        if kind == "equals":
            passed, limit = actual == raw, raw
        elif kind == "fence":
            passed, limit = actual is not None and actual < m["fence_radius"], f"< {m['fence_radius']:g}"
        elif kind == "3sigma":
            bound = 3.0 * m["landing_sigma"]
            passed, limit = actual <= bound, f"<= {bound:.1f}"
        elif kind == "max":
            passed, limit = actual is not None and actual <= float(raw), f"<= {raw}"
        else:
            passed, limit = actual is not None and actual >= float(raw), f">= {raw}"
        checks.append(Check(rule, label, bool(passed), actual, limit))
    return checks


def evaluate_ensemble(runs: list[Run]) -> list[Check]:
    """Checks that need every seed of one scenario, such as filter consistency."""
    checks = []
    for key, raw in runs[0].config.items():
        rule = key.removeprefix("expect_")
        if key.startswith("expect_") and rule in ENSEMBLE_RULES:
            inside = metrics.ensemble_nees(runs)["inside"]
            checks.append(Check(rule, ENSEMBLE_RULES[rule], inside >= float(raw), inside, f">= {raw}"))
    return checks
