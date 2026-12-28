"""Freeze the small set of survey results used in the public tutorials.

Download the monte-carlo-* artifacts of CI run 52282363631 into a folder, then
run python tools/navigation_results.py FOLDER > docs/results/navigation.csv.
Keep this snapshot separate from the moving dashboard so published examples stay reproducible.
"""
import csv
import json
import sys
from pathlib import Path

CASES = ("nominal", "gps_denied_survey", "gps_vo_loss", "terrain_nav",
         "camera_fault_gps_denied", "camera_flight", "gnss_raim")


def export(folder):
    runs = {}
    for path in folder.rglob("part-*.json"):
        part = json.loads(path.read_text(encoding="utf8"))
        if part["meta"]["commit"] != "edb9791":
            raise ValueError(f"Expected the edb9791 build in {path}")
        for scenario in part["scenarios"]:
            name = scenario["name"]
            if name in CASES:
                if name in runs or scenario["ensemble_passed"] is False:
                    raise ValueError(f"Unexpected or duplicate results for {name}")
                runs[name] = scenario["per_seed"]
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(("scenario", "seed", "outcome", "horizontal_rmse_m", "max_gps_denied_error_m",
                  "return_time_s", "landing_error_m", "passed"))
    for case in CASES:
        if [r["seed"] for r in runs[case]] != list(range(1, 21)):
            raise ValueError(f"Incomplete batch for {case}")
        for r in runs[case]:
            out.writerow([case, r["seed"], r["outcome"], r["rmse_h"], r["max_err_denied"],
                          r["rth_time"], r["landing_error"], r["passed"]])


if __name__ == "__main__":
    export(Path(sys.argv[1]))
