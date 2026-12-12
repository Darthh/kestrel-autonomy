"""Reproduce the multi-sequence EuRoC evaluation shown in Kestrel Studio."""

import argparse
import hashlib
import json
import time
from pathlib import Path

from . import euroc, runner

REFERENCE = "V1_02_medium"
RECORDINGS = ("V1_01_easy", REFERENCE, "V1_03_difficult", "V2_02_medium")


def benchmark(directory: Path, output: Path, sequences=RECORDINGS, seeds: int = 10):
    if seeds < 2:
        raise ValueError("At least two independent aiding seeds are needed for ensemble scoring")
    rows = []
    logs = []
    for sequence in sequences:
        folder = directory / sequence
        hashes = {f.name: hashlib.sha256(f.read_bytes()).hexdigest()
                  for f in [folder / "groundtruth.csv", folder / "imu.csv", folder / "vo_stereo.csv"]
                  if f.exists()}
        start = time.perf_counter()
        scores = euroc.evaluate(folder, output / sequence, seeds, "eskf")
        seconds = time.perf_counter() - start
        rows.extend(scores)
        logs.append({"sequence": sequence, "reference": sequence == REFERENCE, "sha256": hashes,
                     "wall_seconds": round(seconds, 3), "replays": seeds * len(scores),
                     "sim_seconds_per_wall_second": round(sum(x["duration"] for x in scores) * seeds / seconds, 2)})
        print(f"{sequence} · {len(scores) * seeds} replays in {seconds:.1f} s")
    return {"source": "https://doi.org/10.3929/ethz-b-000690084", "reference": REFERENCE, "seeds": seeds,
            "timing": "End to end per sequence including process launch, file I/O and scoring. Machine dependent.",
            "aiding": "Recorded IMU. Synthetic position and velocity aids except where stereo VO is labeled. "
                      "Inertial runs lose horizontal velocity and position aiding at 15 s.",
            "logs": logs, "rows": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default=Path("data/euroc"), type=Path)
    parser.add_argument("--output", default=runner.ROOT / "docs/results/validation.json", type=Path)
    parser.add_argument("--seeds", type=int, default=10)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    if args.fetch:
        for sequence in RECORDINGS:
            euroc.fetch(sequence, args.data)
    result = benchmark(args.data, Path("runs") / "validation", seeds=args.seeds)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, allow_nan=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
