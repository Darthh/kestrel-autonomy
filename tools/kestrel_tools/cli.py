"""The `kestrel` command of an installed copy.

    kestrel list                              the scenarios that come with it
    kestrel sim gps_denied_survey --seed 3    fly one (or your own .cfg file)
    kestrel swarm swarm_search                several drones
    kestrel study falsify nominal --vary "wind_speed={0:15}"    fly it many times: failure search, sobol, failure, experiment
    kestrel mavlink --autopilot               a simulated drone for QGroundControl, MAVSDK or kestrel_tools.drone
    kestrel city san-diego --count 20 --out pictures
    kestrel fit my_flight.ulg --output my_drone.cfg     match the simulated aircraft to yours
    kestrel learn train --out pilot.pt        teach many simulated drones at once, on the graphics card
    kestrel pilot --connect ... --plan ...    fly PX4 or ArduPilot (apps/kestrel_pilot.cpp)
"""
from __future__ import annotations

import importlib
import subprocess
import sys

from . import runner

PROGRAMS = {name: f"kestrel_{name}" for name in ("sim", "swarm", "study", "utm", "mavlink", "pilot", "dis", "logdiff", "replay")}
MODULES = {"city": "city", "fit": "fitlog", "learn": "mass_flight"}
TAKES_SCENARIO = ("sim", "swarm", "utm", "dis")


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help", "help"):
        print(__doc__.strip())
        return 0
    what, rest = args[0], args[1:]
    if what == "list":
        for path in sorted(runner.SCENARIO_DIR.glob("*.cfg")):
            about = runner.scenario_config(path.stem).get("description", "")
            print(f"{path.stem:26} {about[:120]}")
        return 0
    if what in ("sensitivity", "experiment"):  # their names before they moved into kestrel_study
        what, rest = "study", (["experiment"] if what == "experiment" else []) + rest
    if what in PROGRAMS:
        if what in TAKES_SCENARIO and rest and not rest[0].startswith("-"):
            rest[0] = str(runner.scenario_path(rest[0]))
            if what == "sim":
                overrides = tuple(value for flag, value in zip(rest, rest[1:]) if flag == "--set")
                try:
                    runner.prepare_atlas(rest[0], overrides)
                except (OSError, ValueError) as e:
                    print(f"kestrel sim: {e}", file=sys.stderr)
                    return 2
        if what == "study":
            rest += ["--scenarios", str(runner.SCENARIO_DIR)]
        return subprocess.call([str(runner.find_sim(PROGRAMS[what])), *rest])
    if what in MODULES:
        sys.argv = [f"kestrel {what}", *rest]
        return importlib.import_module(f"kestrel_tools.{MODULES[what]}").main() or 0
    print(f"kestrel: no command '{what}'. Try kestrel --help", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
