# Navigation studies

Build Kestrel with `-DKESTREL_PYTHON=ON` and the repository's Python dependencies. Put both `tools` and `build` on `PYTHONPATH`. The simulator, replay tool and Python extension need to come from the same build. The scheduled [benchmark workflow](../.github/workflows/benchmarks.yml) also runs these studies and archives the JSON reports.

## Release 1 · What the aircraft actually used

From the repository root, run each paired study with the same seeds. Reports go to `runs/navigation/<study>.json` and the individual flight logs stay in subdirectories. The default variant in each study makes a baseline for that build.

```sh
python -m kestrel_tools.navigation_study recovery --seeds 5
python -m kestrel_tools.navigation_study routes --seeds 30
python -m kestrel_tools.navigation_study weather --seeds 5
```

1. **GPS reception and fusion.** In telemetry, `gps` indicates the absence of a modeled outage or jamming. `gps_used` requires a recent accepted fix or a nonempty tight range update on the active channel. `gps_fused_at` is the last accepted time in seconds, with −1 before the first update. The initial acquisition interval counts toward `gps_denied_time`. Use `gps_outage_time` for the old receiver-only measure. Read log columns by name. A tight solution can use three satellites even when the loose solver cannot produce a fix.
2. **Adaptive detours.** `nav_aware_routing=0` uses the normal path, 1 penalizes low-texture zones and 2 selects between both paths. The prediction uses filter uncertainty, sky samples, sensor availability and expected time over mapped featureless regions. The cost includes the return reserve. Flight events record each choice. The drift rates and sky samples are approximations. Compare peak error, seconds beyond 5 m, remaining charge, path length and failed checks per seed.
3. **Recovery.** Each loss includes time from reported signal return to fusion, time to stay within 5 m for two seconds, peak error and the largest horizontal GPS correction per telemetry interval. A missing recovery stays null. `gps_blend_s=1` lets the controller absorb the first correction after a gap over an exponential time constant of one second. Safety and collision checks see the full correction immediately. The default is zero.
4. **Lidar weather.** The garage sweep uses clear air, 60 m and 25 m visibility, and rain at 15 mm/h. Lost echoes leave the map unchanged along that ray. `target_m` and `weather_lost` in `lidar_scan.csv`, which `kestrel_sim --lidar-log` writes, are scoring data. Return rates use only rays with a physical target. The attenuation curve is illustrative.

## Release 2 · Indoor ranging, moving scenes and recorded data

```sh
python -m kestrel_tools.navigation_study uwb --seeds 5
python -m kestrel_tools.atlas mission-bay
python -m kestrel_tools.navigation_study vision --seeds 5
python -m kestrel_tools.navigation_study reflections --seeds 5
```

5. **Warehouse anchors.** `uwb_anchors=0 -6 2 0 6 10 70 -6 10 70 6 2` sets four north, east, height triples in metres. The simulator samples each anchor on the receiver schedule even during GPS loss. `uwb_sigma` is range noise and `uwb_survey_sigma` is per-axis installation uncertainty. The installed and surveyed positions differ by a fixed draw per anchor. Use `uwb_drop_prob`, `uwb_nlos_bias`, `uwb_failed` (one-based) and `uwb_fail_at` (seconds) for failures. The optional `--viral` CSV accepts aligned NTU VIRAL observations with `t,anchor,tag_x,tag_y,tag_z,anchor_x,anchor_y,anchor_z,range_m` in a common metric frame. Use the recording's own surveyed anchor and antenna locations.
6. **Moving features.** In a camera flight, `moving_roof=-180 150 4 0 10 5` models a textured vehicle roof with north, east, north speed, east speed, length and width in SI units. `reject_moving=1` compares tracks with inertial predictions. Only the scorer has the moving-pixel mask. The 20-second trials cover takeoff and early flight. Check valid frames alongside surviving moving tracks and false horizontal velocity while horizontal speed is below 0.5 m/s. The roof is a visual occluder only.
7. **Calibration and replay.** Fit on a quiet interval of one development flight and freeze before loading a second file. The command refuses a previously frozen output and identical training and evaluation digests. Check provenance separately for overlapping excerpts. It estimates gyro bias, noise and the available drift terms. The optional `--clocks` file holds paired capture and device times in seconds, optionally with arrival time. The fitted device offset and drift correct the recorded velocity timestamps.

```sh
python -m kestrel_tools.profile_study data/euroc/V1_02_medium --fit data/euroc/V1_01_easy/imu.csv --profile runs/profile/frozen.json --vo data/euroc/V1_02_medium/vo_stereo.csv
```

Use EuRoC IMU and reference CSVs with nanosecond timestamps. The optional velocity file contains `t_ns,vx,vy,vz,inliers` in body coordinates. Native `recorded` mode initializes pose and velocity once, uses the IMU and supplied velocity only, and scores against the remaining reference. The paired report includes final and RMS 3D errors and errors at 5, 30 and 60 seconds when available. The existing five-second [coast comparison](RECORDINGS.md) remains separate.

8. **Reflections.** With `gnss_scene_visibility=1` and buildings, `gnss_specular=1` checks both legs of a single wall bounce. The baseline samples random excess distance. Optional `--urbannav` on the reflections study accepts time-aligned CSV observations with `t,prn,pseudorange_m` and either `expected_m` or `sat_x,sat_y,sat_z,rx_x,rx_y,rx_z,correction_m`. Supply satellite and receiver coordinates in the same metric frame and a signed clock and atmosphere correction added to geometric distance. Use transmit-time geometry and a separate reference trajectory. The observed residual includes measurement noise and other errors. The reported p95 difference is descriptive. Field residuals and real aircraft accuracy require independent validation.

## Release 3 · Replay and closed-loop flight

```sh
python -m kestrel_tools.benchmark --scenario nominal --seeds 5 --estimators kestrel_eskf,visual_inertial
```

9. **External navigation.** Use `Benchmark("nominal", seeds=5).add_controller("mine", factory)`. Each call to `factory(home_ned)` returns a fresh estimator. The runner calls it with `(time_s, imu, vo)` at launch and at 50 ms intervals. The immutable batches contain midpoint seconds, body acceleration and angular velocity for IMU samples, and timestamped body velocity for VO samples. The estimator receives no simulation handle or truth. Use trusted in-process Python code. Return `(stamp_s, position_ned, velocity_ned, quaternion_wxyz, position_sigma_m, healthy)`. Initialize at time zero and use increasing timestamps. A missing or unhealthy update holds the last solution for at most half a second before the simulator stops with `external_timeout`.

External controllers first replay the same measurement batches per seed. Each then flies a fresh simulated mission. The built-in ESKF flies its own baseline. Compare replay coverage and RMS error separately from flight tracking loss, recovery, waypoint coverage and landing error relative to home. The supplied Python estimator is a simple comparison using gyro integration and camera velocities. The current interface targets level launches from surveyed pads and GPS-denied multirotor surveys. It does not install third-party estimators or drive hardware.

The [independent dynamics comparison](BENCHMARKS.md) also reports RMS and peak separation from Kestrel on common trajectory timestamps. A difference between simulators measures disagreement. It cannot establish which simulator is closer to real flight.
