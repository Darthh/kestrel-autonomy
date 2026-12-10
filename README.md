<p align="center">
  <img src="docs/assets/kestrel-banner.svg" alt="Kestrel banner: a lawnmower survey track in blue with the filter estimate in orange drifting slowly after GPS is jammed, with growing uncertainty ellipses" width="900">
</p>

<h1 align="center">Kestrel</h1>

<p align="center"><strong>GPS-denied navigation and mission autonomy for a simulated UAV.</strong><br>The filter estimates where it is and how sure it is. The behavior tree decides what to do about it. Monte Carlo testing checks both.</p>

<p align="center">
  <a href="https://github.com/Darthh/kestrel-autonomy/actions/workflows/ci.yml"><img src="https://github.com/Darthh/kestrel-autonomy/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
  <a href="https://darthh.github.io/kestrel-autonomy/"><img src="https://img.shields.io/badge/dashboard-live-257de0" alt="Live dashboard"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-257de0" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/C%2B%2B-17-333333" alt="C++17">
  <img src="https://img.shields.io/badge/Python-3.10%2B-333333" alt="Python 3.10 or newer">
</p>

Kestrel is a small autonomy stack for a multirotor surveying an area when GPS can't be trusted. A C++17 core runs an 18-state error-state Kalman filter, a behavior-tree mission engine and a cascaded controller in a closed loop against a simulated vehicle and its sensors. A Python harness flies every scenario across many random seeds, checks each run against written expectations, and publishes the results as a [static dashboard](https://darthh.github.io/kestrel-autonomy/).

**Status: simulation study.** Every number on this page comes from a seeded simulator using the sensor models described below, not from flight hardware. A passing test suite shows the software behaves as designed against those models. It does not show how it would fly.

## Contents

