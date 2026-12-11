<p align="center">
  <img src="docs/assets/kestrel-banner.svg" alt="Kestrel banner: a lawnmower survey track in blue with the filter estimate in orange drifting slowly after GPS is jammed, with growing uncertainty ellipses" width="900">
</p>

<h1 align="center">Kestrel</h1>

<p align="center"><strong>GPS-denied navigation and mission autonomy for a simulated UAV.</strong><br>The filter estimates where it is and how sure it is. The behavior tree decides what to do about it. Monte Carlo testing checks both.</p>

<p align="center">
  <a href="https://github.com/Darthh/kestrel-autonomy/actions/workflows/ci.yml"><img src="https://github.com/Darthh/kestrel-autonomy/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
  <a href="https://github.com/Darthh/kestrel-autonomy/actions/workflows/quality.yml"><img src="https://github.com/Darthh/kestrel-autonomy/actions/workflows/quality.yml/badge.svg" alt="Quality status"></a>
  <a href="https://github.com/Darthh/kestrel-autonomy/actions/workflows/ros2.yml"><img src="https://github.com/Darthh/kestrel-autonomy/actions/workflows/ros2.yml/badge.svg" alt="ROS 2 status"></a>
  <a href="https://darthh.github.io/kestrel-autonomy/"><img src="https://img.shields.io/badge/dashboard-live-257de0" alt="Live dashboard"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-257de0" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/C%2B%2B-17-333333" alt="C++17">
  <img src="https://img.shields.io/badge/Python-3.10%2B-333333" alt="Python 3.10 or newer">
</p>

Kestrel is a small autonomy stack for a multirotor surveying an area when GPS can't be trusted. A C++17 core runs a 21-state navigation filter (error-state, iterated or unscented Kalman filter), sensor-integrity monitoring, terrain-aided navigation, a behavior-tree mission engine with path planning and a runtime safety monitor, a VTOL airframe, multi-drone task allocation and search-and-rescue perception, in a closed loop against simulated vehicles, sensors, wind, faults and attacks. A Python harness flies every scenario across many random seeds, checks each run against written expectations, and publishes the results as a [static dashboard](https://darthh.github.io/kestrel-autonomy/).

Around the core: a replay of **real IMU data** (EuRoC MAV), **ROS 2** nodes with a **PX4** bridge, a **Cortex-M7 firmware** build checked against the desktop filter over a serial protocol, **MCAP** export for Foxglove, and CI that runs sanitizers, clang-tidy, coverage, fuzzing and an allocation-free benchmark gate. Every requirement in [`docs/REQUIREMENTS.md`](docs/REQUIREMENTS.md) is traced to the tests that verify it.

