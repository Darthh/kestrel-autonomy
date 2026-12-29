"""FlightBench-style quantitative scene difficulty descriptors from a scenario config."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from . import runner


def _parse_buildings(text: str) -> list[tuple[float, float, list[tuple[float, float]]]]:
    if not text or text == "none":
        return []
    nums = [float(x) for x in text.replace(",", " ").split()]
    out = []
    i = 0
    while i + 2 < len(nums):
        base, top, n = nums[i], nums[i + 1], int(nums[i + 2])
        pts = [(nums[i + 3 + 2 * k], nums[i + 4 + 2 * k]) for k in range(n)]
        out.append((base, top, pts))
        i += 3 + 2 * n
    return out


def _parse_waypoints(text: str) -> list[tuple[float, float]]:
    if not text or text == "none":
        return []
    pts = []
    for item in text.split(","):
        vals = [float(x) for x in item.split()]
        if len(vals) >= 2:
            pts.append((vals[0], vals[1]))
    return pts


def describe_difficulty(scenario: str | Path) -> dict[str, float | int | str]:
    """Compute quantitative difficulty metrics for a scenario .cfg file."""
    cfg = runner.scenario_config(str(scenario))
    buildings = _parse_buildings(cfg.get("buildings", ""))
    boxes_raw = [float(x) for x in cfg.get("scene_boxes", "").split()] if cfg.get("scene_boxes") else []
    n_boxes = len(boxes_raw) // 6
    n_obs = len(buildings) + n_boxes

    # Area span from survey rectangle (fallback 300 x 300 m).
    if "survey" in cfg:
        n0, e0, n1, e1 = [float(x) for x in cfg["survey"].split()]
        area_ha = max(1.0, abs((n1 - n0) * (e1 - e0)) / 1e4)
    else:
        area_ha = 9.0
    obstacle_density = n_obs / area_ha

    # Min corridor width from nearest-pair building centroid/edge approximation.
    min_corridor = float("inf")
    b_boxes = [
        (min(p[0] for p in pts), max(p[0] for p in pts), min(p[1] for p in pts), max(p[1] for p in pts))
        for _, _, pts in buildings
    ]
    for i in range(len(b_boxes)):
        for j in range(i + 1, len(b_boxes)):
            a, b = b_boxes[i], b_boxes[j]
            dn = max(0.0, a[0] - b[1], b[0] - a[1])
            de = max(0.0, a[2] - b[3], b[2] - a[3])
            gap = math.hypot(dn, de)
            if gap > 0.0:
                min_corridor = min(min_corridor, gap)

    # Max turn angle along explicit waypoints.
    wps = _parse_waypoints(cfg.get("waypoints", ""))
    max_turn_deg = 0.0
    for k in range(1, len(wps) - 1):
        v1 = np.array([wps[k][0] - wps[k - 1][0], wps[k][1] - wps[k - 1][1]])
        v2 = np.array([wps[k + 1][0] - wps[k][0], wps[k + 1][1] - wps[k][1]])
        n1, n2 = np.linalg.norm(v1), np.linalg.norm(v2)
        if n1 > 1e-6 and n2 > 1e-6:
            cos_a = float(np.clip(np.dot(v1, v2) / (n1 * n2), -1.0, 1.0))
            max_turn_deg = max(max_turn_deg, math.degrees(math.acos(cos_a)))

    light = float(cfg.get("light", "1.0"))
    has_featureless = 1.0 if cfg.get("map_featureless") else 0.0
    expected_texture = max(0.0, min(1.0, light * (0.35 if has_featureless else 1.0)))
    alt = float(cfg.get("altitude", "40.0"))
    box_tops = [max(-boxes_raw[i + 2], -boxes_raw[i + 5]) for i in range(0, 6 * n_boxes, 6)]
    max_top = max([*(top for _, top, _ in buildings), *box_tops], default=0.0)
    sky_view = 1.0 if n_obs == 0 else max(0.0, min(1.0, 1.0 - 0.5 * min(1.0, max_top / max(1.0, alt + 20.0)) * min(1.0, obstacle_density)))
    gps_out = len(runner.windows(cfg, "gps_outages"))
    vo_out = len(runner.windows(cfg, "vo_outages"))
    score = (
        2.0 * min(1.0, obstacle_density)
        + (2.0 if min_corridor < 25.0 else (1.0 if min_corridor < 60.0 else 0.0))
        + 1.5 * (1.0 - expected_texture)
        + 2.0 * (1.0 - sky_view)
        + 1.0 * min(1.0, 0.5 * (gps_out + vo_out))
    )
    return {
        "scenario": str(scenario),
        "obstacles": n_obs,
        "obstacle_density_per_ha": round(obstacle_density, 3),
        "min_corridor_width_m": round(min_corridor, 2) if math.isfinite(min_corridor) else None,
        "max_turn_deg": round(max_turn_deg, 2),
        "sky_view_factor": round(sky_view, 3),
        "expected_texture": round(expected_texture, 3),
        "difficulty_score": round(score, 3),
    }
