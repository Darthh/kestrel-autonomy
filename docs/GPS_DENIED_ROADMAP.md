# GPS-Denied Simulation Roadmap Implementation

The simulator features of the four releases sit behind opt-in switches, so existing scenarios and seeds reproduce identically. Some parts are library code that no scenario, program or page uses yet; only their tests run them:

- `src/navigation/slam.cpp` (visual-inertial mapping), `selectRoute()` in `src/planning/planner.cpp` and `CubicBSpline3` in `src/planning/trajectory.cpp`
- `multiConstellation()`, `ionoFreeRange()`, `araimHpl()` and `specularReflectionDelay()` in `src/navigation/gnss.cpp`
- `rosetteBeam()` and `lidarDropoutProb()` in `src/sensors/sensor_models.cpp`
- the Python modules listed under Releases 3 and 4

## Release 1 — Simulation Realism (PR #177)
- **GNSS solver conditioning** (`src/navigation/gnss.cpp`): `ColPivHouseholderQR` rank/condition check (`<= 1e6`) rejects degenerate geometries before residual tests with finite state and infinite `threshold`/`hpl`.
- **Physical satellite visibility** (`gnss_scene_visibility = 1`): `gnssLineOfSight()` raycasts buildings, terrain, and `scene_boxes` across both loose and tight paths, with `gnss_sky_seed`, independent per-PRN RNG streams, `gnss_reacquire`, stochastic positive-bias NLOS delay (`gnss_reflection_prob`, `gnss_reflection_bias`), and scoring-only `gnss_visibility.csv`.
- **Separated sensor truth** (`sensor_mismatch = 1`): `truth_<SensorSpec key>`, `truth_gnss_range_sigma`, `truth_gnss_rate_sigma`, and `truth_gnss_multipath` feed truth generation only; `paramsFrom`, `P0`, and `Measurement::R` read only filter config.
- **Clocks and packet anomalies** (`timing_model = 1`): `Measurement` carries `capture_time`, `device_time`, and `arrival_time`; supports `device_clock_bias`, `device_clock_drift`, `sample_jitter`, exponential `cpu_delay` (out-of-order delivery, late replay, expiry past `history`), `vo_drop_prob`, `vo_dup_prob`, `calib_change_t`/`calib_vo_scale`/`calib_vo_bias`, `correlated_outages`, and `vo_packets` in `summary.json`.
- **Street sweep**: `python tools/street_experiment.py --out runs/street_experiment` (needs matplotlib) sweeps height, width, heading, sky seed, and sigma mismatch with analytic wall checks and `street_sweep.png`.

## Release 2 — Navigation Capabilities (PR #178)
- **PX4 external vision**: `visionQuality()` and `FrameJumpTracker` (`reset_counter`) replace constant `quality = 100` in `ros2/kestrel_ros/src/px4_bridge_node.cpp` (with `vision_mode = external`); `benchmarks/px4_gazebo.py` accepts `--lens-cover`, `--stale-window`, and `--relocalize-at`.
- **Visual-inertial mapping**, library only (`include/kestrel/slam.hpp`, `src/navigation/slam.cpp`): `ImuPreintegrator`, `rejectMovingPoints`, `KeyframeIndex` (multi-map relocalization confidence), SE(2) `optimizePoseGraph`, `optimizeLocalBundle`, `evaluateGlobalBundle`, `CameraCalib`, and `saveMap`/`loadMap`.
- **LiDAR motion compensation** (`lidar_motion_comp = 1`): interpolates firing poses across sweeps and writes `lidar_scan.csv` (`t,ring,rel_time_s,range_m,valid,wx,wy,wz`).
- **Uncertainty-aware routing**: `selectRoute()`, library only, scores length, uncertainty, texture, sky visibility, sensor health, and battery; `nav_aware_routing = 1` routes around planner-known `map_featureless` zones.
- **Maritime extension**: `ship_turn_rate`, `deck_broadcast_drop`, `deck_glare_prob`, and `deck_relative_error`, `broadcast_drops`, `glare_misses`, `fixes_refused`, and `battery_on_return` in `summary.json`.
- **Ten test environments**: `scenarios/env_{parking_garage,railway_tunnel,warehouse,dense_forest,high_rise,offshore_platform,coastal_fog,mountain_canyon,snow_landscape,industrial_night}.cfg`.

## Releases 3 & 4 — Research Platform & Benchmark SDK (PR #179)
- **Calibration tools**: `allan_variance.py`, `clock_analysis.py`, `sensor_profiles.py`, `calibration.py`, `noise_identification.py`.
- **Sensor-only MCAP**: `mcap_export.export_sensor_only(run, out, scoring_out, imu_samples=..., vo_samples=..., gnss_obs=...)` writes the samples it is given, without truth or fault labels. `python -m kestrel_tools.mcap_export RUN --sensor-only` does so for the IMU of a flight recorded with [`--sensors`](REFERENCE.md#your-own-navigation-program), and refuses a run without raw samples.
- **Continuous replay**: `recordings.continuous_replay()` replays full sequences without 5-second reference resets (preserving `imu-coast-v1`).
- **Failure search**: `kestrel_study falsify` ([searching an envelope](REFERENCE.md#finding-failures)) and `python -m kestrel_tools.combos` ([combinations of faults](REFERENCE.md#combinations-of-faults)).
- **Benchmark SDK**: `python -m kestrel_tools.benchmark --scenario urban_canyon --seeds 30 --out runs/benchmark` (or import `Benchmark` from `kestrel_tools.benchmark`). GPS stays off for the whole flight unless `--gps-available` is given. The `sensor_replay` track, for external estimators with an adapter, works from Python only: `Benchmark(track="sensor_replay", sensor_samples=...)` takes a function that returns the raw samples of a run. Other navigation programs run on whole recordings, pictures and lidar included, in the [scoreboard](SCOREBOARD.md).
- **Library code that no command uses**, only its tests and whoever imports it from `kestrel_tools`: `allan_variance`, `calibration`, `clock_analysis`, `sensor_profiles`, `noise_identification` and `profile_library` (IMU noise from a still log), `gnss_ingest` (RINEX 3, Android GnssLogger and UrbanNav files), `external_adapters` (runs an external estimator for `Benchmark`), `difficulty` (how hard a scenario's scene is) and `renderer_bridge` (camera velocities from an external renderer).

## External Dependencies Not Run Locally
- ROS 2 / `px4_msgs` compilation of `px4_bridge_node.cpp` and Docker Gazebo flights (`benchmarks/px4_gazebo.py`).
- External estimator binaries (`openvins`, `vins_fusion`), which report `status = "unavailable"` until installed with an adapter.
- External datasets (EuRoC, NTNU, UrbanNav) and full 30+ seed benchmark campaigns.
