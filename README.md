<h1 align="center">Kestrel Autonomy</h1>

<p align="center"><strong>Open-source GPS-denied UAV navigation and mission autonomy simulator.</strong></p>

<p align="center">
  Test autonomous drone navigation when GNSS degrades or drops out.<br>
  Evaluate localization, sensor fusion and navigation integrity in repeatable simulations.
</p>

<p align="center">
  <a href="https://kestrel-autonomy.com/live/"><strong>Launch the simulator in your browser</strong></a> ·
  <a href="https://github.com/Darthh/kestrel-autonomy/releases/download/app/Kestrel-Setup.exe">Download for Windows</a> ·
  <a href="#getting-started">Run locally</a>
</p>

**When should the drone turn back?** The autopilot navigates using its own position estimate. Select **Play** in either replay to compare that estimate with the actual flight path.

- [Four minutes without GPS](https://kestrel-autonomy.com/live/#monte-carlo/gps_denied_survey/1) · Visual odometry keeps drift low enough for the drone to finish the survey.
- [GPS fails, then visual odometry](https://kestrel-autonomy.com/live/#monte-carlo/gps_vo_loss/1) · The drone heads home when its position uncertainty exceeds the mission limit.

<p align="center">
  <a href="https://kestrel-autonomy.com/live/">
    <img src="docs/assets/kestrel-banner.jpg" width="100%" alt="Kestrel Autonomy logo above three V-BATs surveying Mission Bay, California, in the 2D ground station">
  </a>
</p>

<p align="center">
  <a href="https://github.com/Darthh/kestrel-autonomy/actions/workflows/ci.yml"><img src="https://github.com/Darthh/kestrel-autonomy/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
  <a href="https://github.com/Darthh/kestrel-autonomy/actions/workflows/quality.yml"><img src="https://github.com/Darthh/kestrel-autonomy/actions/workflows/quality.yml/badge.svg" alt="Quality status"></a>
  <a href="https://github.com/Darthh/kestrel-autonomy/actions/workflows/ros2.yml"><img src="https://github.com/Darthh/kestrel-autonomy/actions/workflows/ros2.yml/badge.svg" alt="ROS 2 status"></a>
  <a href="https://github.com/Darthh/kestrel-autonomy/actions/workflows/px4.yml"><img src="https://github.com/Darthh/kestrel-autonomy/actions/workflows/px4.yml/badge.svg" alt="PX4 SITL status"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-e76624" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/C%2B%2B-17-333333" alt="C++17">
  <img src="https://img.shields.io/badge/WebAssembly-browser-333333" alt="Runs in the browser through WebAssembly">
</p>

<p align="center">
  <a href="https://kestrel-autonomy.com/open-source-gps-denied-simulators">Compare 10 open-source simulators</a> ·
  <a href="https://kestrel-autonomy.com/benchmarks">Flight benchmarks and data</a> ·
  <a href="https://kestrel-autonomy.com/guide#research">Tutorials</a><br>
  <a href="https://kestrel-autonomy.com/live/#monte-carlo">Monte Carlo results</a> ·
  <a href="https://kestrel-autonomy.com/live/validation">Real-world validation</a> ·
  <a href="docs/REFERENCE.md">Technical reference</a><br>
  <a href="https://kestrel-autonomy.com/live/#ukraine-sim">Ukraine Sim</a> ·
  <a href="https://kestrel-autonomy.com/live/#v-bat-sim">V-BAT Sim</a> ·
  <a href="https://kestrel-autonomy.com/live/#florida-sim">Florida Sim</a> ·
  <a href="https://kestrel-autonomy.com/live/#hormuz-sim">Hormuz Sim</a> ·
  <a href="https://kestrel-autonomy.com/live/#kestrelbeam">KestrelBeam</a> ·
  <a href="https://kestrel-autonomy.com/live/#kestrelnav">KestrelNav</a>
</p>

Use **Kestrel Command**, the browser ground station, to plan a survey, simulate GPS jamming or sensor failures, and replay the flight. The same C++17 core powers the browser through WebAssembly, runs natively or in Python through pybind11, and connects to PX4 over ROS 2 and MAVLink.

## Contents

- [How Kestrel Autonomy makes mission decisions](#how-kestrel-autonomy-makes-mission-decisions)
- [What the project implements](#what-the-project-implements)
- [Mission Bay survey](#mission-bay-survey)
- [Architecture](#architecture)
- [How a flight happens](#how-a-flight-happens)
- [Headline results](#headline-results)
- [Technology and repository map](#technology-and-repository-map)
- [Getting started](#getting-started)
- [Testing](#testing)
- [Documentation](#documentation)
- [Limitations](#limitations)
- [License](#license)

<a name="why-kestrel-exists"></a>

## How Kestrel Autonomy makes mission decisions

After GPS loss, a drone may still track its position well enough to survey open ground. Near a geofence, the same uncertainty could put it across the boundary before it can stop. Kestrel Autonomy uses the navigation filter's covariance to decide whether to continue the survey or return home.

1. The **navigation filter** fuses IMU, GPS, barometer, magnetometer, delayed visual odometry and rotor drag, and its covariance is checked for honesty (NEES) across Monte Carlo runs.
2. **Integrity monitoring** decides which sensors to believe: innovation gates, isolation and re-admission, detectors for a stuck or noisy IMU, a camera and an IMU held against each other, and a spoofing test against a GPS-free twin that can tell a spoofer from a broken camera.
3. The **behavior tree** reads that covariance. It returns home when uncertainty grows past a limit, and its geofence check uses the estimate plus 3σ plus braking distance.
4. The **simulator** keeps truth and estimate apart. The autonomy only sees the estimate, so navigation error becomes real path error.
5. The **Python harness** turns "it seemed to work" into pass/fail checks over many seeds, and every scenario file states its own expectations.

## What the project implements

| Capability | Implementation |
| --- | --- |
| State estimation | 21-state error-state Kalman filter in Eigen, with iterated ESKF, error-state UKF and right-invariant EKF variants behind one interface. |
| GPS-denied navigation | Optional [rendered stereo and IMU odometry](docs/FLIGHT_LAB.md#path-traced-stereo), visual odometry with estimated bias and scale, rotor-drag aiding, terrain matching with a laser or a [radar altimeter that sees through false echoes](docs/REFERENCE.md#radar-altimeter-and-false-echoes), on [elevation maps as wrong as real ones](docs/REFERENCE.md#terrain-maps-that-are-wrong), optical flow, a [Doppler radar that works in the dark](docs/REFERENCE.md#radar-velocity-in-the-dark), [lidar odometry](docs/REFERENCE.md#lidar-odometry), camera-to-orthophoto map matching, [real ground anywhere on Earth](docs/REFERENCE.md#anywhere-on-earth) to try them on, and whole flights on [camera frames made from real aerial photos](docs/SLAM.md#flying-on-camera-frames). |
| Integrity monitoring | Chi-square gates, sensor isolation and re-admission, stuck-IMU detection, up to three redundant sensor-and-filter channels that take over when an IMU freezes, drifts or turns noisy, motor-failure isolation from IMU residuals, a camera and an IMU that are held against each other and settled by GPS, slow-spoof CUSUM that tells a spoofer from a bad camera or compass, and pseudorange GNSS with RAIM, loosely or tightly coupled (clock states in the filter, three satellites enough). |
| Mission autonomy | Behavior tree running a lawnmower survey, with return-home on lost link, low battery, geofence risk or navigation loss, and land-in-place on critical faults. |
| Precision landing | Opt-in IR-LOCK beacon or AprilTag on the landing spot, a downward camera with noise, dropouts and latency, and a relative target filter in the style of PX4's `landing_target_estimator`. Average touchdown error on a pitching deck drops from 0.27 m to 0.007 m; with GPS jammed it drops from 4.3 m to 0.013 m on a pad. Sightings go out as MAVLink `LANDING_TARGET`. |
| Planning and assurance | A* around no-fly zones and buildings with a 3σ margin, re-planning mid-flight, an onboard lidar map of obstacles the survey lacks, and a simplex safety monitor that brakes or loiters before a fence, zone or terrain. |
| Airframes | Multirotors with 6-DOF rotors and [per-rotor aerodynamics](docs/REFERENCE.md#rotor-aerodynamics) by default: thrust that changes with airspeed, drag taken from recorded flights, ground effect, wakes and battery sag. [Fitted to two real Crazyflies and scored on flights the fit never saw](docs/FLIGHT_LAB.md#how-well-it-predicts-real-flights), beside published models. Quad-plane and tail-sitter (V-BAT style) models; opt-in motor failures, cable-slung payload delivery, Dryden turbulence, wing aerodynamics and a battery thermal model. |
| Multi-drone missions | CBBA auctions over a lossy radio that hills can block, re-auction on failure, [battery swaps](docs/REFERENCE.md#fresh-packs) that let a team cover more than its packs allow, [leaderless formation flight](docs/REFERENCE.md#formation-flight) that closes up when a drone is lost, radio relays, cooperative localization, 3-D collision avoidance, radar detect-and-avoid keeping an ASTM F3442 well clear from non-cooperative aircraft with DO-365-style graded alerts and guidance bands, and moving-vehicle tracking with GNN or JPDA association on an optional road grid. |
| Air traffic and UTM | Strategic 4-D deconfliction of several operators' flights before take-off (delay or re-altitude), replayed ADS-B traffic heard through ADS-B In, and ASTM F3411 Remote ID from every drone. |
| Electronic warfare | GPS jammers, spoofers, radio jammers and air defenses on the map, switched in time; transit legs route around known jammers. Opt-in [jamming by signal strength](docs/REFERENCE.md#gps-jamming-by-signal-strength) fades GPS with distance and behind hills, and [drones find a hidden jammer](docs/REFERENCE.md#finding-the-jammer) by how loud each of them hears it: three of them in 86 s, 10 m off. An opt-in radio link budget (path loss, diffraction over hills, fading, jammer burn-through, video downlink) replaces the fixed radio range. On the MAVLink command link, scripted command injection, replay and ground-station hijack attacks, each obeyed without signing and refused with MAVLink 2 signing. |
| Live ground station | The core in WebAssembly: operator actions recorded as scenario items, sessions exported and replayed bit for bit, rewind and branch from checkpoints. |
| Monte Carlo testing | Seeded, bit-for-bit runs on a thread pool, checked against each scenario's `expect_*` lines, with a failure search that writes reproducing scenarios, [every sensor broken in every way](docs/REFERENCE.md#every-sensor-every-way) (94 faults: 99 % of flights survive on one IMU, all 940 on three), an investigator that finds which condition caused a failure, Sobol sensitivity indices and importance-sampled failure probabilities. |
| Recorded data | [Five-second IMU drift](docs/RECORDINGS.md) on NTNU and ETH flights, a CTU recording with incompatible timestamps, and separate PX4 ULog / ArduPilot DataFlash comparisons against each autopilot's EKF. |
| Integration | Raw IMU, camera pictures and lidar turns [for your own navigation program](docs/REFERENCE.md#your-own-navigation-program), as EuRoC-style files or ROS 2 topics; ROS 2 Jazzy nodes, a PX4 EKF2 bridge on which PX4 flies a GPS-denied survey in SITL, a MAVLink HIL endpoint for PX4 SITL, a MAVLink ground-station endpoint where QGroundControl uploads missions and commands the Kestrel Autonomy autopilot (optionally over a MAVLink 2 signed link, checked against pymavlink's signing), MCAP export for Foxglove, and a Cortex-M7 build with a HIL test. |
| Battlefield platforms | Tanks, APCs, SAMs, jets and helicopters on blue, red and neutral sides, on routes over the terrain: drones track a red armoured column while its SAM escort fires on them with a kill probability, masked by hills. Told where the SAM is, they keep out of its reach as a moving no-fly zone and watch the column through gimballed cameras from outside it: no drone lost, against 1.2 of 3 knowing nothing. Told nothing, they can also hear the SAM's radar, work out from bearings and signal strength where it is, and lose none either. Performance figures are notional. See the [military simulation roadmap](docs/MILITARY_ROADMAP.md). |
| Military simulation (DIS) | `kestrel_dis` puts a swarm and its platforms on a DIS network (IEEE 1278.1, version 7) so VBS4, VR-Forces or AFSIM see them as Entity State PDUs with their own types and sides in WGS-84 geocentric coordinates, and their aircraft and hostile ground vehicles come back in as the swarm's intruder and tracked vehicles, dead-reckoned between PDUs. |
| Learning | Billions of rotor-physics steps a second on a graphics card, a Gymnasium environment and batched `VectorEnv`, and a learned contingency pilot flown inside a battery safety floor. |

The [technical reference](docs/REFERENCE.md#what-the-project-implements) has the full table, with the models, rates and numbers behind each row.

## Mission Bay survey

**Operate in 2D** &nbsp; Two minutes into the survey, three drones have covered 62% of the area.

![Kestrel Command's 2D map showing three drones, seven survey lanes and camera coverage in green](docs/assets/live-ground-station.png)

**Operate in 3D** &nbsp; At the same moment, colored trails trace each drone's turn between lanes.

![The same flight in 3D with orange, blue and purple tracks over the Mission Bay shoreline](docs/assets/live-ground-station-3d.png)

**[Aircraft hangar](https://kestrel-autonomy.com/live/?hangar=vbat)** &nbsp; Rotate the V-BAT from the survey or choose another aircraft to fly.

![The Hangar showing a 3D view of the V-BAT beside the aircraft gallery](docs/assets/hangar-vbat.png)

The [station guide](docs/COMMAND.md) walks through the display, the aircraft and reviewing a recording.

## Architecture

```mermaid
flowchart LR
    Scenario["Scenario file<br/>outages · link loss · battery · fence"]
    subgraph World["Simulated world (truth)"]
        Vehicle["Vehicle dynamics<br/>200 Hz"]
        Sensors["Sensor models<br/>IMU · GPS · baro · mag · VO"]
    end
    subgraph Autonomy["Autonomy (sees estimates only)"]
        FDIR["Integrity monitors<br/>gates · isolation · spoof CUSUM"]
        Filter["Navigation filter<br/>ESKF · IESKF · UKF · IEKF"]
        BT["Behavior tree<br/>10 Hz"]
        Ctrl["Controller<br/>50 Hz"]
    end
    Vehicle --> Sensors --> FDIR --> Filter
    Filter -- "estimate + covariance" --> BT
    BT -- "guidance mode + target" --> Ctrl
    Filter -- "estimate" --> Ctrl
    Ctrl -- "acceleration command" --> Vehicle
    Scenario --> Sensors
    Scenario --> BT
    Filter --> Logs["telemetry · events · summary"]
    Logs --> Harness["Python harness<br/>metrics · rules · pytest"]
    Harness --> Dashboard["Dashboard and ground station<br/>Cloudflare Workers"]
```

| Component | Responsibility | Rate |
| --- | --- | --- |
| Vehicle | Truth state; acceleration follows the command through motor and attitude lags. | 200 Hz |
| Sensor models | Noisy, biased IMU, GPS, barometer, magnetometer, delayed VO and laser altimeter. | 5–200 Hz |
| Navigation filter | Strapdown propagation, gated and delayed updates, covariance; a GPS-free twin runs alongside as the spoofing reference. | 200 Hz predict |
| Integrity | Sensor health, stuck detector, spoof monitor, terrain particle filter. | per sensor |
| Mission | Behavior tree, contingency checks, survey waypoints, landing detection. | 10 Hz |
| Controller | Position error to velocity setpoint to acceleration command, with limits. | 50 Hz |

## How a flight happens

1. **Load a scenario.** A plain-text file in [`scenarios/`](scenarios) sets the vehicle, sensors, outages, faults, wind and its own `expect_*` pass criteria.
2. **Fly the truth.** The simulator moves the vehicle and draws every sensor from its own seeded random stream, so a scenario and seed replay bit for bit.
3. **Estimate.** Integrity monitors gate each measurement before the filter fuses it; delayed measurements rewind the filter to their capture time and replay forward.
4. **Decide.** The behavior tree reads the estimate and its covariance every tick and latches the first reason to go home or land.
5. **Guard.** The safety monitor checks each command against the fence, no-fly zones and terrain, and brakes or loiters when following it would cross one.
6. **Score.** The harness computes error, NEES and mission metrics, checks the scenario's expectations, and the dashboard shows each run for replay.

## Headline results

Unless stated otherwise, the table shows the worst case across 20 seeds per scenario in gusty 4 m/s wind. The [published Monte Carlo results](https://kestrel-autonomy.com/live/#monte-carlo) come from the Ubuntu CI build. For [bit-for-bit replay](docs/DESIGN.md#determinism), use the same scenario, seed and build.

| Scenario | What happens | Result |
| --- | --- | --- |
| `nominal` | Full survey, all sensors healthy | 0.45 m horizontal RMSE with GPS; lands within 0.83 m of home |
| `gps_denied_survey` | GPS jammed for 240 s mid-survey | **6.2 m** worst drift over about 2.2 km without GPS |
| `imu_realistic` | The same outage on an IMU with scale, alignment, temperature and vibration errors | 11.7 m worst drift; the filter stays honest (median NEES 2.7) once its noise is inflated |
| `gps_vo_loss` | GPS jammed, then visual odometry lost | Turns home 60 to 65 s after losing VO; lands inside the filter's 3σ |
| `imu_fault_redundant` | Yaw gyro freezes mid-survey, three navigation channels | Changes to a spare in 0.5 s and **finishes the survey** |
| `no_compass` | No compass from take-off | Finds its heading from GPS velocity within 15 s and finishes; worst error 2.7 m |
| `terrain_nav` | Same losses, over hills with a laser altimeter and an exact map | Terrain matching lets it **finish the survey** |
| `terrain_nav_rough_map` | The same with a lidar, on a map as rough as the free global ones | Learns what the map has wrong, finishes and lands 32 m off on average. Trusting the map it lands 900 m off in the median flight |
| `gps_spoof` | GPS walked away at 0.5 m/s, inside every gate | Spoof detected within 36 s |
| `unmapped_buildings` | Three buildings the map lacks stand in the survey area | Mapped by lidar in flight and flown round, never closer than 6.5 m; without the map every flight crashes |
| `ew_transit` | Known GPS jammer between home and the survey | Transit routes around it: **0 s** without GPS |
| `map_nav_mission_bay` | VTOL over Mission Bay without GPS or VO | Camera matched to the real aerial photo; lands within 10.5 m |
| `camera_fault` | Camera velocity reads 50 % too fast, GPS working | GPS and the IMU outvote the camera; worst error 4.2 m |
| `swarm_relief` | Three drones, an area five times what one pack covers | Every lane flown once, with battery swaps on the pad |
| `swarm_formation` | Five drones in a wedge; one drops out | The rest close up and stay 1.2 m RMS from their places |
| `camera_flight` | No GPS from take-off to landing, on frames made from a real aerial photo and matched with a map of another capture | Finishes, never more than 16 m off; lands within 6.5 m. Over 24 longer flights in different wind and light the error is **2.0 m** RMS |

Across the scenarios where the filter is told the truth, ensemble NEES averages about **3.0** against an ideal of 3.00. The full tables are in [Scenarios and results](docs/REFERENCE.md#scenarios-and-results).

![What the camera of a flight without GPS saw, with the corners it tracked, over the same ground on the drone's older map](docs/assets/camera-flight.jpg)

*Four moments of `camera_flight`: what the camera saw and tracked, and below it the drone's map, a coarser photo of another capture. The same tracking code measures a real drone's velocity to [0.05 m/s from its own frames](docs/SLAM.md#on-a-real-drones-frames).*

### Against real aircraft

Kestrel Autonomy has been tested against real flight recordings, photos and aircraft data sheets. It has yet to fly a real drone.

| Checked against | Result |
| --- | --- |
| [Flights of a real 45 g drone](docs/FLIGHT_LAB.md#how-well-it-predicts-real-flights) that the model was not fitted to | Half a second ahead it is 0.11 m off, as is the best published model, and its error over that half second is the lowest of five. Without the corrections that belong to reading a recording, as the simulator flies: 0.26 m |
| A second small drone, from motor commands and battery voltage | 0.08 m off, where assuming that nothing changes gives 0.31 m; but tilt and turning are predicted worse than that |
| [Data sheets of three DJI drones](docs/FLIGHT_LAB.md#aircraft-from-a-data-sheet) | Ten figures that set nothing: 11 % off on average, 22 % at worst |
| [Photos from a light aircraft](docs/SLAM.md#on-photos-taken-outdoors), matched with an older map | 9 km without GPS, **7.6 m** off (rms), in a replay |
| [A real drone's camera and gyro](docs/SLAM.md#on-a-real-drones-frames) | Velocity to 0.05 m/s |

### Against other simulators

The same program scores each simulator on the same flights. Kestrel Autonomy models how airflow changes rotor thrust. The second row uses RotorPy's rotor equations so you can compare the simulators with the same rotor model. [See the methods, trade-offs and reproduction steps](docs/BENCHMARKS.md).

<!-- benchmark:readme -->
|  | Speed step, off the textbook (m) | Extra rotor speed to climb at 4 m/s (wind tunnel: 11.8 %) | Survey, off the path (m) | GPS lost, off the last corner (m) | Physics, times real time |
| --- | ---: | ---: | ---: | ---: | ---: |
| Kestrel Autonomy | 0.663 | 12.3 % | 0.06 | 2.21 | 804 |
| Kestrel Autonomy with RotorPy rotors | 0.002 | 0.0 % | 0.06 | 1.92 | 1,191 |
| PX4 with Gazebo | 0.004 | 0.0 % | 0.27 | 7.09 | 27.8 |
| RotorPy | 0.000 | 0.0 % | 0.40 | – | 3.7 |
| Project AirSim | 0.388 | 0.2 % | 0.77 | – | 621 |
<!-- /benchmark:readme -->

## Technology and repository map

| Layer | Stack |
| --- | --- |
| Core | C++17, Eigen 3.4, CMake 3.20+ |
| Tests | GoogleTest, pytest |
| Harness | Python 3.10+, NumPy, Gymnasium, pybind11, mcap |
| Browser | Emscripten (WebAssembly), Canvas 2D and WebGL, no framework |
| Robotics | ROS 2 Jazzy, px4_msgs, MAVLink v2, Foxglove (MCAP) |
| Embedded | arm-none-eabi-g++ (Cortex-M7), COBS + CRC-16 framing |
| Quality | AddressSanitizer, UBSan, clang-tidy, gcovr, libFuzzer |
| CI/CD | GitHub Actions, Cloudflare Workers |

```text
.
├── apps/               # CLIs: kestrel_sim, kestrel_swarm, kestrel_study, kestrel_replay, kestrel_mavlink, kestrel_pilot, kestrel_dis, the Windows app, WebAssembly and Python bindings
├── include/kestrel/    # Filter, integrity, mission tree, planner, safety monitor, swarm, perception, live session
├── src/                # Implementations of the above, a folder for each domain
├── tests/              # GoogleTest unit and closed-loop tests
├── scenarios/          # Scenario files, each with its own expectations
├── tools/kestrel_tools/ # Runner, dashboard, fault combinations, investigator, real-data replay, traceability
├── dashboard/live/     # Kestrel Command, the browser ground station
├── worker/             # Accounts of the live site (docs/ACCOUNTS.md), the servers people share in KestrelBeam, and Kestrel, the assistant (docs/ASSISTANT.md)
├── ros2/kestrel_ros/   # ROS 2 nodes, PX4 bridge, launch test
├── firmware/           # Embedded serial protocol and device loop
├── fuzz/               # libFuzzer targets
├── design/             # Blender models for the aircraft gallery
└── docs/               # Reference, design notes, requirements, station guide, results
```

## Getting started

### Install

Nothing to install for the [ground station](https://kestrel-autonomy.com/live/): it runs in the browser. On Windows the [app](docs/APP.md) opens the same pages two to four times faster and without a connection: [Kestrel-Setup.exe](https://github.com/Darthh/kestrel-autonomy/releases/download/app/Kestrel-Setup.exe). For the simulator and the Python tools, use Python 3.10 or later. Take the wheel for your system from the [latest release](https://github.com/Darthh/kestrel-autonomy/releases/latest) and run `pip install` on it, or build from source, which needs a C++17 compiler:

```sh
pip install "kestrel-autonomy @ git+https://github.com/Darthh/kestrel-autonomy"
```

```sh
kestrel list                                         # the scenarios it comes with
kestrel sim gps_denied_survey --seed 1 --out demo    # GPS drops out for four minutes
kestrel mavlink --autopilot                          # a simulated drone for QGroundControl or MAVSDK
kestrel city san-diego --count 20 --out pictures     # labeled pictures of the real city
```

Add `[train]` for Gymnasium environments, `[gpu]` for learning on a graphics card and `[vision]` for camera navigation, as in `kestrel-autonomy[train]`. The city's photos and maps are fetched from this repository when first used, checked, and kept in `~/.cache/kestrel`. Camera-to-map scenarios need the source checkout below.

### Requirements for working on the code

- A C++17 compiler: GCC 9+, Clang 10+ or Visual Studio 2019+
- CMake 3.20+
- Python 3.10+ with `pip install -r requirements.txt`

CMake downloads GoogleTest, and Eigen if it isn't installed, both pinned by SHA-256.

### Build and test

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release --parallel 4
ctest --test-dir build -C Release --output-on-failure
python -m pytest
```

For the optional C++ and Python experiments, see the [flight lab](docs/FLIGHT_LAB.md). It covers stereo odometry, aircraft profiles, weather, fixed-wing performance and runway tests, Gymnasium training, 3D sensors and side-by-side PX4 and ArduPilot surveys.

### Fly one scenario

```sh
./build/kestrel_sim scenarios/gps_denied_survey.cfg --seed 1 --out runs/demo
```

GPS drops out for four minutes in [this survey](scenarios/gps_denied_survey.cfg). Each run writes `telemetry.csv`, `events.csv` and `summary.json`; check the events or [replay the flight](https://kestrel-autonomy.com/live/#monte-carlo/gps_denied_survey/1).

For a Monte Carlo batch, `--seeds` takes a range and `--threads` the pool size; every seed is bit for bit the same at any thread count:

```sh
./build/kestrel_sim scenarios/gps_denied_survey.cfg --seeds 1-20 --threads 8 --out runs/sweep --check
```

### Run the ground station locally

The station needs [Emscripten](https://emscripten.org) for the WebAssembly build and Node.js 22.18 or later for its TypeScript:

```sh
emcmake cmake -S . -B build-wasm -DKESTREL_BUILD_TESTS=OFF
cmake --build build-wasm --target kestrel_live
npm ci && npm run build     # compiles dashboard/**/*.ts into build-web/
PYTHONPATH=tools python -m kestrel_tools.dashboard --seeds 20
python -m http.server --directory site
```

Then open `http://localhost:8000/live/`; the page loads its `.wasm` with `fetch`, so it must be served, not opened from disk. On Windows PowerShell, set `$env:PYTHONPATH = "tools"` first. More tools, from the PX4 endpoint to the sanitizer build, are under [Getting started](docs/REFERENCE.md#getting-started) in the reference.

## Testing

| Layer | What it checks |
| --- | --- |
| C++ unit tests | Every filter's gating, delayed fusion and covariance; Jacobians against finite differences; behavior-tree preemption; planner, safety monitor, swarm, perception; bit-for-bit replay and rewind. |
| Scenario regression | Every scenario × seed meets its `expect_*` lines and keeps ensemble NEES in bounds, for every filter variant. |
| CI | Builds, both test suites, the allocation gate, the Monte Carlo suite, the WebAssembly smoke test and the dashboard deploy. |
| Quality CI | GCC and Clang; clang-tidy as errors; libFuzzer; Cortex-M7 cross-compile. |
| After-merge CI | MSVC, AppleClang, ASan + UBSan and coverage, on `main` only because they are the slowest. |
| ROS 2 and PX4 CI | Flies the survey over ROS 2 topics and tests PX4 SITL with the Kestrel Autonomy bridge and MAVLink HIL endpoint. |
| Pull requests | Flies every scenario on the base branch and the PR with the same seeds and reports which passing seeds and headline metrics moved. |

[Requirements](docs/REQUIREMENTS.md) are each traced to the tests, scenarios or CI jobs that verify them, and CI fails on a dangling or untraced reference.

## Documentation

| Document | What it covers |
| --- | --- |
| [Windows app](docs/APP.md) | Installing it, how fast it is, how it works and how to build it |
| [Station guide](docs/COMMAND.md) | Using Kestrel Command: the operator display, handoffs, building an exercise, the aircraft, recordings and run comparison. |
| [Against other simulators](docs/BENCHMARKS.md) | The same flights in PX4 with Gazebo, RotorPy and Project AirSim: physics, surveys, losing GPS, speed and installing. |
| [Navigation scoreboard](docs/SCOREBOARD.md) | KISS-ICP, GenZ-ICP, RKO-LIO and OpenVINS finding their way on Kestrel Autonomy's flights, and how to add your own program. |
| [Recorded flight benchmarks](docs/RECORDINGS.md) | Compare real and simulated IMU drift, inspect holdouts and reproduce each score. |
| [Technical reference](docs/REFERENCE.md) | Every capability, scenario table, integration and tool, in depth. |
| [Design notes](docs/DESIGN.md) | Filter equations, Jacobians and design decisions. |
| [Requirements](docs/REQUIREMENTS.md) | Requirements and what verifies each one. |
| [Contributing](CONTRIBUTING.md) | Reporting a problem, changing something, and good places to start. |

## Limitations

- **A generic airframe.** The default multirotor has six degrees of freedom and per-rotor aerodynamics, but its size, propellers and gains are generic; only its drag comes from real flights. Rotor speeds alone predict [how a real small drone turns](docs/FLIGHT_LAB.md#how-well-it-predicts-real-flights) badly. VTOLs hover as a point mass, and the wing and battery models are illustrative.
- **Matched noise.** In simulation the filter knows the simulator's noise models. Real IMU logs need their noise inflated, by a factor chosen per flight.
- **Recorded sensor drift.** The [IMU benchmark](docs/RECORDINGS.md) resets to a known state every five seconds. Autopilot log comparisons use the autopilot's own estimate and include a simulated ArduPilot log.
- **Automated test scope.** CI runs the embedded build on the host. PX4 software-in-the-loop tests cover a two-minute GPS-denied survey using the position estimate from Kestrel Autonomy and a separate takeoff, hover and landing using the MAVLink HIL protocol.
- **Ground-station link tested by script.** The MAVLink mission and command endpoint is flown by a pymavlink ground station in tests; QGroundControl itself has not been connected.
- **DIS is Entity State only.** No Fire, Detonation or other PDUs (the drones are unarmed), no HLA RTI, and only one federate aircraft at a time becomes the swarm's intruder. Checked against its own decoder, an independent Python one and `opendis`, not yet against VBS4 or VR-Forces.
- **Synthetic perception.** Camera detections, misses and false alarms are drawn from the simulation geometry, and by default so are the camera's velocities. [`camera_flight`](docs/SLAM.md#flying-on-camera-frames) navigates on real pixels instead, but its frames are made from an aerial photo. On [real photos from an aircraft](docs/SLAM.md#on-photos-taken-outdoors) the same code found its way along 9 km, 7.6 m off on average, in a replay and not in a flight.

The [full list](docs/REFERENCE.md#limitations-and-next-steps) covers each model's assumptions.

## License

Code is distributed under the [MIT License](LICENSE), with [notices](THIRD_PARTY_NOTICES.md) for what follows other projects' code. The filter follows Joan Solà's published error-state formulation. Aircraft models are unarmed visual approximations; third-party names belong to their owners.
