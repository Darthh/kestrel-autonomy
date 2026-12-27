"""Simulated aircraft from their makers' data sheets, checked against the rest of the same sheets.

    python -m kestrel_tools.datasheet                      what each number was used for, and how the others come out
    python -m kestrel_tools.datasheet --write models       the aircraft as profiles for kestrel_sim --profile

models/datasheets.json holds the published numbers. Hover time and pack energy give the hover's power. The range at
its stated speed gives the drag, as a multiple of the generic airframe's. Everything else, the flight time at its
stated speed, the tilt at top speed, and the same frame with another battery, is only compared: Kestrel flies it in
still air and reads its battery. Thrust to weight, figure of merit and inertia are not published and stay assumed.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

from .contingency import kestrel_py
from .predict import write
from .runner import SCENARIO_DIR

SHEETS = SCENARIO_DIR.parent / "models" / "datasheets.json"
GRAVITY, DENSITY = 9.80665, 1.225
MERIT = 0.65  # small propellers' usual figure of merit
GENERIC_CDA = (0.012, 0.012, 0.04)  # m^2 for arms of 0.25 m (rotor.hpp)


def ideal_power(mass, radius):
    """W that four rotors put into the air to hover."""
    return (mass * GRAVITY) ** 1.5 / math.sqrt(2 * DENSITY * 4 * math.pi * radius ** 2)


def aircraft(drone, build, hover_w, radius, drag=1.0):
    mass, arm = build["mass_kg"], drone["arm_m"]
    inertia = [j * mass / 1.85 * (arm / 0.29) ** 2 for j in (0.024, 0.025, 0.042)]  # the survey quad's, scaled
    cda = [drag * a * (arm / 0.25) ** 2 for a in GENERIC_CDA]
    keys = {"rotor_model": 1, "mass_kg": mass, "arm_m": arm, "rotor_radius_m": f"{radius:.4g}", "inertia": " ".join(f"{j:.4g}" for j in inertia),
            "thrust_to_weight": 3, "drag_k": f"{0.16 * drag:.4g}", "body_cda": " ".join(f"{a:.4g}" for a in cda), "rotor_merit": MERIT,
            "battery_wh": build["battery_wh"], "hover_w": f"{hover_w:.4g}", "efficiency": 1}
    return {k: str(v) for k, v in keys.items()}


def fly(keys, speed):
    """Minutes a full pack lasts at a steady speed in still air, by flying it for 5 s once settled."""
    world = kestrel_py().World(write({**keys, "altitude": 30, "wind_speed": 0, "wind_gust": 0}), 1, [(0, 0)])
    def go(velocity, seconds):
        for _ in range(round(seconds * 10)):
            sample = world.step([velocity], 20)[0]
        return sample
    go([0, 0, -4], 6)
    before = go([speed, 0, 0], 10 + speed)
    after = go([speed, 0, 0], 5)
    if abs(after["velocity"][0] - speed) > 0.3:
        raise RuntimeError(f"it cannot hold {speed:.1f} m/s")
    return 5 * before["charge"] / (before["charge"] - after["charge"]) * 100 / before["charge"] / 60


def derive(drone, efficiency):
    """The aircraft from the first build's numbers that `use` names. `efficiency` is a known drone's hover: ideal
    power over the battery's, which gives the disc size where the propellers' is not published."""
    first = drone["builds"][0]
    hover_w = 60 * first["battery_wh"] / first["hover_min"]
    if "propeller_in" in drone:
        radius = drone["propeller_in"] * 0.0254 / 2
    else:
        radius = ideal_power(first["mass_kg"], 1.0) / (efficiency * hover_w)
    drag = 1.0
    if "range" in drone["use"]:
        km, kmh = first["range"]
        wanted = first["hover_min"] / 60 / (km / kmh)  # power there over the hover's
        low, high = 0.0, 5.0
        for _ in range(40):
            drag = (low + high) / 2
            power = kestrel_py().level_flight(write(aircraft(drone, first, hover_w, radius, drag)), kmh / 3.6)[1]
            low, high = (drag, high) if power < wanted else (low, drag)
    return hover_w, radius, drag


def check(drone, efficiency):
    hover_w, radius, drag = derive(drone, efficiency)
    first, rows = drone["builds"][0], []
    for build in drone["builds"]:
        # The same propellers lifting another mass: power goes with weight to the 1.5.
        keys = aircraft(drone, build, hover_w * (build["mass_kg"] / first["mass_kg"]) ** 1.5, radius, drag)
        def row(what, published, simulated, used):
            rows.append({"build": build["name"], "what": what, "published": published, "simulated": round(simulated, 1), "used": used})
        row("hover, min", build["hover_min"], fly(keys, 0.0), build is first)
        for kind in ("flight", "range"):
            if kind in build:
                value, kmh = build[kind]
                minutes = fly(keys, kmh / 3.6)
                row(f"{kind} at {kmh} km/h, {'min' if kind == 'flight' else 'km'}", value, minutes if kind == "flight" else minutes / 60 * kmh,
                    build is first and kind in drone["use"])
    keys = aircraft(drone, first, hover_w, radius, drag)
    tilt = math.degrees(kestrel_py().level_flight(write(keys), drone["top_speed_mps"])[0])
    return {"id": drone["id"], "name": drone["name"], "sources": drone["sources"], "hover_w": round(hover_w, 1), "rotor_radius_m": round(radius, 4),
            "radius_from": drone.get("propeller_from", "the Mavic 3 Classic's hover efficiency"), "arm_from": drone["arm_from"], "drag_over_generic": round(drag, 3), "rows": rows,
            "top_speed": {"mps": drone["top_speed_mps"], "simulated_tilt_deg": round(tilt, 1), "published_limit_deg": drone["max_tilt_deg"]}}, keys


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--write", type=Path, metavar="FOLDER", help="write the aircraft there as profiles")
    p.add_argument("--output", type=Path, help="write the comparison as JSON")
    a = p.parse_args(argv)
    drones = json.loads(SHEETS.read_text(encoding="utf-8"))["drones"]
    known = next(d for d in drones if "propeller_in" in d)
    hover_w, radius, _ = derive({**known, "use": ["hover"]}, None)
    efficiency = ideal_power(known["builds"][0]["mass_kg"], radius) / hover_w
    results = []
    for drone in drones:
        result, keys = check(drone, efficiency)
        results.append(result)
        print(f"{drone['name']}: hovers on {result['hover_w']:g} W, {result['drag_over_generic']:g} of the generic drag")
        for r in result["rows"]:
            print(f"  {r['build']:52} {r['what']:28} published {r['published']:5g}  simulated {r['simulated']:5g}  " +
                  ("used" if r["used"] else f"{100 * (r['simulated'] / r['published'] - 1):+.0f} %"))
        top = result["top_speed"]
        print(f"  leans {top['simulated_tilt_deg']} degrees at its top speed of {top['mps']} m/s; the maker's limit is {top['published_limit_deg']}")
        if a.write:
            head = [f"# {drone['name']} from its maker's published numbers (models/datasheets.json), by kestrel_tools.datasheet.",
                    "# Fitted: hover power" + (" and drag." if "range" in drone["use"] else ". The drag is the generic airframe's.") + " Assumed: inertia, thrust to weight, figure of merit.",
                    "profile_schema = 1", f"profile_id = {drone['id'].replace('_', '-')}", "profile_status = calibrated", f"profile_source = {drone['sources'][0]}"]
            (a.write / f"{drone['id']}.cfg").write_text("\n".join(head) + "\n" + write(keys), encoding="utf-8")
    held_out = [abs(r["simulated"] / r["published"] - 1) for d in results for r in d["rows"] if not r["used"]]
    print(f"{len(held_out)} published numbers that set nothing: off by {100 * np.mean(held_out):.0f} % on average, {100 * max(held_out):.0f} % at worst")
    if a.output:
        a.output.write_text(json.dumps({"assumed": {"rotor_merit": MERIT, "thrust_to_weight": 3}, "drones": results}, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
