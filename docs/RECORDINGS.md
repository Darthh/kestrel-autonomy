# Recorded flight benchmarks

[Open the interactive report](https://darthh.github.io/kestrel-autonomy/live/validation.html) · [Download the scores](results/recordings.json) · [Earlier aided EuRoC comparisons](COMMAND.md#earlier-euroc-tests-with-aiding)

Kestrel replays measurements from aircraft flown by other teams. The test measures horizontal drift over five seconds with a known starting state, zero initial sensor biases and **no further corrections**. It does not verify takeoff, closed-loop flight, mission completion, obstacle avoidance or airworthiness. Kestrel has never flown these aircraft.

## Findings

The recorded inertial measurement unit (IMU) produced lower error than the synthetic control on both NTNU tunnel flights and much higher error on every EuRoC recording. On all six EuRoC flights even a constant-velocity estimate did better over five seconds. The default sensor model is a poor predictor of uncorrected drift across different instruments. These results include intervals of little or no motion. Flight dynamics, instrument calibration and the reference methods differ between datasets.

Horizontal endpoint RMS in metres, rounded to two decimals. Lower is better. Each window is five seconds. The 219 scored windows cover 1,095 seconds (18 min 15 s) of recordings. They share aircraft, missions and sensor errors and cannot be counted as 219 independent flights.

| Recording | Role | Windows | Recorded IMU | Synthetic IMU | Constant velocity |
| --- | --- | ---: | ---: | ---: | ---: |
| NTNU Runehamar | External | 46 | 0.46 | 1.35 | 5.49 |
| NTNU Fyllingsdalen | External | 45 | 0.89 | 1.31 | 4.39 |
| EuRoC V2_01_easy | Holdout | 22 | 17.09 | 1.22 | 1.46 |
| EuRoC MH_04_difficult | Holdout | 19 | 16.15 | 1.29 | 4.21 |
| EuRoC V1_01_easy | Development | 28 | 20.83 | 1.20 | 1.96 |
| EuRoC V1_02_medium | Development | 16 | 14.14 | 1.13 | 4.90 |
| EuRoC V1_03_difficult | Development | 20 | 15.68 | 1.15 | 4.35 |
| EuRoC V2_02_medium | Development | 23 | 14.94 | 1.19 | 3.96 |
| CTU Bull Rock Cave, front sample | External | 0 | Unscored | — | — |

**CTU exclusion.** The first GiB of the front bag yielded 3,413 IMU samples over 34.066 seconds. The first sensor timestamp is 582.64 days later than the first reference timestamp. The two spans do not overlap. The report includes the measured sensor statistics, omits trajectory scores and makes no assumption about a clock offset. The cave poses are also too sparse for the current reference gap limit. The rest of the bag is outside this test.

## Protocol `imu-coast-v1`

1. Verify the input SHA-256 digests. Read the instrument timestamps and the recorded body angular velocity (rad/s) and specific force (m/s²). Reject nonfinite values, non-increasing timestamps and invalid reference orientations. Use the first available reference state within the sensor interval. For NTNU, estimate velocity from a backward difference spanning at least 250 ms, restarting after gaps. EuRoC provides velocity. Kestrel ignores EuRoC's reference bias estimates.
2. Form disjoint five-second windows. Begin each at a reference timestamp. Hold the previous measured IMU sample to the next stamp and clip the first and last intervals at the window boundaries. Skip windows crossing IMU gaps over 50 ms or reference gaps over 250 ms. Two windows were excluded in each tunnel. Incomplete tails and time outside the common span are unused.
3. Transform the z-up world to local (x, −y, −z), preserving body axes. Initialize Kestrel's error-state Kalman filter (ESKF) from reference position, orientation and velocity. The [C++ replay](../apps/kestrel_replay.cpp) runs prediction only, with biases initially zero. No reference updates, position fixes, estimated biases from the log, compass, altimeter, visual velocity or warm-up are provided. No trajectory alignment is fitted afterwards.
4. Separately propagate a synthetic IMU control along the reference motion. Compute ideal angular rate and specific force from successive reference orientations and velocities. Add turn-on bias, random walk and white noise from the [default sensor model](../include/kestrel/sensors.hpp). Each candidate window uses its one-based index as seed. This baseline depends on the full reference and a single noise realization per window. It isolates a sensor-model comparison and does not simulate an aircraft responding to control inputs. The simpler baseline projects the starting velocity forward unchanged.
5. Sample the resulting paths every 20 IMU steps and at the final endpoint. Resample onto a common 0.1 s display grid. For each elapsed time, divide the sum of squared horizontal distances from the reference by the number of windows and take the square root. The table shows the last point of that curve. The JSON contains each window's start relative to the first sensor sample, endpoint errors, RMS curves and maxima. The NTNU plots show downsampled local paths and the magnitudes of the accelerometer and gyro samples.

The four development flights already appeared in [Studio](results/validation.json). The two holdout flights were outside that set and evaluated with the same fixed protocol. No parameters were fitted on these holdouts. They are now public benchmarks. Use new recordings for future blind tests. The earlier aided scores have different inputs, initialization and time horizons and cannot be compared directly.

## Sources and attribution

- [NTNU Autonomous Robots Lab](https://huggingface.co/datasets/ntnu-arl/unified_autonomy_stack_datasets), [Dharmadhikari et al. (2026)](https://arxiv.org/abs/2605.12735). Both Hornbill tunnel flights were manually piloted. The Leica prism reference also incorporates the onboard IMU, so some errors may be correlated. The [BSD-3-Clause notice](../dashboard/live/ntnu-notice.txt) accompanies the derived traces and is included in the downloadable report.
- [ETH Zurich EuRoC MAV](https://projects.asl.ethz.ch/datasets/euroc-mav/), Burri et al. (2016), [data record and usage terms](https://doi.org/10.3929/ethz-b-000690084). Reference estimates use Vicon in the rooms and Leica in the machine hall. The archive identifies non-commercial use. Fetch it locally for research under its terms. Only computed errors and statistics are published here.
- [CTU Multi-Robot Systems, Bull Rock Cave](https://github.com/ctu-mrs/slam_datasets/tree/cfa7bfd367791e1bc63cf74da1a44afeb2f2b55c/bull_rock_cave), Petracek et al. (2021), *Large-Scale Exploration of Cave Environments by Unmanned Aerial Vehicles*. Only diagnostic statistics are published. No raw redistribution permission is assumed.

The report measures Kestrel's own estimator. It imports no upstream flight-control code or results from other estimators. The providers do not endorse these scores.

## Reproduce the report

Use Python 3.10 or newer and a native release build. From the repository root on Linux or macOS, run

```sh
python -m pip install -r requirements.txt
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release --target kestrel_replay --parallel
export PYTHONPATH=tools
python -m kestrel_tools.recordings --fetch
python -m pytest -q tools/tests/test_recordings.py
python -m kestrel_tools.dashboard --live-only
python -m http.server 8000 --directory site --bind 127.0.0.1
```

In PowerShell use `$env:PYTHONPATH="tools"` in place of the export. Open [the local report](http://127.0.0.1:8000/live/validation.html). The page and its download work without the simulator WASM build.

A fresh fetch transfers roughly 17 GB. The [bag reader](../tools/kestrel_tools/recorded_imu.py) reads uncompressed ROS1 v2 chunks for these specific IMU topics without ROS. It skips an incomplete final chunk of the pinned CTU prefix. Rerun with `--fetch` to resume incomplete bag downloads. Use `--bags` to relocate the bag and TUM files and `--data` for the extracted EuRoC CSVs. The defaults under `data/` are ignored by Git. Omit `--fetch` to require cached inputs. An integrity failure stops generation.

The [benchmark runner](../tools/kestrel_tools/recordings.py) writes the report after evaluating all inputs. Use `--output runs/check.json` for a separate run. The site build packages the checked-in report and CI verifies its structure, aggregate scores, split, gap handling and estimator isolation without downloading the archives. Regenerate the report explicitly when changing the replay model.