- [Why Kestrel exists](#why-kestrel-exists)
- [What the project implements](#what-the-project-implements)
- [Architecture](#architecture)
- [Navigation filter](#navigation-filter)
- [Mission behavior tree](#mission-behavior-tree)
- [Scenarios and results](#scenarios-and-results)
- [Dashboard](#dashboard)
- [Testing](#testing)
- [Technology and repository map](#technology-and-repository-map)
- [Getting started](#getting-started)
- [Writing a scenario](#writing-a-scenario)
- [Limitations and next steps](#limitations-and-next-steps)
- [License](#license)

## Why Kestrel exists

A drone that loses GPS doesn't stop knowing where it is all at once. Its position estimate gets slowly worse. Whether that matters depends on what it is doing. It can keep surveying for minutes on visual odometry, but it should turn around well before its uncertainty could carry it across a geofence. And if every aiding sensor is gone, it should head home while it still has a fair idea where home is.

So the autonomy has to know what it doesn't know. In Kestrel the filter's covariance is an input to decisions, not just a debugging aid:

1. The **error-state Kalman filter** fuses IMU, GPS, barometer, magnetometer and visual odometry, and reports a covariance that is checked for honesty (NEES consistency) across Monte Carlo runs.
2. The **behavior tree** reads that covariance. It returns home when horizontal uncertainty grows past a limit, and its geofence check uses the estimated position plus 3-sigma plus braking distance.
3. The **simulator** keeps truth and estimate separate. The autonomy only ever sees the estimate, so navigation error turns into real path error, just as it would on a vehicle.
4. The **Python harness** turns "it seemed to work" into pass/fail checks over 20+ seeds per scenario, and every scenario file states its own expectations.

## What the project implements

| Capability | Implementation |
| --- | --- |
| State estimation | 18-state error-state Kalman filter (position, velocity, attitude, accel bias, gyro bias, VO bias), Joseph-form update, Eigen. |
| GPS-denied navigation | Visual-odometry velocity aiding with a Gauss-Markov bias the filter estimates, plus barometer and magnetometer. |
| Outlier rejection | 99.9 % chi-square innovation gate on every measurement. An 80 m GPS jump is rejected without a special case. |
| Mission autonomy | Behavior-tree engine (sequence with memory, reactive fallback, conditions, actions) running a lawnmower survey. |
| Contingency logic | Return home on lost link, low battery (distance-aware), geofence risk or navigation degradation; land in place on critical battery. |
| Guidance and control | Cascaded position-to-velocity-to-acceleration controller with speed, climb and acceleration limits. |
| Closed-loop simulation | Multirotor truth model at 200 Hz, IMU/GPS/baro/mag/VO error models, scheduled outages and glitches. |
| Reproducibility | Portable seeded RNG: the same scenario and seed replay bit for bit, and a unit test checks it. |
| Monte Carlo testing | Python runs every scenario × seed in parallel and checks each run against the `expect_*` lines in its scenario file. |
| Filter consistency | Ensemble-averaged NEES compared with chi-square bounds (Bar-Shalom's test), per scenario. |
| Results dashboard | Dependency-free HTML/SVG dashboard built from the runs and deployed to GitHub Pages by CI. |

## Architecture

```mermaid
flowchart LR
    Scenario["Scenario file<br/>outages · link loss · battery · fence"]
    subgraph World["Simulated world (truth)"]
        Vehicle["Vehicle dynamics<br/>multirotor, 200 Hz"]
        Sensors["Sensor models<br/>IMU · GPS · baro · mag · VO"]
    end
    subgraph Autonomy["Autonomy (sees estimates only)"]
        ESKF["Error-state Kalman filter<br/>18 states, chi-square gating"]
        BT["Behavior tree<br/>10 Hz"]
        Ctrl["Position and velocity controller<br/>50 Hz"]
    end
    Vehicle --> Sensors --> ESKF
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
| Sensor models | Noisy, biased IMU; GPS (σ 1.5 m horizontal); baro (σ 0.4 m); magnetometer yaw (σ 0.03 rad); VO body velocity (σ 0.1 m/s + Gauss-Markov bias). | 200 / 5 / 25 / 10 / 20 Hz |
| `Eskf` | Strapdown propagation, gated updates, covariance. | 200 Hz predict |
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

| Measurement | Model | Notes |
| --- | --- | --- |
| GPS position | `p` | Gated at χ²(3) 99.9 %; rejection streaks are logged as events |
| Barometer | `−p_z` | Altitude |
| Magnetometer | yaw of `R` | Wrapped residual; Jacobian by central differences |
| Visual odometry | `Rᵀv + b_vo` | Analytic Jacobian, checked against finite differences in a unit test |

The VO bias is in the body frame, so it is observable from GPS, and partly from turns once GPS is gone. Each lawnmower turn flips the vehicle's heading, and the IMU measures the velocity change through the turn precisely. Through the four-minute outage in `gps_denied_survey`, the bias estimate stays within about 0.06 m/s RMS of the truth, roughly half the size of the bias itself. That is why drift stays in single-digit metres.

**Consistency.** In a single run, NEES samples are correlated over time, so a single run says little about whether the covariance is honest. Kestrel averages NEES across all seeds at each timestep and checks it against the two-sided 95 % chi-square bounds for 3N degrees of freedom. Across 140 runs the average NEES is **3.02** (3.00 is ideal).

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
| Geofence | Return home when `estimated distance + 3σ + braking distance + 5 m ≥ fence radius`, so the turn happens before the true position could cross. |
| Navigation degraded | Return home when horizontal 1-sigma exceeds `nav_sigma_max` (25 m by default). |
| Lost link | Return home when no C2 heartbeat has arrived for `link_timeout` (3 s). |
| Low battery | Return home when battery is below `reserve + cost of getting home from here`, so the threshold moves with distance. |
| Critical battery | Land where the vehicle is, preempting everything else. |
| Latching | The first return-home reason is latched and logged. Later conditions don't change the decision. |

## Scenarios and results

Each scenario is a plain-text file in [`scenarios/`](scenarios). The numbers below are the worst case over 20 seeds per scenario, 140 closed-loop runs in all (572 simulated minutes, a few seconds of wall time). CI rebuilds them on every push.

| Scenario | What happens | Outcome (20/20) | Worst case over 20 seeds |
| --- | --- | --- | --- |
| `nominal` | Full survey, all sensors healthy | `completed` | 0.45 m horizontal RMSE with GPS (GPS σ is 1.5 m); lands within 1.25 m of home |
| `gps_denied_survey` | GPS jammed for 240 s mid-survey | `completed` | **7.2 m** worst drift over about 2.2 km flown without GPS (0.33 %) |
| `gps_vo_loss` | GPS jammed, then visual odometry lost | `rth:nav_degraded` | Turns home about 60 s after losing VO; lands up to 139 m off, always inside the filter's 3σ |
| `gps_glitch` | GPS jumps 80 m for 30 s | `completed` | Gate rejects the glitch; worst error 2.1 m |
| `link_loss` | C2 link drops and stays down | `rth:link_lost` | Decision 3.0 s after loss (timeout 3 s, 10 Hz loop) |
| `low_battery` | Starts at 40 % charge | `rth:battery_low` | Turns back early, lands with at least 16.1 % (reserve 12 %) |
| `geofence` | Survey plan crosses a 330 m fence | `rth:geofence` | Furthest true point 324.5 m from home: 5.5 m inside the fence |

`gps_vo_loss` is the interesting failure case. With only the IMU, barometer and magnetometer, the filter's uncertainty grows quickly. The vehicle notices, turns home, and lands where it *believes* home is. That point can be 100+ m away, but it is always inside the uncertainty the filter reported. That is the right behavior for a navigation system that can't see the ground.

## Dashboard

The dashboard is a static page built from the Monte Carlo runs: no server and no external scripts. It works from `file://` and is deployed to **[darthh.github.io/kestrel-autonomy](https://darthh.github.io/kestrel-autonomy/)** by CI.

<p align="center">
  <img src="docs/assets/dashboard-overview.png" alt="Dashboard overview: 140 of 140 runs passing, average NEES 3.02, worst drift without GPS 7.2 m, lost-link decision 3.0 s, geofence margin 5.5 m, and a table of seven scenarios all passing" width="900">
</p>

<p align="center">
  <img src="docs/assets/dashboard-explorer.png" alt="Run explorer for the GPS-and-VO-loss scenario: top-down flight path with truth and estimate diverging after the return-home decision, position error growing inside the 3-sigma bound, and a behavior-tree timeline aligned with GPS and VO outages" width="900">
</p>

| View | What it shows |
| --- | --- |
| Summary tiles | Runs passing, average NEES, worst GPS-denied drift, lost-link decision time, geofence margin. |
| Scenario table | Pass counts, ensemble NEES, worst landing error. Select a row to explore that scenario. |
| Flight path | Top-down truth, estimate and planned route, with the return-home decision point. Hover for error at any point. |
| Error and 3-sigma | Horizontal error against the filter's own bound, with outage windows shaded. |
| Behavior timeline | Active tree branch over time, aligned with GPS, VO and link availability. |
| Error across seeds | Every seed as a faint line, plus the median error and median 3-sigma. |
| Ensemble NEES | Average NEES against its 95 % chi-square band. |
| VO bias | Estimated vs true visual-odometry bias. |
| Expectations and events | Every check's worst value and limit, and the run's full decision log. |

Light and dark themes follow the system setting, with a toggle. The three series colors pass colorblind-safety checks in both themes. Every chart has a legend and hover readouts, the time charts and timeline also work from the keyboard, and the tables carry the same information without relying on color.

## Testing

| Layer | What it checks | Where |
| --- | --- | --- |
| C++ unit tests (GoogleTest, 18) | Behavior-tree semantics and preemption; Kalman gain against a hand computation; outlier gating; VO Jacobian against finite differences; covariance symmetric and positive definite after 4,000 mixed steps; config and scenario validation; closed-loop nominal, lost-link and critical-battery runs; bit-for-bit replay. | [`tests/`](tests) |
| Scenario regression (pytest) | Every scenario × seed meets its `expect_*` lines; every scenario's ensemble NEES stays in bounds; the simulator rejects unknown scenario keys. | [`tools/tests/test_scenarios.py`](tools/tests/test_scenarios.py) |
| Metric logic (pytest) | NEES with cross-covariance, glitch-window metrics, window parsing, rule pass/fail and unknown-rule errors on synthetic data. | [`tools/tests/test_metrics.py`](tools/tests/test_metrics.py) |
| CI | Build with warnings on, run both suites, run 140 Monte Carlo flights, deploy the dashboard. | [`.github/workflows/ci.yml`](.github/workflows/ci.yml) |

The scenario suite uses 5 seeds by default to keep CI quick. Set `KESTREL_SEEDS=30` for a heavier run. All 224 tests at 30 seeds pass at the time of writing.

## Technology and repository map

| Layer | Stack |
| --- | --- |
| Core | C++17, Eigen 3.4 (header-only), CMake 3.20+ |
| Tests | GoogleTest 1.17, pytest |
| Harness | Python 3.10+, NumPy |
| Dashboard | Vanilla JavaScript, inline SVG, no build step |
| CI/CD | GitHub Actions, GitHub Pages |

```text
.
├── apps/kestrel_sim.cpp        # CLI: run one scenario, write telemetry/events/summary
├── include/kestrel/
│   ├── bt.hpp                  # Behavior-tree engine
│   ├── config.hpp              # key = value scenario parser
│   ├── eskf.hpp                # Error-state Kalman filter
│   ├── mission.hpp             # Mission tree, contingency rules, controller
│   ├── scenario.hpp            # Typed, validated scenario
│   ├── simulation.hpp          # Closed loop: truth -> sensors -> filter -> autonomy
│   └── vehicle.hpp             # Truth dynamics and sensor error models
├── src/                        # Implementations of the above
├── tests/                      # GoogleTest unit and closed-loop tests
├── scenarios/*.cfg             # Seven scenarios, each with its own expectations
├── tools/kestrel_tools/
│   ├── runner.py               # Run the simulator, load its output, run in parallel
│   ├── metrics.py              # Error, NEES, ensemble NEES, mission metrics
│   ├── rules.py                # expect_* lines -> pass/fail checks
│   └── dashboard.py            # Monte Carlo suite -> site/
├── tools/tests/                # pytest suites
├── dashboard/                  # index.html, app.js, style.css (copied into site/)
├── docs/DESIGN.md              # Filter equations, Jacobians, design decisions
└── .github/workflows/ci.yml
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

Expectations (`expect_*`) are read only by the Python harness: `outcome`, `landing_error_max`, `rmse_max`, `denied_error_max`, `glitch_error_max`, `rth_after_link_loss_max`, `rth_after_vo_loss_max`, `min_battery`, `fence_respected`, `landing_within_3sigma`, and the ensemble check `anees_in_bounds_min`. An unknown `expect_` key fails the test rather than being skipped.

## Limitations and next steps

- **Simplified vehicle.** The truth model is a point mass with first-order acceleration response and kinematic attitude. It has no rotor dynamics, wind, drag or actuator saturation. The controller isn't tuned for real hardware.
- **Matched noise models.** The filter is tuned with the same noise parameters the simulator uses. On a real vehicle those have to be identified, and mismatch is the usual cause of an overconfident filter.
- **Inertial-only overconfidence.** With GPS and VO both gone, ensemble NEES is outside its 95 % band about 12 % of the time, almost always above it (88 % inside over 20 seeds), compared with 92–99 % for the aided scenarios. The likely cause is linearization error as errors grow; it is measured and reported, not hidden.
- **Spoofing.** The innovation gate catches sudden GPS jumps. A slow, consistent spoof inside the gate would be accepted; that needs cross-checks against VO or a dedicated integrity monitor.
- **VO is a velocity model, not a pipeline.** There is no camera or feature tracking. VO is simulated as body-frame velocity with white noise plus a slowly varying bias.
- **Next steps:** ROS 2 nodes around the core library; software-in-the-loop with PX4 and Gazebo; a VO scale-factor state; multi-vehicle search with shared maps.

## License

Code is distributed under the [MIT License](LICENSE). The filter follows the published error-state formulation by Joan Solà; any mistakes in the implementation are mine.
