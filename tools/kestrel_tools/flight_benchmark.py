"""Compare the same scenario seeds under both flight models, with optional filter and clock sweeps."""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
from pathlib import Path

from . import compare, runner

DEFAULTS = ("nominal", "gps_denied_survey", "gps_vo_loss", "swarm_search")
FILTERS = ("eskf", "ieskf", "iekf", "ukf")


def benchmark(out, scenarios, seeds, filters=("eskf",), timing=False):
    scenarios, seeds, filters = list(scenarios), list(seeds), list(filters)
    known = set(runner.scenario_names())
    swarm = set(runner.swarm_names())
    if not seeds or any(type(s) is not int or s < 0 for s in seeds) or len(set(seeds)) != len(seeds):
        raise ValueError("expected distinct nonnegative integer seeds")
    if not scenarios or not filters or not set(scenarios) <= known | swarm or not set(filters) <= set(FILTERS):
        raise ValueError("unknown or empty list of scenarios or filters")
    if len(set(scenarios)) != len(scenarios) or len(set(filters)) != len(filters):
        raise ValueError("duplicate scenarios or filters would overwrite a run")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise ValueError("choose a new or empty output directory")
    revision = None
    if not runner.INSTALLED:
        try:
            revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=runner.ROOT,
                                               stderr=subprocess.DEVNULL, text=True).strip()
        except (OSError, subprocess.CalledProcessError):
            pass
    report = dict(checkout=revision, host=platform.platform(), machine=platform.machine(),
                  python=platform.python_version(), seeds=seeds, binaries={}, cases=[])
    clocks = {"baseline": ()}
    if timing:
        clocks.update(offset=("vo_clock_offset=-0.02",), jitter=("vo_timestamp_jitter=0.01",),
                      late=("vo_delivery_jitter=0.14",), loss=("vo_drop_probability=0.1",))
    for name in scenarios:
        group = name in swarm
        exe = "kestrel_swarm" if group else "kestrel_sim"
        report["binaries"][exe] = hashlib.sha256(runner.find_sim(exe).read_bytes()).hexdigest()
        baseline = None
        for kind in filters:
            for model in ("simple", "rotor"):
                for clock, settings in clocks.items():
                    folder = out/kind/model/clock
                    overrides = (f"filter={kind}", f"rotor_model={int(model == 'rotor')}", *settings)
                    if group:
                        runs = [runner.run_swarm(name, seed, folder, overrides) for seed in seeds]
                        scores = [(seed, r["metrics"], r["checks"], [a["outcome"] for a in r["agent_runs"]])
                                  for seed, r in zip(seeds, runs)]
                        row = compare._summary("swarm", scores)
                        meta = runs[0]
                    else:
                        runs = runner.run_many([name], seeds, folder, overrides=overrides)
                        scores = [(r.seed, r.metrics, r.checks, r.summary["outcome"]) for r in runs]
                        ensemble = runs[0].ensemble
                        row = compare._summary("single", scores, not ensemble or all(c.passed for c in ensemble["checks"]))
                        meta = runs[0].summary
                    config = runner.scenario_config(name, overrides)
                    row.update(scenario=name, model=model, filter=kind, timing=clock, overrides=list(overrides),
                               noise_model=meta["noise_model"], profile=meta.get("profile", {
                                   "id": config.get("profile_id", "generic"), "status": config.get("profile_status", "illustrative")}),
                               config_sha256=hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest())
                    for seed, metrics, checks, _ in scores:
                        row["per_seed"][str(seed)].update(landing_error=metrics.get("landing_error"),
                                                          failed=[c.rule for c in checks if not c.passed])
                    if baseline is None:
                        baseline = row
                    row["versus_first"] = compare._seed_changes(baseline, row)[2]
                    report["cases"].append(row)
                    (out/"report.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--scenarios", nargs="+", default=DEFAULTS)
    parser.add_argument("--seeds", type=int, default=5, help="number of paired seeds, starting at 1")
    parser.add_argument("--filters", nargs="+", choices=FILTERS, default=["eskf"])
    parser.add_argument("--timing", action="store_true")
    args = parser.parse_args()
    result = benchmark(args.out, args.scenarios, range(1, args.seeds+1), args.filters, args.timing)
    for case in result["cases"]:
        print(case["scenario"], case["model"], case["filter"], case["timing"], f"{case['passed']}/{case['seeds']}")
    print(args.out/"report.json")