**Status: simulation study, plus one real-data replay.** Almost every number on this page comes from a seeded simulator using the sensor models described below, not from flight hardware. A passing test suite shows the software behaves as designed against those models. It does not show how it would fly. The exception is the [real-data section](#real-flight-data), which runs the filter on logged IMU data from a real quadrotor.

## Contents

- [Why Kestrel exists](#why-kestrel-exists)
- [What the project implements](#what-the-project-implements)
- [Architecture](#architecture)
- [Navigation filter](#navigation-filter)
- [Mission behavior tree](#mission-behavior-tree)
- [Scenarios and results](#scenarios-and-results)
- [Multi-drone search](#multi-drone-search)
- [Search-and-rescue perception](#search-and-rescue-perception)
- [Real flight data](#real-flight-data)
- [ROS 2, PX4 and Foxglove](#ros-2-px4-and-foxglove)
- [Embedded build and hardware-in-the-loop](#embedded-build-and-hardware-in-the-loop)
- [Dashboard](#dashboard)
- [Testing](#testing)
- [Requirements and traceability](#requirements-and-traceability)
- [Technology and repository map](#technology-and-repository-map)
- [Getting started](#getting-started)
- [Writing a scenario](#writing-a-scenario)
- [Limitations and next steps](#limitations-and-next-steps)
- [License](#license)

## Why Kestrel exists

A drone that loses GPS doesn't stop knowing where it is all at once. Its position estimate gets slowly worse. Whether that matters depends on what it is doing. It can keep surveying for minutes on visual odometry, but it should turn around well before its uncertainty could carry it across a geofence. And if every aiding sensor is gone, it should head home while it still has a fair idea where home is.

So the autonomy has to know what it doesn't know. In Kestrel the filter's covariance is an input to decisions, not just a debugging aid:

1. The **navigation filter** fuses IMU, GPS, barometer, magnetometer, delayed visual odometry and rotor drag, and reports a covariance that is checked for honesty (NEES consistency) across Monte Carlo runs.
2. **Integrity monitoring** decides which sensors to believe: innovation gates, sensor isolation and re-admission, a stuck-IMU detector, and a spoofing test against an independent GPS-free solution.
3. The **behavior tree** reads that covariance. It returns home when horizontal uncertainty grows past a limit, and its geofence check uses the estimated position plus 3-sigma plus braking distance.
4. The **simulator** keeps truth and estimate separate. The autonomy only ever sees the estimate, so navigation error turns into real path error, just as it would on a vehicle.
5. The **Python harness** turns "it seemed to work" into pass/fail checks over 20+ seeds per scenario, and every scenario file states its own expectations.

## What the project implements

| Capability | Implementation |
| --- | --- |
| State estimation | 21-state error-state Kalman filter (position, velocity, attitude, IMU biases, VO bias and scale, wind), Eigen. Iterated ESKF and error-state UKF variants behind one interface. |
| GPS-denied navigation | Visual-odometry velocity with estimated bias and scale factor; rotor-drag aiding, which makes air-relative velocity and wind observable from the accelerometer. |
| Sensor latency | VO arrives 80 ms late (250 ms in a stress scenario). The filter rewinds to the capture time, applies it, and replays IMU and measurements forward. |
| Integrity monitoring (FDIR) | Chi-square gates on every update; sensors isolated after repeated failures and re-admitted when healthy; stuck-IMU detector; slow-spoofing CUSUM test against a GPS-free reference filter. |
| Terrain-aided navigation | Particle filter matching laser-altimeter terrain heights against a map, fused as inflated position fixes when GPS is unavailable. |
| Mission autonomy | Behavior-tree engine (sequence with memory, reactive fallback, conditions, actions) running a lawnmower survey. |
| Path planning | A* around circular no-fly zones with line-of-sight shortcutting, an uncertainty-aware margin (10 m + 3σ), and re-planning when a zone appears mid-flight. |
| Runtime assurance | A simplex-style safety monitor between controller and vehicle: if following the command for 0.5 s and then braking would cross the fence, a no-fly zone or the terrain floor, it brakes instead. |
| VTOL airframe | Quad-plane model: hover take-off and landing, transition to wing flight, bank-limited L1 guidance, back-transition near home. Surveys 5× the area on one battery. |
| Multi-drone search | Consensus-based bundle algorithm (CBBA) over a lossy, range-limited radio; lanes of a failed drone are re-auctioned. |
| Search-and-rescue perception | Nadir camera with misses and false alarms, geolocation through the navigation estimate, and a multi-target tracker (GNN association, M-hit confirmation, track merging). |
| Contingency logic | Return home on lost link, low battery (distance-aware), geofence risk or navigation degradation; land in place on critical battery or IMU failure. |
| Guidance and control | Cascaded position-to-velocity-to-acceleration controller; landing uses the laser altimeter, so it works over hills. |
| Closed-loop simulation | Multirotor truth model at 200 Hz with rotor drag, gusty wind, terrain, sensor errors, scheduled outages, glitches, spoofing and sensor faults. |
| Reproducibility | Portable seeded RNG: the same scenario and seed replay bit for bit, and a unit test checks it. |
| Monte Carlo testing | Python runs every scenario × seed in parallel and checks each run against the `expect_*` lines in its scenario file. |
| Filter consistency | Ensemble-averaged NEES compared with chi-square bounds (Bar-Shalom's test), per scenario. |
| Real-data validation | The filter replays the real ADIS16448 IMU log of EuRoC `V1_02_medium` and is scored against motion-capture truth. Streamed from the 6 GB archive with HTTP range requests; never committed. |
| ROS 2 and PX4 | `kestrel_ros`: simulator, navigation and mission nodes that close the loop over ROS 2 Jazzy topics, with a launch test in CI. A PX4 bridge feeds Kestrel's estimate to EKF2 as external-vision odometry. |
| Embedded build and HIL | The filter cross-compiles for Cortex-M7 with no heap use. A device runs it behind a COBS + CRC-16 serial protocol; a HIL test checks its estimates against the desktop filter. |
| Performance budget | Benchmark of every filter operation; CI fails if the per-sample loop allocates. ESKF prediction takes about 0.5 µs. |
| Log export | Any run exports to MCAP (`foxglove.*` schemas, NED to ENU) with a ready-made Foxglove Studio layout. |
| Quality gates | Linux GCC/Clang, macOS and Windows MSVC builds; AddressSanitizer + UBSan; clang-tidy with warnings as errors; line coverage; libFuzzer on the scenario parser and the device's serial input. |
| Requirements traceability | 32 requirements, each mapped to unit tests, scenarios or CI jobs; a checker fails CI on a dangling reference or an untraced test. |
| Results dashboard | Dependency-free HTML/SVG dashboard built from the runs and deployed to GitHub Pages by CI: flight playback, seed comparison, failing-only filter, CSV export, and study panels for the swarm, filter variants, sensitivity and real data. |

## Architecture

```mermaid
flowchart LR
    Scenario["Scenario file<br/>outages · link loss · battery · fence"]
    subgraph World["Simulated world (truth)"]
        Vehicle["Vehicle dynamics<br/>multirotor, 200 Hz"]
        Sensors["Sensor models<br/>IMU · GPS · baro · mag · VO"]
    end
    subgraph Autonomy["Autonomy (sees estimates only)"]
        ESKF["Navigation filter<br/>ESKF · IESKF · UKF, 21 states"]
        FDIR["Integrity monitors<br/>gates · isolation · spoof CUSUM"]
        BT["Behavior tree<br/>10 Hz"]
        Ctrl["Position and velocity controller<br/>50 Hz"]
    end
    Vehicle --> Sensors --> FDIR --> ESKF
    ESKF -- "estimate + covariance" --> BT
    BT -- "guidance mode + target" --> Ctrl
    ESKF -- "estimate" --> Ctrl
    Ctrl -- "acceleration command" --> Vehicle
    Scenario --> Sensors
    Scenario --> BT
    ESKF --> Logs["telemetry.csv · events.csv · summary.json"]
    Logs --> Harness["Python harness<br/>metrics · rules · pytest"]
    Harness --> Dashboard["Static dashboard<br/>GitHub Pages"]
```

| Component | Responsibility | Rate |
| --- | --- | --- |
| `Vehicle` | Truth state; acceleration follows the command through a 0.25 s lag; body tilts to produce it; yaw follows the track. | 200 Hz |
| Sensor models | Noisy, biased IMU; GPS (σ 1.5 m horizontal); baro (σ 0.4 m); magnetometer yaw (σ 0.03 rad); VO body velocity (σ 0.1 m/s, Gauss-Markov bias, 2 % scale error, 80 ms latency); laser altimeter (σ 0.3 m). | 200 / 5 / 25 / 10 / 20 / 10 Hz |
| `NavFilter` (`Eskf`, `Ukf`) | Strapdown propagation, gated and delayed updates, covariance. A GPS-free twin runs alongside as the spoofing reference. | 200 Hz predict |
| Integrity | `SensorHealth`, `StuckDetector`, `SpoofMonitor`, `TerrainNav` (particle filter). | per sensor |
| `Mission` | Behavior tree, contingency checks, lawnmower waypoints, landing detection. | 10 Hz |
| Controller | Position error to velocity setpoint to acceleration command, with limits. | 50 Hz |
| `runScenario` | Wires it together, logs 10 Hz telemetry and every decision. | — |

## Navigation filter

The filter follows Solà, *Quaternion kinematics for the error-state Kalman filter* (2017). The nominal state is propagated with the IMU. A small error state, with the attitude error expressed in the body frame, carries the covariance. Corrections are injected into the nominal state after each accepted update. [`docs/DESIGN.md`](docs/DESIGN.md) has the equations and the Jacobians.

| Error state | Size | Model |
| --- | --- | --- |
| Position, velocity | 3 + 3 | Strapdown kinematics in NED |
| Attitude | 3 | Local (body-frame) rotation error |
| Accelerometer, gyro bias | 3 + 3 | Random walk |
| VO velocity bias | 3 | First-order Gauss-Markov, σ 0.15 m/s, τ 200 s |
| VO scale factor | 1 | Slow random walk around 1 |
| Wind (north, east) | 2 | Random walk matched to the gust spectrum |

| Measurement | Model | Notes |
| --- | --- | --- |
| GPS position | `p` | Gated at χ²(3) 99.9 %; isolated after repeated failures |
| Barometer | `−p_z` | Altitude; isolated and re-admitted on faults |
| Magnetometer | yaw of `R` | Wrapped residual; Jacobian by central differences |
| Visual odometry | `s·Rᵀv + b_vo` | Delayed: applied at capture time, then replayed |
| Rotor drag | `b_a,xy − k·(Rᵀ(v − w))_xy` | Horizontal specific force; makes wind and air-relative velocity observable |
| Terrain fix | `p_xy` | Particle-filter mean, inflated 3× because it shares the filter's velocity |

**One interface, three filters.** `Eskf` (with `iterations > 1` it becomes an iterated, Gauss-Newton update) and `Ukf` (sigma points in the 21-D error space, mapped onto the state with ⊞ so attitude never leaves SO(3)) share the `NavFilter` base, which owns gating and the delay buffer. Scenario files pick one with `filter = eskf | ieskf | ukf`, and the test suite holds the alternatives to the same expectations.

**Delayed measurements.** The base class keeps the last 64 IMU steps (state, covariance, IMU sample, measurements applied). A measurement that is *d* steps old rewinds to that step, is applied there, and the filter replays forward. A unit test checks that a measurement applied 10 steps late gives the same state, to 1e-9, as applying it on time.

**Cost.** Covariance propagation multiplies by F's non-zero blocks only. It is about 25× cheaper than a dense 21×21 product and checked against the dense form in a test. 300 closed-loop runs (two filters each) take about 20 s on a laptop.

**Consistency.** Kestrel averages NEES across all seeds at each timestep and checks it against the two-sided 95 % chi-square bounds for 3N degrees of freedom. Across the 13 scenarios where the filter is told the truth, the average NEES is about **3.0** (3.00 is ideal). The two spoofing scenarios are excluded on purpose, because the filter is being fed lies.

## Mission behavior tree

```text
Root (reactive fallback: re-checks from the top every tick)
├── EmergencyLand   BatteryCritical → LandInPlace
├── ReturnToHome    RthRequired → FlyHome → Land
└── Mission         Takeoff → Survey → FlyHome → Land
```

The root re-evaluates higher-priority branches every tick and halts lower ones when they take over. A halted branch starts again from its first child the next time it runs. Sequences remember their running child, so an action like `FlyHome` isn't restarted on every tick.

| Rule | Behavior |
| --- | --- |
| Geofence | Return home when `estimated distance + 3σ + braking distance + 15 m ≥ fence radius`, so the turn happens before the true position could cross, and before the runtime safety monitor's tighter 2 m margin would need to step in. |
| Navigation degraded | Return home when horizontal 1-sigma exceeds `nav_sigma_max` (25 m by default). |
| Lost link | Return home when no C2 heartbeat has arrived for `link_timeout` (3 s). |
| Low battery | Return home when battery is below `reserve + cost of getting home from here`, so the threshold moves with distance. |
| Critical battery | Land where the vehicle is, preempting everything else. |
| Safety monitor holding | If the runtime safety monitor has overridden the tree for 15 s, the tree gives up the leg and goes home. |
| IMU failure | A gyro or accelerometer axis that repeats the same reading for 0.5 s trips the stuck-sensor detector. The filter stops believing that axis and widens attitude uncertainty, and the vehicle lands where it is. |
| Latching | The first return-home reason is latched and logged. Later conditions don't change the decision. |

## Scenarios and results

Each scenario is a plain-text file in [`scenarios/`](scenarios). The numbers below are the worst case over 20 seeds per scenario: 440 single-vehicle runs (about 39 simulated hours) plus the swarm runs and the dashboard studies, under 5 minutes of wall time in all. CI rebuilds them on every push. All runs use 4 m/s gusty wind unless stated.

**Navigation and integrity**

| Scenario | What happens | Outcome (20/20) | Worst case over 20 seeds |
| --- | --- | --- | --- |
| `nominal` | Full survey, all sensors healthy | `completed` | 0.43 m horizontal RMSE with GPS (GPS σ is 1.5 m); lands within 0.73 m of home |
| `gps_denied_survey` | GPS jammed for 240 s mid-survey | `completed` | **6.5 m** worst drift over about 2.2 km flown without GPS (0.3 %) |
| `vo_latency` | Same outage, VO 250 ms late | `completed` | 6.6 m worst drift: delayed fusion costs almost nothing |
| `gps_vo_loss` | GPS jammed, then visual odometry lost | `rth:nav_degraded` | Turns home about 64 s after losing VO; lands up to 85 m off, inside the filter's 3σ |
| `terrain_nav` | Same losses, over hills with a laser altimeter | `completed` | Terrain matching lets it **finish the survey**; worst error 41 m (1–4 m while surveying) |
| `gps_glitch` | GPS jumps 80 m for 30 s | `completed` | Gate rejects the glitch; worst error 2.4 m |
| `gps_spoof` | GPS walked away at 0.5 m/s, inside every gate | `completed` | Spoof detected within 28 s; RMSE 3.9 m, worst 12 m |
| `gps_spoof_unmonitored` | Same attack, monitor off | `completed` | RMSE at least 8.8 m and up to 44 m: the attack is real |
| `imu_fault` | Yaw gyro freezes mid-survey | `emergency_land` | Detected in 0.5 s; lands in place with the filter still consistent |
| `baro_fault` | Barometer jumps 15 m, later freezes | `completed` | Isolated and re-admitted; worst vertical error 2.0 m |
| `mag_disturbance` | Magnetometer off by 20° for 110 s | `completed` | Isolated; worst yaw error 7.6° |
| `high_wind` | 10 m/s wind with 1.5 m/s gusts | `completed` | Wind estimated to 0.2 m/s RMS from rotor drag |

**Mission autonomy**

| Scenario | What happens | Outcome (20/20) | Worst case over 20 seeds |
| --- | --- | --- | --- |
| `link_loss` | C2 link drops and stays down | `rth:link_lost` | Decision 3.0 s after loss (timeout 3 s, 10 Hz loop) |
| `low_battery` | Starts at 40 % charge | `rth:battery_low` | Turns back early, lands with at least 16.2 % (reserve 12 %) |
| `geofence` | Survey plan crosses a 330 m fence | `rth:geofence` | Furthest true point 15.4 m inside the fence; the safety monitor never had to act |
| `no_fly_zone` | Two no-fly zones inside the survey | `completed` | Every leg routed around them; true path never closer than 9.3 m to a zone edge |
| `no_fly_popup` | A zone appears across the path at t = 120 s | `completed` | Re-planned on the spot; closest approach 10.5 m |
| `nfz_unplanned` | Planner off, mission flies at a zone | `rth:safety_blocked` | Safety monitor brakes and holds it out (closest 5.1 m), then the tree gives up and goes home |
| `vtol_survey` | VTOL surveys 1.2 × 1.0 km | `completed` | Transitions, wing survey and hover landing; lands with at least 46 % battery |
| `multirotor_long_survey` | Same area, multirotor | `rth:battery_low` | Can't cover it on one battery; goes home part-way with 16 % |

**Swarm and perception**

| Scenario | What happens | Result |
| --- | --- | --- |
| `swarm_search` | 3 drones, 9 lanes, radio drops 30 % of broadcasts, one drone fails at 150 s | 20/20 seeds cover every lane, 0 lanes flown twice, the failed drone's 2 unfinished lanes re-auctioned every time, coverage done in about 7 minutes |
| `sar_search` | Find 10 people with a downward camera | 20/20 find everyone, no false tracks; worst location error 1.3 m |
| `sar_gps_denied` | Same search, GPS jammed for 240 s | 20/20 find everyone; worst location error 4.9 m, always inside the tracker's own 3σ |

Zero false spoofing alarms in 520 honest runs (40 seeds × 13 scenarios). The highest honest CUSUM reached 8.7 against an alarm threshold of 40.

## Multi-drone search

`kestrel_swarm` flies several full stacks (vehicle, filters, integrity, mission) in lockstep. Survey rows become lanes, and each drone runs a simplified **consensus-based bundle algorithm** (Choi, Brunet & How, 2009):

- **Bidding.** Each drone adds the lane with the best marginal score, inserted at its best place in its flight path. The score is time-discounted, Σ R·λ^(finish time), which keeps marginal gains diminishing so the auction converges.
- **Time-consistent bids.** Bids use the *absolute* finish time and are re-scored every round. A lane changes hands only if the newcomer would really finish it sooner, by a 5 % margin. Two bugs found by the Monte Carlo runs led here: lanes ping-ponging between drones, and a drone sitting idle behind a stale, optimistic claim.
- **Consensus.** Each drone broadcasts its own claims once a second over a radio that drops 30 % of messages and has limited range. A drone is the only authority on its own claims, done flags only ever turn on, and losing a lane releases every lane bid after it.
- **Failure.** A drone silent for 10 s is presumed lost, and its unfinished lanes go back to auction.

## Search-and-rescue perception

A nadir camera (80° cone) sees people with 85 % probability per frame, plus occasional false alarms. Each detection is **geolocated with the navigation estimate**: the ray from the estimated camera pose is intersected with the ground. Its covariance combines position, altitude-along-the-ray and attitude error. Navigation error therefore becomes location error, and the tracker knows by how much.

The tracker associates detections by global nearest neighbour inside a χ² gate and confirms a track after 3 hits. It never lets a track claim more certainty than the shared navigation error allows (detections made around the same time share it). It merges split tracks, but never two tracks that were ever detected in the same frame, because one person gives at most one detection per frame. Each of those rules came from a failure in the Monte Carlo runs.

## Real flight data

Simulation can only show the filter agrees with its own models. To test it against a real IMU, `kestrel_replay` runs it on the [EuRoC MAV dataset](https://projects.asl.ethz.ch/datasets/euroc-mav/) (ETH Zurich): sequence `V1_02_medium`, 83 s of aggressive indoor flight, with the ADIS16448 IMU logged at 200 Hz and Vicon motion capture as truth.

EuRoC has no GPS, barometer or magnetometer, and Kestrel has no camera pipeline, so the aiding is synthesised from the motion-capture truth plus noise: position fixes at 10 Hz, VO-style velocity, height and heading. **The IMU data is real**, so this tests the strapdown model, bias estimation and, above all, whether the covariance is honest about real inertial errors. Each mode runs over 10 seeds of aiding noise.

| IMU noise model | Mode | Horizontal RMSE | Worst | Average NEES (ideal 3) | Time in 95 % band |
| --- | --- | --- | --- | --- | --- |
| Datasheet | Aided throughout | 0.039 m | 0.12 m | 4.93 | 58 % |
| Datasheet | Position fixes stop at 15 s | 0.209 m | 0.62 m | 7.45 | 25 % |
| Datasheet | Free-inertial after 15 s | 41.2 m | 93.9 m | 57.8 | 14 % |
| Datasheet × 8 | Aided throughout | 0.032 m | 0.12 m | 3.20 | 91 % |
| Datasheet × 8 | Position fixes stop at 15 s | 0.124 m | 0.30 m | 3.47 | 88 % |
| Datasheet × 8 | Free-inertial after 15 s | 27.7 m | 84.9 m | 2.67 | 83 % |

With the datasheet's noise figures the filter is **overconfident** on real data, badly so in free-inertial flight. Real MEMS errors include scale factor, axis misalignment, vibration and temperature effects that a white-noise-plus-random-walk model leaves out. Inflating all four IMU noise terms by 8× makes the filter consistent in every mode, and also *more accurate*, because the filter stops over-trusting its own prediction. VIO systems commonly inflate EuRoC's datasheet figures by a similar or larger factor. The factor was chosen on this one sequence; testing it on other sequences is listed under [limitations](#limitations-and-next-steps).

```bash
PYTHONPATH=tools python -m kestrel_tools.euroc V1_02_medium --evaluate   # streams ~670 MB once, then replays
```

The fetcher reads only the one sequence out of a 6 GB archive, using HTTP range requests and a streaming ZIP reader. The data is licensed for non-commercial use, stays in the git-ignored `data/` folder, and is never committed.

## ROS 2, PX4 and Foxglove

[`ros2/kestrel_ros`](ros2/kestrel_ros) wraps the same core library as ROS 2 Jazzy nodes:

| Node | Subscribes | Publishes |
| --- | --- | --- |
| `kestrel_sim` | `/kestrel/accel_cmd` | IMU, position fix, altitude, heading, VO (stamped at capture time, delivered late), truth, battery |
| `kestrel_nav` | the sensor topics | `/kestrel/odometry` with covariance, at 50 Hz |
| `kestrel_mission` | odometry, battery | `/kestrel/accel_cmd`, the active tree branch, and the outcome |
| `kestrel_px4_bridge` | `/fmu/out/sensor_combined`, `/fmu/out/vehicle_gps_position` | `/fmu/in/vehicle_visual_odometry` |

The navigation node applies every measurement at the time in its header stamp, so the filter's delayed-measurement replay absorbs both sensor latency and reordering between topics. CI builds the package in a `ros:jazzy` container and runs a `launch_testing` test that flies the nominal survey over ROS topics and expects `completed`. The PX4 bridge builds against `px4_msgs` (release 1.15) in a second job, so PX4's EKF2 can fuse Kestrel's estimate as external vision while GPS is jammed. It has not been flown in PX4 SITL.

Any simulator run exports to [MCAP](https://mcap.dev) for [Foxglove Studio](https://foxglove.dev):

```bash
PYTHONPATH=tools python -m kestrel_tools.mcap_export --scenario gps_vo_loss --seed 3 -o loss.mcap
```

The file has truth and estimated poses and transforms, a 3D scene (route, geofence, no-fly zones, paths, live 3-sigma ellipse), every telemetry column on `/telemetry`, and the decision log on `/events`. Coordinates are converted from NED to ENU for the 3D panel. Open it with the layout in [`docs/foxglove/kestrel-layout.json`](docs/foxglove/kestrel-layout.json).

## Embedded build and hardware-in-the-loop

The filter was written for embedded use from the start: fixed-size Eigen matrices, a preallocated delay buffer, and no allocation after construction. Three checks hold it to that:

- **Benchmark gate.** `kestrel_bench` replaces `operator new`, counts allocations over thousands of filter steps, and fails CI if the per-sample loop allocates. Typical times on a desktop CPU:

  | Filter | Predict (200 Hz) | GPS update | VO update | VO update, 80 ms late |
  | --- | --- | --- | --- | --- |
  | ESKF | 0.46 µs | 0.46 µs | 0.54 µs | 9.4 µs |
  | Iterated ESKF | 0.51 µs | 0.65 µs | 0.57 µs | 9.9 µs |
  | UKF | 11.9 µs | 10.7 µs | 5.7 µs | 164 µs |

- **Cross-compile.** CI builds the device firmware with `arm-none-eabi-g++` for a Cortex-M7 (`-mcpu=cortex-m7 -mfpu=fpv5-d16`), with `EIGEN_NO_MALLOC` so any hidden heap use fails at run time, and reports its size.
- **Serial protocol and HIL.** [`firmware/`](firmware) defines COBS-framed messages with CRC-16 (IMU, GPS, baro, mag, VO in; estimates out). `kestrel_hil_feed` scripts a flight and writes the sensor stream plus the desktop filter's reference estimates. The HIL test pipes the stream through the device (the host build in CI, or a board over a serial port with `--port`) and requires its 900 estimates to match the desktop filter exactly. They do, to 0.0 m. A second test corrupts frames and checks the device drops them and recovers. A fuzzer feeds the device random bytes.

The board-side UART functions are weak stubs for a real HAL to override. No physical board has been tested yet.

## Dashboard

The dashboard is a static page built from the Monte Carlo runs: no server and no external scripts. It works from `file://` and is deployed to **[darthh.github.io/kestrel-autonomy](https://darthh.github.io/kestrel-autonomy/)** by CI.

<p align="center">
  <img src="docs/assets/dashboard-overview.png" alt="Dashboard overview: 440 of 440 runs passing across 22 scenarios and 20 seeds, average NEES 3.02, worst drift without GPS 6.5 m, lost-link decision 3.0 s, geofence margin 15.4 m, with a failing-only filter, a CSV download, and the scenario table" width="900">
</p>

<p align="center">
  <img src="docs/assets/dashboard-explorer.png" alt="Run explorer for the GPS-and-VO-loss scenario: top-down flight path with truth and estimate diverging after the return-home decision and a playback slider, position error growing inside the 3-sigma bound, and a behavior-tree timeline aligned with GPS and VO outages" width="900">
</p>

<p align="center">
  <img src="docs/assets/dashboard-studies.png" alt="Study panels: ESKF, iterated ESKF and UKF with near-identical consistency and accuracy; benchmark timings with zero heap allocations; a heatmap of worst drift rising from 2.1 m to 9.8 m with outage length and VO bias; and the EuRoC real-data table, overconfident with datasheet noise and consistent with 8x inflation" width="900">
</p>

| View | What it shows |
| --- | --- |
| Summary tiles | Runs passing, average NEES, worst GPS-denied drift, lost-link decision time, geofence margin. |
| Scenario table | Pass counts, ensemble NEES, worst landing error. Select a row to explore that scenario. |
| Flight path | Top-down truth, estimate and planned route, no-fly zones, and search targets with their tracks. Press Play, or drag the time slider, to watch the vehicle and its 3-sigma circle move. Compare with another seed, drawn dashed. |
| Error and 3-sigma | Horizontal error against the filter's own bound, with outage windows shaded. |
| Behavior timeline | Active tree branch over time, aligned with GPS, VO and link availability. |
| Error across seeds | Every seed as a faint line, plus the median error and median 3-sigma. |
| Ensemble NEES | Average NEES against its 95 % chi-square band. |
| VO bias | Estimated vs true visual-odometry bias. |
| Expectations and events | Every check's worst value and limit, and the run's full decision log. |
| Failing only, CSV | Filter the scenario table to failing scenarios; download every scenario × seed result as CSV. |
| Multi-drone search | Each drone's track, which drone finished each lane, and where one was lost. |
| Filter variants | ESKF, iterated ESKF and UKF on the two hardest scenarios (consistency, RMSE, worst error), plus the benchmark timings and allocation counts. |
| Sensitivity heatmap | Worst drift without GPS against outage length (60–240 s) and VO bias (0.05–0.35 m/s). |
| Real flight data | The EuRoC replay results, datasheet and inflated noise. |

Light and dark themes follow the system setting, with a toggle. The three series colors pass colorblind-safety checks in both themes. Every chart has a legend and hover readouts, the time charts and timeline also work from the keyboard, and the tables carry the same information without relying on color.

## Testing

| Layer | What it checks | Where |
| --- | --- | --- |
| C++ unit tests (GoogleTest, 60) | Behavior-tree semantics and preemption. A* routes and safety-monitor interventions; CBBA convergence, outbidding, re-auction; camera footprint, geolocation error propagation, track confirmation, merging and separation. For ESKF, IESKF and UKF: gating, delayed-equals-on-time fusion, covariance symmetric and positive definite after mixed updates. Plus Kalman gain by hand, UKF = KF on a linear measurement, every Jacobian against finite differences, sparse = dense covariance propagation, spoof CUSUM (quiet on honest data, catches a slow walk), sensor isolation and re-admission, stuck-sensor detection, terrain particle filter convergence, closed-loop runs, and bit-for-bit replay. | [`tests/`](tests) |
| Scenario regression (pytest) | Every scenario × seed meets its `expect_*` lines; every scenario's ensemble NEES stays in bounds; the iterated ESKF and UKF meet the same expectations; the simulator rejects unknown scenario keys. | [`tools/tests/`](tools/tests) |
| Metric logic (pytest) | NEES with cross-covariance, glitch-window metrics, window parsing, rule pass/fail and unknown-rule errors on synthetic data. | [`tools/tests/test_metrics.py`](tools/tests/test_metrics.py) |
| Real data, HIL, export, traceability (pytest) | EuRoC replay accuracy and consistency (skipped until the data is fetched) and the streaming ZIP reader; device estimates equal the desktop filter's, corrupted frames are dropped; MCAP topics, counts and NED-to-ENU; the requirements table resolves. | [`tools/tests/`](tools/tests) |
| CI | Build with warnings on, run both suites and the allocation gate, fly 440 Monte Carlo runs plus the studies, deploy the dashboard. | [`ci.yml`](.github/workflows/ci.yml) |
| Quality CI | GCC, Clang, AppleClang and MSVC builds; ASan + UBSan over the C++ tests; clang-tidy (warnings are errors); coverage (91.6 % of lines, 95.7 % of functions in `src`, `include`, `apps` and `firmware`); 60 s of libFuzzer per target; Cortex-M7 cross-compile. | [`quality.yml`](.github/workflows/quality.yml) |
| ROS 2 CI | Build in `ros:jazzy`, fly the survey over ROS topics with `launch_testing`, build the PX4 bridge against `px4_msgs`. | [`ros2.yml`](.github/workflows/ros2.yml) |

The scenario suite uses 5 seeds by default to keep CI quick. The swarm test runs 3 seeds (`KESTREL_SWARM_SEEDS`). Set `KESTREL_SEEDS=20` for a heavier run. At the defaults 154 Python tests pass, with 2 skipped (3 when the EuRoC data hasn't been fetched).

## Requirements and traceability

[`docs/REQUIREMENTS.md`](docs/REQUIREMENTS.md) lists 32 requirements across navigation, integrity, mission, planning and assurance, swarm, perception and software. Each one names what verifies it: GoogleTest cases, pytest tests, scenarios (whose `expect_*` rules run on every seed) or CI jobs. For example:

| ID | Requirement | Verified by |
| --- | --- | --- |
| INT-3 | A slow GPS spoof that passes the gate is detected, with no false alarm on honest GPS. | `SpoofMonitor.*` unit tests, `gps_spoof`, `gps_spoof_unmonitored` |
| SAF-1 | The runtime monitor keeps the vehicle out of no-fly zones and away from terrain even when the planner is off. | `SafetyMonitor.*` unit tests, `nfz_unplanned` |
| SW-3 | The filter's per-sample loop makes no heap allocation. | the CI benchmark gate |

`python -m kestrel_tools.trace` checks the table against the code. It fails on a reference to a test, scenario or job that doesn't exist, on a requirement with nothing verifying it, and on any scenario or C++ test that traces to no requirement. It runs in CI as part of the pytest suite.

## Technology and repository map

| Layer | Stack |
| --- | --- |
| Core | C++17, Eigen 3.4 (header-only), CMake 3.20+ |
| Tests | GoogleTest 1.17, pytest |
| Harness | Python 3.10+, NumPy, PyYAML, mcap |
| Robotics | ROS 2 Jazzy (rclcpp, launch_testing), px4_msgs, Foxglove (MCAP) |
| Embedded | arm-none-eabi-g++ (Cortex-M7), COBS + CRC-16 framing |
| Quality | AddressSanitizer, UBSan, clang-tidy, gcovr, libFuzzer |
| Dashboard | Vanilla JavaScript, inline SVG, no build step |
| CI/CD | GitHub Actions, GitHub Pages |

```text
.
├── apps/kestrel_sim.cpp        # CLI: run one scenario, write telemetry/events/summary
├── apps/kestrel_swarm.cpp      # CLI: multi-drone search, write swarm.json
├── apps/kestrel_replay.cpp     # CLI: run the filter on a real EuRoC IMU log
├── apps/kestrel_bench.cpp      # Filter timings; fails if the hot loop allocates
├── apps/kestrel_hil_feed.cpp   # Scripted flight -> sensor frames + reference estimates
├── firmware/                   # Serial protocol (COBS, CRC-16), device loop, host and MCU mains
├── fuzz/                       # libFuzzer targets: scenario parser, device serial input
├── ros2/kestrel_ros/           # ROS 2 nodes, PX4 bridge, launch file, launch test
├── cmake/Quality.cmake         # Sanitizer, coverage and fuzzing options
├── include/kestrel/
│   ├── bt.hpp                  # Behavior-tree engine
│   ├── config.hpp              # key = value scenario parser
│   ├── integrity.hpp           # Sensor health, stuck detector, spoofing CUSUM
│   ├── mission.hpp             # Mission tree, contingency rules, controller
│   ├── nav.hpp                 # State layout, propagation, measurement models, Jacobians
│   ├── nav_filter.hpp          # NavFilter base (gating, delay replay), Eskf, Ukf
│   ├── perception.hpp          # SAR camera, geolocation, multi-target tracker
│   ├── planner.hpp             # No-fly zones, A* with shortcutting
│   ├── safety.hpp              # Runtime safety monitor (simplex)
│   ├── scenario.hpp            # Typed, validated scenario
│   ├── sensors.hpp             # Sensor error model (overridable per scenario)
│   ├── simulation.hpp          # AgentSim: closed loop truth -> sensors -> filter -> autonomy
│   ├── swarm.hpp               # CBBA task allocation and the swarm runner
│   ├── terrain.hpp             # Procedural terrain and the terrain-matching particle filter
│   └── vehicle.hpp             # Truth dynamics: drag, wind, ground contact, sensors
├── src/                        # Implementations of the above
├── tests/                      # GoogleTest unit and closed-loop tests
├── scenarios/*.cfg             # 23 scenarios, each with its own expectations
├── tools/kestrel_tools/
│   ├── runner.py               # Run the simulator, load its output, run in parallel
│   ├── metrics.py              # Error, NEES, ensemble NEES, mission metrics
│   ├── rules.py                # expect_* lines -> pass/fail checks
│   ├── dashboard.py            # Monte Carlo suite and studies -> site/
│   ├── euroc.py                # Stream one EuRoC sequence; score the replay
│   ├── hil.py                  # Drive the device over serial, compare with the desktop filter
│   ├── mcap_export.py          # Run -> MCAP for Foxglove
│   └── trace.py                # Requirements traceability checker
├── tools/tests/                # pytest suites
├── dashboard/                  # index.html, app.js, style.css (copied into site/)
├── docs/DESIGN.md              # Filter equations, Jacobians, design decisions
├── docs/REQUIREMENTS.md        # Requirements, each traced to what verifies it
├── docs/results/euroc.json     # Real-data results shown in the README and dashboard
├── docs/foxglove/              # Foxglove Studio layout
└── .github/workflows/          # ci.yml (tests, dashboard), quality.yml, ros2.yml
```

## Getting started

### Requirements

- A C++17 compiler: GCC 9+, Clang 10+ or Visual Studio 2019+
- CMake 3.20+
- Python 3.10+ with `pip install -r requirements.txt`

CMake downloads GoogleTest, and Eigen if it isn't installed, both pinned by SHA-256.

### Build and test

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel
ctest --test-dir build --output-on-failure
python -m pytest
```

On Windows with Visual Studio, add `--config Release` to the build command and `-C Release` to `ctest`. The simulator ends up at `build/kestrel_sim.exe` either way, which is where the Python harness looks. Set `KESTREL_SIM` to use a binary somewhere else.

### Run one scenario

```bash
./build/kestrel_sim scenarios/gps_vo_loss.cfg --seed 3 --out runs/demo
./build/kestrel_sim scenarios/nominal.cfg --set gps_outages=60-200 --set fence_radius=300
```

Each run writes `telemetry.csv` (10 Hz truth, estimate, covariance, sensor flags, active behavior), `events.csv` (every decision and sensor change) and `summary.json`.

### Build the dashboard

```bash
PYTHONPATH=tools python -m kestrel_tools.dashboard --seeds 20
```

Then open `site/index.html`. On Windows PowerShell, set `$env:PYTHONPATH = "tools"` first.

### Other tools

```bash
./build/kestrel_bench                                          # filter timings and allocation check
./build/kestrel_hil_feed --out runs/hil && PYTHONPATH=tools python -m kestrel_tools.hil --feed runs/hil
PYTHONPATH=tools python -m kestrel_tools.trace                 # requirements traceability
colcon build --base-paths ros2 && colcon test --base-paths ros2   # in a ROS 2 Jazzy environment
cmake -S . -B build-asan -DKESTREL_SANITIZE=ON                 # GCC or Clang
```

## Writing a scenario

A scenario is a `key = value` file. Unknown keys are an error, so a typo can't silently do nothing.

```ini
name = link_loss
description = C2 link drops mid-survey. Lost-link timeout triggers return to home.
link_losses = 150-600

expect_outcome = rth:link_lost
expect_rth_after_link_loss_max = 3.2
expect_landing_error_max = 3
expect_anees_in_bounds_min = 0.85
```

| Key | Default | Meaning |
| --- | --- | --- |
| `duration`, `altitude`, `cruise_speed` | 600 s, 40 m, 10 m/s | Run length and flight profile |
| `survey`, `survey_spacing` | `100 -150 400 150`, 60 m | Survey rectangle (north0 east0 north1 east1) and row spacing |
| `fence_radius` | 800 m | Circular geofence around home |
| `battery_start`, `battery_reserve`, `battery_critical` | 100, 12, 6 % | Battery model and thresholds |
| `link_timeout`, `nav_sigma_max` | 3 s, 25 m | Contingency thresholds |
| `gps_outages`, `vo_outages`, `link_losses` | none | Time windows such as `40-280, 400-420` |
| `gps_glitches`, `gps_glitch_offset` | none, 80 m | Windows in which GPS reports a position offset north |
| `gps_spoofs`, `gps_spoof_rate` | none, 0.5 m/s | Windows in which GPS walks east |
| `gyro_stuck`, `gyro_stuck_axis` | none, 2 | A gyro axis freezes at its last reading |
| `baro_frozen`, `baro_biases`, `baro_bias` | none, none, 15 m | Barometer freezes, or reads high |
| `mag_disturbances`, `mag_disturbance` | none, 0.35 rad | Magnetometer heading offset |
| `wind_speed`, `wind_from`, `wind_gust` | 4 m/s, 270°, 0.8 m/s | Mean wind and Gauss-Markov gusts |
| `filter` | `eskf` | `eskf`, `ieskf` or `ukf` |
| `drag_aiding`, `spoof_monitor`, `terrain_nav` | 1, 1, 0 | Switch navigation features on or off |
| `terrain_amplitude` | 0 m | Hilly terrain (0 = flat) |
| Any `SensorSpec` field | see `sensors.hpp` | For example `vo_delay = 0.25` or `gps_sigma_h = 3` |
| `no_fly_zones` | none | Circles `north east radius[@t]`; `@t` makes a zone appear at t seconds |
| `path_planning`, `safety_monitor` | 1, 1 | Switch the planner or the runtime safety monitor off |
| `airframe`, `wing_speed` | `multirotor`, 18 m/s | `vtol` for the quad-plane |
| `sar_targets`, `camera_fov`, `detect_prob`, `false_alarm_rate` | 0, 80°, 0.85, 0.05 | Search-and-rescue targets and camera |
| `agents`, `agent_failures`, `comm_drop`, `comm_range` | 1, none, 0, 1000 m | Swarm scenarios (`kestrel_swarm`); failures look like `1@150` |

Expectations (`expect_*`) are read only by the Python harness. They cover outcome, accuracy (`rmse_max`, `max_error_max`, `denied_error_max`, `vertical_error_max`, `yaw_error_max_deg`, `wind_error_max`), decisions and timing (`rth_after_link_loss_max`, `spoof_detected_within`, `imu_fault_within`), safety (`fence_respected`, `min_battery`, `landing_within_3sigma`), required `events`, and the ensemble check `anees_in_bounds_min`. The full list is in [`tools/kestrel_tools/rules.py`](tools/kestrel_tools/rules.py). An unknown `expect_` key fails the test rather than being skipped.

## Limitations and next steps

- **Simplified vehicle.** The truth model is a point mass with first-order acceleration response, kinematic attitude, linear rotor drag and a speed cap. It has no rotor dynamics or actuator saturation, and the controller isn't tuned for real hardware.
- **Matched noise models.** In simulation the filter is tuned with the same noise parameters the simulator uses, including the wind-gust spectrum. The real-data replay shows what happens without that luxury: datasheet IMU noise makes the filter overconfident, and an 8× inflation fixes it.
- **Real data is one sequence, with synthetic aiding.** The 8× factor was chosen on `V1_02_medium` and should be checked on other EuRoC sequences. Position, velocity, height and heading aiding are made from motion capture, so only the IMU side is real. Real VO would bring its own correlated errors.
- **Embedded and HIL.** The cross-compiled firmware uses double precision, which suits the M7's double-precision FPU; a single-precision build for smaller parts would need its own consistency checks. CI runs the device as a host program; it has not run on a physical board.
- **ROS 2 and PX4.** The ROS 2 test closes the loop around Kestrel's own simulator. The PX4 bridge is checked by building it, not by flying it in PX4 SITL or Gazebo.
- **No invariant EKF.** The ESKF, iterated ESKF and UKF are compared; an invariant EKF, whose consistency does not depend on the linearisation point, is the obvious next variant.
- **Terrain fixes are not independent.** The terrain particle filter moves with the navigation filter's velocity, so its fixes are correlated with the filter. They are inflated 3×, and that scenario's consistency is held to a lower bar (75–85 % inside depending on seed count). A tightly coupled design would avoid this.
- **Spoofing.** The CUSUM test catches a 0.5 m/s walk in 13–38 s. Slower walks take longer, and anything inside the GPS-free reference's own uncertainty can't be told apart from honest GPS.
- **VTOL is a quad-plane, not a tail-sitter.** Hover uses level-body lift rotors. A tail-sitter's nose-up hover would need a different attitude parameterisation for the magnetometer's yaw. The safety monitor's braking backup assumes hover, so it guards hover flight only.
- **Perception is a detector model.** There is no image rendering or neural detector; detections are drawn from the true geometry with misses, pixel noise and false alarms, and the ground is flat.
- **Swarm radio is idealised.** Broadcasts are lost at random and beyond a range limit, with no latency or bandwidth limit. The swarm uses the multirotor only.
- **VO is a velocity model, not a pipeline.** There is no camera or feature tracking. VO is simulated as delayed, scaled body-frame velocity with white noise plus a slowly varying bias.

## License

Code is distributed under the [MIT License](LICENSE). The filter follows the published error-state formulation by Joan Solà; any mistakes in the implementation are mine.
