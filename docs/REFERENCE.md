# Kestrel technical reference

[Project overview](../README.md) · [Build and test](#getting-started) · [Station guide](COMMAND.md) · [Design notes](DESIGN.md) · [Requirements](REQUIREMENTS.md)

Kestrel runs simulated drone surveys in C++17. The browser runs the same core through WebAssembly. The Python test harness repeats each scenario with different random seeds and checks the results against the scenario’s expectations.

The flight results below come from simulation unless a section identifies a [recorded dataset](#real-flight-data). See [limitations](#limitations-and-next-steps) before interpreting the results.

## Contents

- [Why Kestrel exists](#why-kestrel-exists)
- [What the project implements](#what-the-project-implements)
- [Architecture](#architecture)
- [Navigation filter](#navigation-filter)
- [Redundant navigation channels](#redundant-navigation-channels)
- [Heading without a compass](#heading-without-a-compass)
- [Realistic IMU errors](#realistic-imu-errors)
- [Mission behavior tree](#mission-behavior-tree)
- [Scenarios and results](#scenarios-and-results)
- [Live ground station](#live-ground-station)
- [Multi-drone search](#multi-drone-search)
- [Air traffic and UTM](#air-traffic-and-utm)
- [Electronic warfare](#electronic-warfare)
- [Map-matching navigation](#map-matching-navigation)
- [Radar altimeter and false echoes](#radar-altimeter-and-false-echoes)
- [Terrain maps that are wrong](#terrain-maps-that-are-wrong)
- [Radar velocity in the dark](#radar-velocity-in-the-dark)
- [Lidar odometry](#lidar-odometry)
- [Ship launch and recovery](#ship-launch-and-recovery)
- [Plug-in skills](#plug-in-skills)
- [Mapping what the survey lacks](#mapping-what-the-survey-lacks)
- [Following the ground](#following-the-ground)
- [Corners at speed](#corners-at-speed)
- [Patchy radio](#patchy-radio)
- [Finding failures](#finding-failures)
- [Sensitivity and failure probability](#sensitivity-and-failure-probability)
- [Designed experiments](#designed-experiments)
- [Search-and-rescue perception](#search-and-rescue-perception)
- [Tracking moving vehicles](#tracking-moving-vehicles)
- [Tail-sitter VTOL](#tail-sitter-vtol)
- [Learned contingency pilot](#learned-contingency-pilot)
- [Real flight data](#real-flight-data)
- [Your own navigation program](#your-own-navigation-program)
- [ROS 2, PX4 and Foxglove](#ros-2-px4-and-foxglove)
- [Rotor aerodynamics](#rotor-aerodynamics)
- [Battlefield platforms](#battlefield-platforms)
- [Threat-aware drones](#threat-aware-drones)
- [Radars and listening for them](#radars-and-listening-for-them)
- [Military simulations over DIS](#military-simulations-over-dis)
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
| State estimation | 21-state error-state Kalman filter (position, velocity, attitude, IMU biases, VO bias and scale, wind), Eigen. Iterated ESKF, error-state UKF and right-invariant EKF variants behind one interface. |
| GPS-denied navigation | Visual-odometry velocity with estimated bias and scale factor; rotor-drag aiding, which makes air-relative velocity and wind observable from the accelerometer. |
| Sensor latency | VO arrives 80 ms late (250 ms in a stress scenario). The filter rewinds to the capture time and replays subsequent measurements only if it accepts the observation. Corrections share preallocated storage across IMU steps. If storage is full, the filter refuses the update before changing state. |
| Integrity monitoring (FDIR) | Chi-square gates on every update; sensors isolated after repeated failures and re-admitted when healthy; stuck-IMU and stuck-barometer detectors; slow-spoofing CUSUM test against a GPS-free reference filter. Opt-in [redundant channels](#redundant-navigation-channels) (`nav_channels`): up to three sets of IMU, barometer and magnetometer, each with its own filter, and a change to a spare when one fails. Opt-in [backup heading](#heading-without-a-compass) (`backup_yaw`) from GPS velocity when the compass is wrong or missing. |
| GNSS and RAIM | Optional pseudorange-level GNSS (`gnss_pseudorange = 1`): the receiver solves position and clock by least squares from 8 satellites and fuses the fix with its geometry covariance. RAIM tests the residuals (chi-square, 1 false alarm in 10⁵ epochs), excludes a faulty satellite and keeps it out until it agrees with the others for 10 s, and reports a horizontal protection level. Opt-in tightly coupled mode (`gnss_tight = 1`): the filter fuses each pseudorange and pseudorange rate itself, with receiver clock bias and drift states, and RAIM tests the innovations, so three satellites are enough; satellites can move along circular orbits and ranges can carry elevation-dependent, time-correlated multipath. |
| Terrain-aided navigation | When GPS is unavailable, a particle filter matches laser-altimeter terrain heights against a map to find the vehicle; once it has, each laser height is fused straight into the navigation filter against the terrain plane under the estimate (tightly coupled, so no information is counted twice). |
| Optional sensors | Opt-in, each from its own random stream so other runs replay unchanged: a pitot (true airspeed along the nose) fused in wing flight, which makes wind observable where rotor drag is off, with icing caught by the gates and sensor isolation; downward optical flow with its rangefinder (PX4's GPS-denied pair), de-rotated by the gyro and fused as velocity over the ground; a [Doppler radar](#radar-velocity-in-the-dark) that gives the velocity in light or dark; a spinning lidar that finds it by [laying each turn over the last ones](#lidar-odometry); a swept lidar fan raycast against the terrain, whose beams are extra terrain heights for terrain navigation and show the safety monitor rising ground ahead. |
| Map-matching navigation | A nadir camera image correlated against a reference orthophoto (procedural, or a ground-station atlas site's real NAIP aerial photo, with its own registration error) over the filter's 3-sigma area; textureless, weak or ambiguous matches are refused; accepted matches are independent position fixes. |
| Ship operations | Launch from and recovery to a ship's moving, heaving, rolling deck: the ship broadcasts its deck state, an autoregressive model predicts deck motion, the vehicle descends only into a predicted quiet spell and waves off if the deck moves more than predicted, and ship-relative beacons fix its position near the deck without GPS. |
| Precision landing | Opt-in (`landing_target = irlock` or `apriltag`): a downward camera (belly, or a tail-sitter's tail) sees a marker on the pad or deck within its cone and range, with bearing noise, missed frames and latency; a tag also gives its distance. A per-axis constant-velocity Kalman filter tracks the spot relative to the vehicle, like PX4's `landing_target_estimator`, and the hold and descent steer onto it, falling back to the deck broadcast or the estimate when it is lost. Sightings go out as MAVLink `LANDING_TARGET` (#149). |
| Plug-in skills | A versioned interface for outside mission behaviour (sees estimates, may only request motion), with a registry, an orbit, a drifting expanding-square search and a deliberately misbehaving skill that the tree and the safety monitor contain. |
| Mission autonomy | Behavior-tree engine (sequence with memory, reactive fallback, conditions, actions) running a lawnmower survey. |
| Path planning | A* around circular no-fly zones with line-of-sight shortcutting, an uncertainty-aware margin (10 m + 3σ), and re-planning when a zone appears mid-flight. |
| Runtime assurance | A simplex-style safety monitor between controller and vehicle: if following the command for 0.5 s and then braking would cross the fence, a no-fly zone or the terrain floor, it brakes instead. In wing flight, where braking to a hover is impossible, the backup is a bank-limited loiter circle either way, and it takes the turn when neither would fit. |
| VTOL airframes | Quad-plane and tail-sitter (V-BAT style) models: hover take-off and landing, transition to wing flight, bank-limited L1 guidance, back-transition near home. The tail-sitter stands on its tail, pitches over 90° at a limited rate, and keeps its heading with a 3-axis magnetometer. |
| Multi-drone search | Consensus-based bundle algorithm (CBBA) over a lossy, range-limited radio; lanes of a failed drone are re-auctioned. The radio can also be late (with jitter), rate-limited with priorities, and relayed; stale claims are ignored. Mixed fleets bid at each airframe's own speed, and a multirotor can fly out to hold as a radio relay where the planned routes say the radio will split, before it does (or for a drone that has gone silent), announcing it so no second drone goes for the same one. |
| Cooperative localization | A drone without GPS fuses ranges to GPS-aided neighbours, with the neighbour's uncertainty folded into the range noise; GPS-only anchors keep information from looping back. The filter accounts for shared error across repeated ranges to the same anchor. |
| Air traffic and UTM | `kestrel_utm` flies several operators' drones with replayed ADS-B traffic: strategic 4-D deconfliction before take-off (first come, first served, delay or re-altitude, BlueSky-style conflict detection), ADS-B In with noise and dropouts feeding avoidance, and ASTM F3411 Remote ID from every drone. |
| Collision avoidance | Reciprocal velocity obstacles in 3-D on position beacons, with each drone's 3-sigma added to the separation and a pass-on-the-right tie-break; a non-cooperative intruder, seen only through a sensor track, is avoided by turning or climbing. |
| Detect and avoid | Opt-in forward-looking DAA radar (sector, range-dependent error, Swerling 1 detection chance) and a DAIDALUS-style well-clear volume (ASTM F3442 small-UAS values by default) kept by turning or climbing, with time out of well clear scored. Opt-in DO-365-style alert levels (preventive, corrective, warning) and guidance bands for heading, speed and climb, with the warning time before closest approach scored. |
| Electronic warfare | GPS jammers, GPS spoofers and radio jammers as circles on the map, switched on and off in time. Transit legs route around known jammers when the detour is worth it. With `link_budget`, links hold by signal-to-noise ratio: log-distance path loss, knife-edge diffraction over hills, per-packet fading, jammers that raise the noise (so strong links burn through) and a video downlink that drops before command. |
| Air defense | `air_defenses` circles. A drone that flies inside one draws a missile and is shot down 6 s later. In the station, **Instructor - Add to map → Air defense** draws one mid-flight and raises a red **Missile inbound** alert. |
| Moving-vehicle tracking | Drones keep ground vehicles in custody from rough cues: detections carry no identity and are associated by global nearest neighbour or (opt-in) joint probabilistic data association, tolerant of hard turns; an opt-in road grid with road-constrained prediction; a Kalman filter per vehicle, and sensor tasking by expected information gain weighted by the chance of finding the vehicle. |
| Live ground station | The core compiled to WebAssembly and run in the browser; operator actions recorded as scenario items, exported sessions replay bit for bit; rewind restores the nearest sim-state checkpoint (a deep copy of every vehicle, filter, behavior tree and radio, taken every 30 s) and replays only from there, and new actions branch the run. |
| Learned pilot | A linear contingency policy trained with the cross-entropy method on a Gymnasium environment (pybind11), flown inside a battery safety floor and scored against the hand-written rules. |
| Batched learning environment | `ContingencyVectorEnv`, a `gymnasium.vector.VectorEnv`: N flights stepped in one C++ call on the native thread pool with the GIL released, NumPy arrays out, next-step autoreset, and per-episode domain randomization of wind, gusts, IMU/GPS/baro noise, battery temperature, thrust-to-weight and motor lag. Bit for bit the same as `SyncVectorEnv` over single envs, 6.9× faster on 24 cores. |
| Search-and-rescue perception | Nadir camera with misses and false alarms, geolocation through the navigation estimate, and a multi-target tracker (GNN association, M-hit confirmation, track merging). |
| Contingency logic | Return home on lost link, low battery (distance-aware), geofence risk or navigation degradation; land in place on critical battery, IMU failure or a failed rotor, or with `safe_landing` on the best ground the failure leaves time to reach. |
| Rotor limits | Thrust saturates at a thrust-to-weight limit (payload counted), giving up horizontal acceleration before height, and the motors' spin-up lag sits in series with the attitude response; both are scenario keys. |
| Six-degree-of-freedom rotors | What every multirotor flies (`rotor_model = 0` for the simple model): a quad-X or hex-X rigid body with per-rotor thrust behind the motor lag and rotation from the torques (J dω/dt = τ − ω × Jω), flown by the flight controller's inner loops: a geometric attitude loop (tilt by the shortest rotation, heading apart, as PX4 does), a rate loop, and a mixer that keeps thrust, roll and pitch and gives up yaw when the rotors saturate. |
| Rotor aerodynamics | On with the rotors (`rotor_aero`): blade-element momentum theory for each rotor in the air it meets, so climbing costs thrust and flying forward gives some back; rotor and airframe drag, their moments, the rotors' angular momentum, and less thrust as the battery empties. See [Rotor aerodynamics](#rotor-aerodynamics). |
| Motor failures | `motor_failures` takes a rotor's thrust away mid-flight. The controller re-allocates: a hex keeps attitude and heading; a quad gives up its heading and spins at about 12 rad/s on a reduced-attitude loop whose torque leads the spin by one motor lag. The tree lands in place, and a touchdown faster than 3 m/s counts as a crash. Over 10 seeds and each rotor, quads at 2:1 thrust to weight all landed, 31 of 40 at 1.8:1 crashed, and all 40 at 1.6:1. With `motor_fdi` there is no ESC report: the controller flies on as if the rotor were healthy until a residual detector (PX4 and ArduPilot style) isolates it from the IMU alone, comparing the angular acceleration (from the gyro over a 0.05 s window) and body-z specific force with what the commanded thrusts predict through the motor lag, and fitting each single-rotor loss to the residual. It isolated the right rotor 0.09 to 0.11 s after the failure on all 20 seeds of the quad and hex scenarios, with no false alarm over 20 healthy seeds each of a quad and a hex in Dryden turbulence; the isolated rotor is then treated as dead. |
| Slung payload | Opt-in (`slung_mass`, `cable_length`): a point-mass load with quadratic air drag on an inextensible cable from the airframe's centre of mass. The cable goes slack when the ends close (the load starts on the pad and snaps taut on the climb); taut, it takes out the ends' separating speed by an impulse shared in inverse proportion to mass, so the IMU feels the jerk and the swing. A load cell at the hook feeds the tension forward to the thrust, and the controller damps the swing by moving the hook the way the load moves relative to it (`swing_damping`, the damping ratio it adds, from a cable-angle sensor). The `deliver` skill flies to a drop point, comes down to a hover height, holds the load itself over the point (allowing for its steady wind deflection), opens the hook once it hangs still and climbs away. Over 20 seeds the parcel came down 0.4 m (median) and at worst 1.5 m from the point in `delivery`, and 1.4 m and 2.6 m in Dryden turbulence. Damping cut the worst cable angle in flight from 45 to 27 degrees (median, calm) and from 49 to 38 degrees (Dryden); drop accuracy did not change, because the skill waits for the load to settle either way. |
| Wind and turbulence | Opt-in `wind_model = dryden`: a MIL-F-8785C logarithmic wind profile over open ground (1.4× the 6 m wind at 40 m) and Dryden turbulence in all three axes, with height-dependent intensities and scale lengths, advected past the vehicle at its air-relative speed. The filter keeps its Gauss-Markov wind model, tuned to the Dryden intensity: a deliberate mismatch. |
| Ground effect and rotor wakes | On with the rotors: rotor thrust rises near the surface (Cheeseman–Bennett), and in a fleet each rotorcraft's wake (momentum theory, spreading with distance) pushes down on any vehicle below it. |
| Aerodynamic wing flight | Opt-in `wing_aero`: in wing flight lift and drag come from coefficients on the air-relative velocity (CL up to a stall limit, induced drag, a thrust limit); below the lift the wing can make, the rotors hold up the rest at hover power. Guidance flies ground speed, so wind now costs energy: seed 1 of `vtol_aero_wind` lands with 33 % against 46 % in the kinematic model. |
| Minimum-snap trajectories | Opt-in `trajectory = minsnap` for a multirotor survey: one minimum-snap polynomial trajectory (Mellinger and Kumar) through the lanes, a single linear solve, at rest at corners sharper than 45° and continuous through gentler ones, tracked with velocity and acceleration feed-forward. |
| Fly-through legs | A single multirotor on a survey (`trajectory = flythrough`, its default) follows the line of each leg instead of flying at the next waypoint, and passes each corner at the speed it can be turned at, braking in time for the corners after it. See [Corners at speed](#corners-at-speed). |
| Battery and thermal model | Discharge from power draw (hover, rotor-borne cruise, wing), cell voltage that sags under load through a resistance that grows in the cold, and a pack temperature heated by I²R and cooled by the air. Cold or hot cells, and charge below where the hover-load voltage would hit the cut-off, are locked away; the contingencies see only the usable rest. |
| Guidance and control | Cascaded position-to-velocity-to-acceleration controller; landing uses the laser altimeter, so it works over hills. |
| Closed-loop simulation | Multirotor truth model at 200 Hz flying the rotors, aerodynamics and battery above through gusty wind and over terrain, with sensor errors, scheduled outages, glitches, spoofing and sensor faults; optionally with Dryden turbulence. |
| Reproducibility | Portable seeded RNG: the same scenario and seed replay bit for bit, and a unit test checks it. |
| Monte Carlo testing | `kestrel_sim --seeds 1-20 --threads K` runs a scenario's seeds on a native thread pool, each bit for bit identical to its single-seed run (24 seeds of `gps_denied_survey`: 10.3 s on 1 thread, 1.4 s on 24, 7.5×). `--check` scores each run in memory against the `expect_*` lines in its scenario file, prints every check and exits with 3 when one fails; CI runs every scenario that way. `kestrel_study` flies whole studies in one process: a search for failures, which uncertain inputs drive a result (Sobol indices), rare failure probabilities by importance sampling, and full-factorial designs over scenario keys with bootstrap intervals. |
| Failure search | The cross-entropy method steers scenario parameters inside a stated envelope toward the least robust flights (smallest margin on any `expect_*` check) and writes each failure out as a scenario file that reproduces it. |
| Filter consistency | Ensemble-averaged NEES compared with chi-square bounds (Bar-Shalom's test), per scenario. |
| Real-data validation | The filter replays the real ADIS16448 IMU logs of EuRoC `V1_02_medium` and `V1_01_easy` and is scored against motion-capture truth, with velocity aiding either synthesised or measured by a stereo visual-odometry front end on the sequence's own cameras. Streamed from the 6 GB archive with HTTP range requests; never committed. |
| Autopilot log replay | PX4 ULog and ArduPilot DataFlash logs (small readers of both formats, no extra dependencies): IMU, GPS, baro and magnetometer mapped to Kestrel's frames and units and replayed through `kestrel_replay`, scored against the autopilot's own EKF (RMS position and velocity difference, NEES of the gap). A public PX4 flight and an ArduPilot autotest flight are fetched at test time, never committed. |
| ROS 2 and PX4 | `kestrel_ros`: simulator, navigation and mission nodes that close the loop over ROS 2 Jazzy topics, with a launch test in CI. A PX4 bridge feeds Kestrel's estimate to EKF2 as external-vision position and velocity, and a CI job has PX4's SIH simulator fly a lawnmower survey on it with GPS denied, scored against SIH's truth. |
| MAVLink HIL | A small MAVLink v2 codec (checked byte for byte against pymavlink, fuzzed) and `kestrel_mavlink`, a lockstep simulator endpoint for PX4's `simulator_mavlink` (the protocol Gazebo Classic and jMAVSim speak): PX4 SITL connects over TCP 4560, gets IMU, magnetometer, barometer, GPS and ground truth from Kestrel, and its motor outputs drive Kestrel's rotor model directly. A ground station can watch over UDP. A CI job flies PX4 against it. With `--autopilot`, Kestrel's own autopilot flies instead, and a ground station such as QGroundControl uploads missions and sends commands, over a MAVLink 2 signed link with `--signing-key`. |
| Battlefield platforms | Tanks, APCs, SAMs, jets and helicopters on blue, red or neutral sides, driving or flying routes; red ground forces are the tracked vehicles, aircraft the intruder, and SAMs fire on drones in range and line of sight with a kill probability. |
| DIS (military simulations) | `kestrel_dis`: IEEE 1278.1 version 7 Entity State PDUs for every drone and platform (WGS-84 ECEF, Euler angles from the ECEF frame, FVW dead reckoning, SISO-REF-010 types and forces), and entities from VBS4, VR-Forces or AFSIM fed back in as the swarm's intruder and tracked ground vehicles. Byte-checked against a hand-worked PDU; positions checked over loopback UDP to 3 cm. |
| Embedded build and HIL | The filter cross-compiles for Cortex-M7 with no heap use. A device runs it behind a COBS + CRC-16 serial protocol; a HIL test checks its estimates against the desktop filter. |
| Performance budget | CI checks allocations and acceptance counts for all four filters. ESKF prediction took 0.56 µs per call in the desktop benchmark below. |
| Log export | Any run exports to MCAP (`foxglove.*` schemas, NED to ENU) with a ready-made Foxglove Studio layout, or to a versioned binary log (every telemetry column at full precision, the whole covariance diagonal, mode, behavior and events per 10 Hz step) that `kestrel_logdiff` compares, naming the first step and field where two runs part. |
| Quality gates | Linux GCC/Clang, macOS and Windows MSVC builds; AddressSanitizer + UBSan; clang-tidy with warnings as errors; line coverage; libFuzzer on the scenario parser, the device's serial input and the MAVLink parser. |
| Requirements traceability | 127 requirements, each mapped to unit tests, scenarios or CI jobs; a checker fails CI on a dangling reference or an untraced test. |
| Results dashboard | Dependency-free HTML/SVG dashboard built from the runs and deployed to Cloudflare Workers by CI: flight playback in 2D and 3D, seed comparison, failing-only filter, CSV export, and study panels for the swarm, filter variants, sensitivity and real data. |

## Architecture

```mermaid
flowchart LR
    Scenario["Scenario file<br/>outages · link loss · battery · fence"]
    subgraph World["Simulated world (truth)"]
        Vehicle["Vehicle dynamics<br/>multirotor, 200 Hz"]
        Sensors["Sensor models<br/>IMU · GPS · baro · mag · VO"]
    end
    subgraph Autonomy["Autonomy (sees estimates only)"]
        ESKF["Navigation filter<br/>ESKF · IESKF · UKF · IEKF, 21 states"]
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
    Harness --> Dashboard["Static dashboard<br/>Cloudflare Workers"]
```

| Component | Responsibility | Rate |
| --- | --- | --- |
| `Vehicle` | Truth state; acceleration follows the command through a 0.25 s lag; body tilts to produce it; yaw follows the track. | 200 Hz |
| Sensor models | Noisy, biased IMU; GPS (σ 1.5 m horizontal); baro (σ 0.4 m); magnetometer yaw (σ 0.03 rad); VO body velocity (σ 0.1 m/s, Gauss-Markov bias, 2 % scale error, 80 ms latency); laser altimeter (σ 0.3 m). | 200 / 5 / 25 / 10 / 20 / 10 Hz |
| `NavFilter` (`Eskf`, `Ukf`, `Iekf`) | Strapdown propagation, gated and delayed updates, covariance. A GPS-free twin runs alongside as the spoofing reference. | 200 Hz predict |
| Integrity | `SensorHealth`, `StuckDetector`, `SpoofMonitor`, `TerrainNav` (particle filter). | per sensor |
| `Mission` | Behavior tree, contingency checks, lawnmower waypoints, landing detection. | 10 Hz |
| Controller | Position error to velocity setpoint to acceleration command, with limits. | 50 Hz |
| `runScenario` | Wires it together, logs 10 Hz telemetry and every decision. | — |

## Navigation filter

The filter follows Solà, *Quaternion kinematics for the error-state Kalman filter* (2017). The nominal state is propagated with the IMU. A small error state, with the attitude error expressed in the body frame, carries the covariance. Corrections are injected into the nominal state after each accepted update. [`docs/DESIGN.md`](DESIGN.md) has the equations and the Jacobians.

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
| Rotor and airframe drag | `b_a,xy − (k·n + k₂·‖v − w‖)·(Rᵀ(v − w))_xy`, n the rotor speed over a hover's | Horizontal specific force; makes wind and air-relative velocity observable |
| Terrain height | `−p_z − (c + ∂h/∂n·p_n + ∂h/∂e·p_e)` | Laser height above the terrain plane fitted over the estimate's 1σ area; the plane's misfit is added to the noise. On [a map that is wrong](#terrain-maps-that-are-wrong) its error is one more state |
| Terrain fix | `p_xy` | Once only, when the particle filter first locks on; inflated 3× because it shares the filter's velocity |
| Airspeed (opt-in) | `(Rᵀ(v − w))_x` | Pitot, wing flight only; makes wind observable there; isolated and re-admitted on faults |
| Optical flow (opt-in) | `(Rᵀv)_xy` | Flow de-rotated with the filter's gyro rate, times the rangefinder distance; range noise scales the whole vector |
| Radar (opt-in) | `Rᵀv` | From the Doppler shifts of about 20 points; the noise states how crooked the radar may be mounted, across the direction of flight |
| Lidar turn (opt-in) | `Rᵀv` | From laying a turn over the last few seconds of them; the noise is 100 m/s in a direction that nothing around the drone shows |
| Lidar beam (opt-in) | terrain height at the hit point | Same model as the laser height, with the plane fitted around the hit point; the beam's tilt uncertainty joins the noise |

**One interface, four filters.** `Eskf` (with `iterations > 1` it becomes an iterated, Gauss-Newton update), `Ukf` (sigma points in the 21-D error space, mapped onto the state with ⊞ so attitude never leaves SO(3)) and `Iekf` share the `NavFilter` base, which owns gating and the delay buffer. `Iekf` is a right-invariant EKF (Barrau and Bonnabel), in the "imperfect" form with IMU biases: attitude, velocity and position errors live on SE₂(3) in the world frame, where their transition depends on neither the IMU sample nor the estimate, so a poor estimate cannot invent information along unobservable directions. A unit test hovers it on GPS alone for 60 s and checks it gains no yaw information. It keeps its covariance in the ESKF layout, so every consumer reads it unchanged, and converts to invariant coordinates at the current estimate, which is lossless. Scenario files pick one with `filter = eskf | ieskf | ukf | iekf`, and the test suite holds the alternatives to the same expectations.

**Delayed measurements.** The base class keeps the last 64 IMU steps (state, covariance, IMU sample, measurements applied). A measurement that is *d* steps old rewinds to that step, is applied there, and the filter replays forward. A unit test checks that a measurement applied 10 steps late gives the same state, to 1e-9, as applying it on time.

**Cost.** Covariance propagation multiplies by F's non-zero blocks only. It is about 25× cheaper than a dense 21×21 product and checked against the dense form in a test. 300 closed-loop runs (two filters each) take about 20 s on a laptop.

**Consistency.** Kestrel averages NEES across all seeds at each timestep and checks it against the two-sided 95 % chi-square bounds for 3N degrees of freedom. Across the 13 scenarios where the filter is told the truth, the average NEES is about **3.0** (3.00 is ideal). The two spoofing scenarios are excluded on purpose, because the filter is being fed lies.

## Redundant navigation channels

One IMU is a single point of failure: when its gyro freezes, all the drone can do is land where it is. `nav_channels = 2` or `3` gives it that many sets of IMU, barometer and magnetometer. Each set feeds a navigation filter of its own (with its own GPS-free twin), and all of them run side by side. PX4 calls these EKF instances and ArduPilot EKF lanes. GPS, cameras, lidar and radios are shared.

- **Changing over.** The drone flies on one channel. It changes to the best spare when the active IMU is found stuck or [far too noisy](#every-sensor-every-way), or when the active filter has refused at least 6 more of its last 20 readings per sensor than the spare has. That is half of what isolates a sensor, so a bad IMU is dropped before it costs a good compass. After a change the new channel would have to fall as far behind again, so the drone does not flit between them. It logs `nav_channel_switch` with the reason.
- **Shared trouble moves nothing.** A GPS glitch, a spoofer or a steel structure near the compass makes every channel refuse alike. Over 4 seeds of every single-vehicle scenario flown with three channels, the only changes besides the two scenarios with a faulty IMU or barometer came in the two that feed the filter a false GPS on purpose with its monitor off.
- **Two channels are enough** to pick the good one, because the vote is held against GPS, compass and barometer, not between the IMUs.
- **What it costs.** A flight with three channels takes 2.6 times as long to simulate. Without the key nothing changes: the spares draw from random streams of their own, so the channel flown on sees the same flight either way.

`gyro_stuck`, `gyro_offsets`, `baro_frozen` and `baro_biases` hit the first set, or the first `faulty_channels` sets. If every IMU fails, the drone lands in place as before.

| Fault, 20 seeds | One channel | Three channels |
| --- | --- | --- |
| Yaw gyro freezes (`imu_fault_redundant`) | Lands in place on every seed | Changes over in 0.5 s and **finishes the survey** on every seed; worst error 2.8 m |
| Yaw gyro reads 3°/s high (`gyro_drift_redundant`) | **Flies away** on every seed, up to 10 km. The reading is live, so the stuck detector never trips, and the filter turns down the GPS and compass that contradict it | Changes over within 2.9 s and finishes on every seed; worst heading error 7.0° |

## Heading without a compass

A dead or bent compass should not end a flight. With `gps_velocity = 1` the receiver also reports its velocity (0.1 m/s 1σ per axis, an assumed figure), and with `backup_yaw = 1` a second estimator finds the heading from that and the IMU alone. The IMU feels an acceleration along the drone's own axes and GPS sees the same acceleration in north and east, so the angle between the two is the heading.

The estimator is a Gaussian-sum filter ([Alspach and Sorenson 1972](https://doi.org/10.1109/TAC.1972.1100034)), the idea behind PX4's EKF-GSF, written here from scratch. Five of Kestrel's own ESKFs start at headings 72° apart. Each is weighted by how well it explains the GPS velocity, and the wrong ones lose as soon as the drone accelerates.

- **It knows when it does not know.** Its variance covers how far the five still disagree. Over 200 flights from random headings, a 4 s departure at 2 m/s² and a turn left it 1.0° (1σ), and the mean squared error was 0.94 times its variance (1 is honest). In a hover it claims nothing: noise matches some heading by chance and would talk it into 12° after 10 minutes, so while the heading is not found (5° 1σ) it starts over every 10 s.
- **Who is wrong.** A heading that differs from the compass does not say which of the two is off, and a drifting gyro misleads the backup too. The compass is dropped only once the GPS velocity has been much better explained by the backup than by the main filter (a log-likelihood ratio of 15) and the compass itself is more than 3σ from the backup. The main filter and its GPS-free twin then start again from the backup's whole solution, because a wrong heading bends the velocity and the biases as well. It logs `yaw_backup`. This happens at most once a flight, and the compass stays off afterwards. While a converged backup contradicts the compass, the spoofing monitor waits: until that is settled, a wrong heading looks like a false GPS.
- **Compass isolated or silent.** The backup's heading is fused in its place, never with less variance than the backup itself has: both live off the same IMU and GPS.
- **No compass from take-off** (`mag_outages` from 0 s). The drone does not know which way it points and a hover will not tell it. It takes off on the backup's best guess, which turns its thrust by the same error as on a real drone, and that motion gives the heading away: found 2 to 15 s after take-off. The spoofing monitor waits until then. A compass that comes back before the heading is found is kept; one that comes back later stays off.

The gates already handled a compass that is far off. The dangerous one is a little off: it passes the gate, and the filter turns GPS down instead and reports a completed mission.

| Compass, 40 seeds, worst position error | Neither key | `gps_velocity` | Both |
| --- | --- | --- | --- |
| 3° off all flight | 28 m, and an honest GPS accused of spoofing on every flight | 28 m | **3.5 m** |
| 6° off all flight | 49 m, the same | 49 m | **3.5 m** |
| 11° off all flight (`compass_offset`) | 91 m | 91 m | **3.5 m** |
| 20° off all flight | 146 m; the median is 1.6 m, because the gate isolates it on 39 flights | not flown | **3.5 m** |
| 6° off from 90 to 200 s | 35 m | not flown | **3.5 m** |
| None from take-off (`no_compass`) | 855 m | 859 m | **3.5 m** |

- **False alarms.** With both keys on, 65 of the other single-vehicle scenarios, 3 seeds each, never dropped a good compass. Spoofed GPS is found as before, also with the compass off or dead.
- **What it does not fix.** A yaw gyro that reads 3°/s high still flies away on all 20 seeds, and so does one at 0.6°/s: the backup uses the same gyro. That takes [a spare channel](#redundant-navigation-channels). At 0.4°/s the flight was fine either way, but the 2 false spoofing alarms in 16 flights went away.
- **Rough IMUs.** With `mems` at a noise scale of 16, a compass 3° off is lost in the noise and 7 of 10 flights still accuse GPS (worst 24 m). At 6° all 10 were fine. Without a compass, 1 of 16 flights accused GPS late and was up to 58 m off.
- **A spoofer pulls harder.** GPS velocity makes the filter believe GPS more. With the monitor off (`gps_spoof_unmonitored`) the spoofer drags the drone 98 m instead of 63 m.
- **What the simulator leaves out.** Except after a take-off without a compass, a heading error does not turn the drone's thrust. The false velocity of a spoofer is its walking speed, with no attempt to match the drone's accelerations.

A flight with both keys takes 1.5 times as long to simulate. Without them nothing changes.

## Realistic IMU errors

A datasheet's noise figure is not all that is wrong with an IMU. On [real logs](#real-flight-data) Kestrel's filters are overconfident until their IMU noise is inflated 4 to 64 times. `imu_profile = mems` puts the missing errors into the simulated IMU, so the same thing happens in simulation, where the truth is known. The filters are not told about any of it:

| Error | `mems` | From |
| --- | --- | --- |
| Scale, each axis (1σ) | 1 % | TDK's sensitivity error for the ICM-20602 |
| Tilt of each sensing axis (1σ) | 0.5° | Assumed |
| Bias drift with temperature (1σ) | 0.2 mg and 0.015°/s per °C, over a 20 °C warm-up with a 5 minute time constant | [Bosch BMI088](https://www.bosch-sensortec.com/products/motion-sensors/imus/bmi088/); the warm-up is assumed |
| Vibration, each axis (RMS, at hover thrust) | 10 m/s² and 1 rad/s | The accelerometer's is inside what [ArduPilot](https://ardupilot.org/copter/docs/common-measuring-vibration.html) calls acceptable; the gyro's is what the S500 log below shows |
| Accelerometer saturation | 24 g | Bosch BMI088 |

The vibration comes from four slightly different rotors, at their speed (90 Hz at hover, following the thrust) and at twice it. The IMU samples it at 1,600 Hz and averages down to 200 Hz.

| 20 seeds each | Average NEES, GPS throughout (ideal 3) | Time in 95 % band | Average NEES, GPS out for 240 s | Time in 95 % band |
| --- | --- | --- | --- | --- |
| Default IMU | 2.90 | 98 % | 3.01 | 99 % |
| `mems`, only the scale errors | 16.0 | 13 % | 25.5 | 8 % |
| `mems`, only the tilted axes | 32.8 | 6 % | 46.4 | 6 % |
| `mems`, only the temperature drift | 3.75 | 71 % | 4.14 | 61 % |
| `mems`, only the vibration | 2.94 | 98 % | 3.02 | 99 % |
| `mems` | 122; one flight turned home and one flew away | 5 % | 99.5; one flight turned home | 7 % |
| `mems`, `imu_noise_scale = 4` | 5.36 | 29 % | 8.18 | 15 % |
| `mems`, `imu_noise_scale = 8` | 3.41 | 79 % | 4.19 | 45 % |
| `mems`, `imu_noise_scale = 16` (`imu_realistic`) | **2.95** | 94 % | **3.24** | 98 % |

- **Scale and alignment do the damage.** Every turn leaves an attitude error the filter does not expect, so it trusts its prediction and turns GPS down. The spoofing monitor then accuses an honest GPS on 17 of the 20 flights. `imu_noise_scale` inflates the filters' four IMU noise terms, as `kestrel_replay --imu-noise-scale` does, and at 16 every flight completes.
- **Vibration matters once it clips.** With a 16 g accelerometer and no other error, 30 m/s² RMS changes little (NEES 3.2), while at 60 m/s² half of the flights are lost. ArduPilot's rule of thumb, which was not used to tune this, is that 30 is generally fine and above 60 nearly always gives trouble. Its figure is measured in the autopilot after filtering, so the two agree only roughly.
- **What still breaks.** Every scenario was flown with `mems` at a noise scale of 16, 3 seeds each: 34 of 219 runs miss an expectation. A quadrotor that has lost a rotor spins at about 20 rad/s, where a 1 % scale error is a large rate error, and never gets down. The motor-failure detector takes 0.6 s instead of 0.1 s to name the rotor. Optical flow, map matching, terrain matching and the wing-borne flights drift further than they are allowed to. These are open.

The gyro never saturates, because the simple vehicle turns within one tick when it changes to wing flight. The airframe itself does not shake, so there is no coning error.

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
| Lost link | Return home when no C2 heartbeat has arrived for `link_timeout` (3 s). With `radio_terrain`, hills cut the link too (see below). |
| Low battery | Return home when battery is below `reserve + cost of getting home from here`, so the threshold moves with distance. |
| Critical battery | Land where the vehicle is, preempting everything else. With `safe_landing`, land on better ground nearby (below). |
| Safety monitor holding | If the runtime safety monitor has overridden the tree for 15 s, the tree gives up the leg and goes home. |
| IMU failure | A gyro or accelerometer axis that repeats the same reading for 0.5 s trips the stuck-sensor detector. For a gyro the filter goes back to where it stood when the reading first repeated and takes the same half second again without that axis, because the frozen rate has bent its heading, tilt and velocity. It stops believing the axis and widens attitude uncertainty, and the vehicle lands where it is, unless it has [a spare channel](#redundant-navigation-channels) to change to. |
| Latching | The first return-home reason is latched and logged. Later conditions don't change the decision. |

### Choosing where to come down

By default an emergency lands the drone straight down. Over a building that never ends well: the safety monitor holds it a few metres above the roof until the battery is empty. With `safe_landing = 1` a multirotor looks at its onboard map (the height grid, `buildings` and `ground_cover`) and lands on the best ground it can still reach ([`landing_spot.cpp`](../src/planning/landing_spot.cpp)).

- **Score.** Every spot on a 5 m grid costs seconds: 1 for each degree of slope and 10 more for each degree past 10°, up to 6 for a building close by, 20 for a road, 30 where people walk, 60 for water, and the flight there. Straight down is scored the same way and wins ties. The launch pad costs only the flight.
- **Uncertainty.** A spot must be `building_clearance` plus 3σ from every building, inside the fence and outside no-fly zones with the usual margins. Slope and cover are the worst within 3σ.
- **Reach.** The flight has to fit the time that the failure leaves and at most 250 m, against the estimated wind, and the battery must cover it and the landing with 1 % to spare. The way there is a real route round and over buildings and zones, timed leg by leg: climbs at 3 m/s, slower where it follows steep ground, and no faster than an `onboard_map` lets it fly. The drone comes down on the way. Buildings that its lidar has found count like surveyed ones.
- **Safety.** The fence, the no-fly zones and the safety monitor stay in force. When the time is up it lands where it is.

| Failure | Time to divert | Comes straight down when |
| --- | --- | --- |
| Critical battery | 30 s | nothing better is in reach |
| Failed rotor | 20 s | nothing better is in reach, or the rotors left lift less than 1.3 times the weight (two are counted as gone, since the one opposite idles) |
| IMU fault | 10 s | the ground below is not a building, water or steeper than 10°: without a gyro it may not keep its attitude for long |

It also comes straight down on the launch pad and below 5 m. The log says what it chose and why: `divert`, `divert_arrived`, `divert_stopped` or `land_in_place`. `summary.json` holds what the drone really came down on, from the truth, for `expect_touchdown_on`, `expect_touchdown_room_min` and `expect_touchdown_slope_max_deg`.

[`tools/landing_study.py`](../tools/landing_study.py) flies the same 600 emergencies both ways, 40 for each row. These are the flights that ended on a building or held above one, in water, on ground steeper than 10° or with an empty battery:

| Bad landings, straight down → `safe_landing` | Downtown San Diego | La Jolla | Open hills |
| --- | --- | --- | --- |
| Critical battery | 20 → 0 | 16 → 0 | 32 → 0 |
| Critical battery, no GPS | 35 → 15 | 30 → 17 | 31 → 2 |
| Critical battery, 12 m/s wind | 19 → 0 | 16 → 0 | 32 → 0 |
| IMU fault | 16 → 6 | 20 → 0 | 32 → 0 |
| Failed rotor | 16 → 0 | 18 → 1 | 30 → 0 |

All together, 363 of 600 became 41. It diverted 438 times, moved at most 143 m and never ran out of time or battery (the least left was 0.7 %). The median flight reached the ground sooner than straight down (37 to 41 s against 48 s in the cities), because it comes down faster on the way. Touchdown was as close to its estimate as before: 0.2 to 0.4 m in the median, and about 4 m without GPS. One flight did worse, over the hills without GPS: it left ground that was flat by the truth and landed on a 15° slope, 9 m from where it thought it was.

- **Without GPS in a city it often finds nothing.** 3σ grows to 20 m or more and no spot is that far from a building, so it comes straight down, and the safety monitor then holds it in the air near the buildings, as without the key. That is 30 of the 41.
- **What it cannot see.** The map has no trees, wires, parked cars or moving people, and the simulator's map is exact, which a real one is not. A height grid has no detail finer than its cells (10 to 40 m here). `ground_cover` is only as good as its source: in the study it is the city's water mask and the 600 streets and footpaths that its traffic uses, not every road.
- **What the simulator leaves out.** A drone with a stuck gyro keeps its attitude here, so the gain after an IMU fault is an upper bound. An empty battery does not make it fall, so the study counts one as a bad landing.

## Scenarios and results

Each scenario is a plain-text file in [`scenarios/`](../scenarios). The numbers below are the worst case over 20 seeds per scenario: 720 single-vehicle runs plus the swarm runs and the dashboard studies. CI rebuilds them on every push. All runs use 4 m/s gusty wind unless stated.

Multirotors fly the realistic [rotor aerodynamics](#rotor-aerodynamics), the default since December 27, 2026. Studies in other sections that quote a multirotor's numbers are older and used the simple vehicle: add `rotor_model = 0` to repeat them.

**Navigation and integrity**

| Scenario | What happens | Outcome (20/20) | Worst case over 20 seeds |
| --- | --- | --- | --- |
| `nominal` | Full survey, all sensors healthy | `completed` | 0.45 m horizontal RMSE with GPS (GPS σ is 1.5 m); lands within 0.83 m of home |
| `gps_denied_survey` | GPS jammed for 240 s mid-survey | `completed` | **6.2 m** worst drift over about 2.2 km flown without GPS (0.3 %) |
| `vo_latency` | Same outage, VO 250 ms late | `completed` | 6.2 m worst drift: delayed fusion costs almost nothing |
| `imu_realistic` | The same outage on an IMU with [realistic errors](#realistic-imu-errors) | `completed` | 11.7 m worst drift; median NEES 2.7 with the filters' IMU noise inflated 16 times. Without that it is 72, and one of the 20 flights flew away |
| `gps_vo_loss` | GPS jammed, then visual odometry lost | `rth:nav_degraded` | Turns home 60 to 65 s after losing VO; lands up to 97 m off, inside the filter's 3σ |
| `terrain_nav` | Same losses, over hills with a laser altimeter | `completed` | Terrain matching lets it **finish the survey**; worst error 31 m over 20 seeds, RMSE 2.9 m in the median flight |
| `terrain_follow` | Survey 40 m above hills up to about 45 m tall | `completed` | 38 to 52 m above the ground, no safety interventions |
| `gps_glitch` | GPS jumps 80 m for 30 s | `completed` | Gate rejects the glitch; worst error 2.2 m |
| `gps_spoof` | GPS walked away at 0.5 m/s, inside every gate | `completed` | Spoof detected within 36 s; worst error 14 m |
| `gps_spoof_unmonitored` | Same attack, monitor off | `completed` | RMSE at least 10.5 m and up to 45 m: the attack is real |
| `camera_fault` | Visual odometry reads 50 % too fast, GPS working | `completed` | GPS and the IMU outvote the camera; worst error 4.2 m over 60 seeds, 1.9 m in the median flight (175 m, and the GPS thrown out, before) |
| `camera_fault_gps_denied` | GPS jammed, and the camera's velocity falls to a third | `rth:nav_degraded` | The camera is found out by its jump, and the drone goes home on its IMU: 70 m off on average and always within its own 3σ (it flew into the ground before) |
| `accel_fault` | One accelerometer axis reads 1 m/s² too high | `emergency_land` | Camera and GPS outvote the IMU; it lands in place, worst error 7.4 m |
| `gnss_raim` | One satellite's range drifts at 0.5 m/s for 300 s | `completed` | RAIM excludes it about 15 s in; worst error 4.6 m, RMSE 0.7 m over 20 seeds |
| `gnss_tight_raim` | The same drift, tightly coupled | `completed` | RAIM on the filter's innovations excludes it; worst error 2.4 m, RMSE at most 0.43 m over 20 seeds |
| `gnss_tight_canyon` | Three satellites in view and VO out for 180 s, moving sky, multipath | `completed` | Tightly coupled: **finishes the survey**; worst error 3.7 m, RMSE 0.9 m median and 2.0 m at most over 20 seeds |
| `gnss_loose_canyon` | The same canyon, loosely coupled | `rth:nav_degraded` | Three satellites give no fix: every seed turns home, worst error up to 114 m |
| `gnss_raim_off` | Same drifting satellite, RAIM off | `completed` | The fix follows the satellite until the gate and the spoofing monitor react: worst error 16 m, ensemble NEES inside its bounds 30 % of the time |
| `imu_fault` | Yaw gyro freezes mid-survey | `emergency_land` | Detected in 0.5 s; lands in place with the filter still consistent |
| `imu_fault_redundant` | The same with three navigation channels | `completed` | Changes over in 0.5 s and **finishes the survey**; worst error 2.4 m over 20 seeds |
| `gyro_drift_redundant` | Yaw gyro reads 3°/s high, never stuck, three channels | `completed` | The bad channel is dropped within 2.0 s; with one channel every seed flies away |
| `baro_fault` | Barometer jumps 15 m, later freezes | `completed` | Isolated and re-admitted; worst vertical error 1.5 m |
| `mag_disturbance` | Magnetometer off by 20° for 110 s | `completed` | Isolated; worst yaw error 7.6° |
| `compass_offset` | Compass 11° off all flight, with the [backup heading](#heading-without-a-compass) | `completed` | Compass dropped within 15 s; worst error 2.4 m over 20 seeds, against 90 m without the backup |
| `no_compass` | No compass from take-off, with the backup heading | `completed` | Heading found 2 to 15 s after take-off; worst error 2.7 m over 20 seeds |
| `high_wind` | 10 m/s wind with 1.5 m/s gusts | `completed` | Wind estimated to 0.2 m/s RMS from the drag on rotors and airframe |
| `ew_transit` | Known GPS jammer between home and the survey | `completed` | Transit legs route around it: **0 s** without GPS on every seed |
| `ew_transit_unrouted` | Same jammer, routing off | `completed` | Straight through it both ways: at least 36.7 s without GPS |
| `flow_survey` | The `gps_vo_loss` losses at 25 m and 7 m/s, with optical flow and its rangefinder | `completed` | Finishes the survey without GPS or VO: worst 9.7 m, lands within 8.2 m (`gps_vo_loss` gives up) |
| `radar_survey` | The `gps_vo_loss` losses at the usual 40 m and 10 m/s, with a [Doppler radar](#radar-velocity-in-the-dark) | `completed` | Finishes the survey without GPS or VO: worst 7.5 m, lands within 6.1 m |
| `dark_tunnel` | `env_railway_tunnel` with the lights off, and a Doppler radar | `completed` | Lands at the far end on all of 60 seeds, worst error 5.0 m; without the radar every flight hits a wall |
| `dark_garage` | `env_parking_garage` with the lights off, on [lidar odometry](#lidar-odometry) | `completed` | Lands at the far end on all of 40 seeds, worst error 6.8 m |
| `dark_warehouse` | `env_warehouse` with the lights off, on lidar odometry and a Doppler radar | `completed` | All of 40 seeds, worst error 3.8 m |
| `altimeter_spoof` | `terrain_nav` at 50 m with a radar altimeter that a repeater lies to | `completed` | The false echo is found within three seconds and left out: median worst error 26 m over 20 seeds, 22 m without the repeater |
| `altimeter_spoof_unchecked` | Same attack, no check of the echoes | any | 428 m off in the median flight and up to 676 m (2 of 20 get away with less than 100 m): the attack is real |
| `lidar_terrain_nav` | `terrain_nav` with an 8-beam lidar fan | `completed` | Each beam is a terrain height where it hit: worst 25 m and median 13 m, against `terrain_nav`'s 31 m and 17 m |
| `terrain_nav_rough_map` | `lidar_terrain_nav` with [an elevation map as rough as the free global ones](#terrain-maps-that-are-wrong) | `completed` | Finishes on all of 60 seeds and lands 32 m off on average, 11 m on an exact map. A drone that trusts the map crashes or gives up on 15 of them, and lands 900 m off in the median flight |
| `motor_failure_hex` | Hexacopter loses a rotor mid-survey | `emergency_land` | Holds attitude and heading on five rotors and lands where it is, on all 20 seeds |
| `motor_failure_quad` | Quad with 3:1 thrust loses a rotor | `emergency_land` | Spins at about 12 rad/s with its thrust held up and lands, on all 20 seeds |
| `motor_failure_hex_fdi` | `motor_failure_hex` with no ESC report (`motor_fdi`) | `emergency_land` | The IMU detector isolates rotor 0 within 0.11 s and the hex lands, on all 20 seeds |
| `motor_failure_quad_fdi` | `motor_failure_quad` with no ESC report | `emergency_land` | Rotor 1 isolated within 0.1 s; the quad gives up its heading and lands, on all 20 seeds |
| `safe_landing_city` | Critical battery over a roof between city blocks, with `safe_landing` | `emergency_land` | Lands in the one open block, at least 22.4 m from a building and with 2.5 % left; without the key it hangs over the roof until the battery is empty |
| `safe_landing_hills` | Hexacopter loses a rotor over a 35° hillside, with `safe_landing` | `emergency_land` | Lands on ground no steeper than 2.6°, on all 20 seeds |
| `delivery` | Quad delivers a 0.5 kg parcel on a 3 m cable to a drop point and comes home | `completed` | Parcel within 2 m of the point, swing under 35 degrees in flight and 8 at the release, on all 20 seeds |
| `delivery_dryden` | The same in 8 m/s wind with Dryden turbulence | `completed` | Parcel within 4 m of the point, swing under 55 degrees in flight and 25 at the release, on all 20 seeds |
| `motor_fdi_dryden`, `motor_fdi_dryden_hex` | Healthy quad and hex in Dryden turbulence, detector on | `completed` | No false alarm on any of 20 seeds |
| `motor_failure_quad_weak` | The same on a quad with 1.6:1 thrust | `crashed` | Two rotors cannot carry it: it hits faster than 3 m/s on every seed |
| `dryden_wind` | 8 m/s wind at 6 m with Dryden turbulence and shear | `completed` | Wind estimated to 0.34–0.44 m/s RMS (20 seeds) against a mismatched filter model; NEES 96 % inside its bounds |
| `vtol_aero_wind` | `vtol_survey` in 10 m/s wind with aerodynamic wing flight | `completed` | Stall assist and drag cost 13 % more battery on seed 1 than the kinematic wing says |
| `minsnap_survey` | Nominal survey as a minimum-snap trajectory | `completed` | Lanes held to 0.84 m (straight legs 1.18 m), lane-end overshoot 0.6 m (1.2 m), but 355 s against 250 s (10 seeds, simple vehicle) |
| `corridor_survey` | A corridor of 45 m legs with bends of 10 to 30°, in a work window that ends at 90 s | `completed` | Finished in time on all 20 seeds; with `trajectory = waypoints` it takes 84 s and all 20 are sent home part way (`rth:time_budget`) |
| `airspeed_survey` | `vtol_survey` with a pitot, a wind shift in wing flight and 60 s of pitot icing | `completed` | Icing isolated and re-admitted on every seed; wing-flight wind error 0.9–1.3 m/s RMS after the shift, against 8.5–9.7 m/s without the pitot (5 seeds) |
| `map_nav` | The `gps_vo_loss` losses, camera matched to a map | `completed` | Finishes the survey: worst error 11 m, 4.6 m in the median flight (`gps_vo_loss`: 97 m, and it gives up); lands within 11 m |
| `map_nav_featureless` | The same, with a lake in the survey | `completed` | Matches refused over water 2 to 5 times a run, never a false fix; worst error 10 m, 5.0 m in the median flight |
| `map_nav_mission_bay` | VTOL at 120 m over Mission Bay without GPS or VO, camera matched to the real aerial photo | `completed` | Matches refused 17–22 % of the time (water, bare fields, the freeway); worst 60 m crossing the bay, metres again on the far shore; lands within 10.5 m |
| `camera_flight` | A survey beside Mission Bay without GPS from take-off to landing, on frames made from a real aerial photo ([how](SLAM.md#flying-on-camera-frames)) | `completed` | Never more than 16 m off (20 m over 60 seeds), 8.4 m in the median flight; lands within 6.5 m. No velocity over the bay and below about 10 m |

**Mission autonomy**

| Scenario | What happens | Outcome (20/20) | Worst case over 20 seeds |
| --- | --- | --- | --- |
| `link_loss` | C2 link drops and stays down | `rth:link_lost` | Decision 3.0 s after loss (timeout 3 s, 10 Hz loop) |
| `low_battery` | Starts at 40 % charge | `rth:battery_low` | Turns back early, lands with at least 16.2 % (reserve 12 %) |
| `cold_battery` | Two-thirds charge at −15 °C (completes when warm) | `rth:battery_low` | About 40 % of the charge locked away at take-off, some given back as the pack warms; turns home a minute early and lands with at least 17.9 % usable |
| `geofence` | Survey plan crosses a 330 m fence | `rth:geofence` | Furthest true point 15.7 m inside the fence; the safety monitor never had to act |
| `no_fly_zone` | Two no-fly zones inside the survey | `completed` | Every leg routed around them; true path never closer than 9.1 m to a zone edge |
| `no_fly_popup` | A zone appears across the path at t = 120 s | `completed` | Re-planned on the spot; closest approach 10.2 m |
| `unmapped_buildings` | Three buildings in the survey area that the map lacks | `completed` | [Mapped by lidar in flight](#mapping-what-the-survey-lacks) and flown round or over; never closer than 6.5 m. Without the map every flight crashes |
| `nfz_unplanned` | Planner off, mission flies at a zone | `rth:safety_blocked` | Safety monitor brakes and holds it out (closest 5.3 m), then the tree gives up and goes home |
| `nfz_unplanned_wing` | The same with a VTOL in wing flight | `completed` | Safety monitor turns it away at the bank limit each time (closest 5.9 m); the survey goes on |
| `vtol_survey` | VTOL surveys 1.2 × 1.0 km | `completed` | Transitions, wing survey and hover landing; lands with at least 46 % battery |
| `tailsitter_survey` | Tail-sitter surveys 1.2 × 1.0 km | `completed` | Takes off on its tail, pitches over 90° and back, 3-axis magnetometer; lands within 0.82 m with at least 46 % battery |
| `multirotor_long_survey` | Same area, multirotor | `rth:battery_low` | Can't cover it on one battery; goes home part-way with 16 % |
| `ship_recovery` | Tail-sitter from a ship at 5 m/s, sea state 3 | `completed` | On the deck every time, within 0.52 m of the spot; deck tilt at touchdown at most 3.5° |
| `ship_recovery_rough` | The same in sea state 5 | `completed` | Waits for a predicted quiet spell: tilt 2.2° median, 4.4° at the 90th percentile, 5.6° worst |
| `ship_recovery_no_window` | Sea state 5, descends at once | `completed` | Baseline: tilt 3.5° median, 8.4° at the 90th percentile, 12.2° worst |
| `ship_recovery_gps_denied` | GPS and VO lost at sea (multirotor) | `rth:nav_degraded` | Turns back, finds the deck by its beacons, lands within 0.68 m of the spot every time |
| `ship_precision` | Sea state 5, 8 m/s gusty wind, IR-LOCK beacon on the spot | `completed` | Touchdown 0.006 m from the spot median, 0.016 m worst |
| `ship_precision_off` | The same, deck broadcast and GPS only | `completed` | Baseline: 0.23 m median, 0.68 m worst |
| `pad_precision_gps_denied` | GPS jammed from 40 s to the end, AprilTag on the pad | `completed` | 0.013 m from the pad on average, 0.023 m worst |
| `pad_gps_denied_off` | The same jamming, no tag | `completed` | Baseline: 4.3 m on average, 8.3 m worst |
| `skill_orbit` | A plug-in skill flies a 2-minute orbit | `completed` | Hands back and lands within 0.9 m |
| `skill_rogue` | A bad plug-in flies at a no-fly zone | `rth:safety_blocked` | Held out by the safety monitor (closest 5.4 m from the edge), then sent home |
| `skill_rogue_fence` | A bad plug-in heads past a 500 m fence | `rth:geofence` | Turned home by the tree; furthest true point 487 m |

**Swarm and perception**

| Scenario | What happens | Result |
| --- | --- | --- |
| `swarm_search` | 3 drones, 9 lanes, radio drops 30 % of broadcasts, one drone fails at 150 s | 20/20 seeds cover every lane, 0 lanes flown twice, the failed drone's 2 unfinished lanes re-auctioned every time, coverage done in under 6 minutes |
| `swarm_contested` | GPS jammed over part of the area, visual odometry lost; cooperative localization on | Every lane done, every drone completes; worst navigation error 14.6 m |
| `swarm_contested_solo` | The same with cooperative localization off | Worst navigation error 22 to 56 m; 6 or 7 of 7 lanes done |
| `swarm_dense` | 6 drones in a small area | Closest approach 14.2 m (0.2 to 11 m with avoidance off) |
| `swarm_intruder` | A non-cooperative aircraft flies head-on at a survey drone, seen only through a sensor track | Passes at least 17.1 m away on all 20 seeds (within 1.2 m with avoidance off) |
| `swarm_daa_radar` | The same aircraft from 5 km out, seen by each drone's forward-looking DAA radar; the drones keep the F3442 well clear (610 m or 76 m) | Never out of well clear on 20 seeds, closest pass 108 m (16 to 27 m with the radar but no well clear) |
| `swarm_daa_blind` | It overtakes a drone from behind, outside the radar's sector | Never seen: passes 0.07 to 1.1 m away on 20 seeds (38 m at worst with an all-round sensor) |
| `swarm_daa_alerts` | Aircraft meet two drones head-on, overtake them and pass 100 m overhead, under graded alerts | On 20 seeds corrective comes at least 66 s and warning at least 37 s before closest approach; the aircraft overhead never raises more than preventive |
| `track_vehicles` | 2 drones keep 3 moving vehicles in custody | Detections carry no identity; a track within 20 m of a vehicle 61 % of the time, against 60 % for `track_vehicles_nearest` |
| `track_vehicles_jpda` | The same with JPDA association | Custody 58 % (mean of 20 seeds) against GNN's 61 % |
| `track_vehicles_roads` | Vehicles on a 150 m road grid; JPDA and road-constrained prediction | Custody 52 %; on one seed of 20 it lost every vehicle (2 %) |
| `swarm_helo_patrol` | A helicopter flies a racetrack patrol across the survey at the drones' height, tracked with `air_tracker = imm` | Closest pass 5.8 to 22.4 m on 20 seeds, 16.3 m on average; every lane flown |
| `swarm_helo_overtakes` | That patrol lined up along a lane: the helicopter turns onto the drones from behind, tracked with `air_tracker = imm` | Closest pass 11.6 to 31.5 m on 20 seeds; with the straight-line track it was 0.3 to 6.3 m (simple vehicle) |
| `swarm_air_picture` | A helicopter patrol, a crossing helicopter and a jet overhead share a survey's sky | Every drone tracks all three; closest pass 13.7 to 23.8 m on 20 seeds; every lane flown |
| `armor_column_aware` | Drones told where the SAM is watch its column from outside its reach through gimballed cameras | No drone lost on 20 seeds; custody 41 to 76 % (82 % and 1.2 lost knowing nothing) |
| `armor_column_emitters` | Drones told nothing hear the SAM's radar, work out where it is and watch its column from outside its reach | No drone lost on 20 seeds; custody 33 to 51 % |
| `armor_platoon` | 3 drones keep custody of a red tank platoon in a wedge, patrolling a square | Custody 70 to 89 % on 20 seeds |
| `armor_column` | 3 drones track a red column (tank, 2 APCs, SAM) on the roads while the SAM fires on them | Custody 62 to 90 % on 20 seeds; 1.2 drones lost on average, never more than 2 |
| `sar_search` | Find 10 people with a downward camera | 200/200 find everyone, 4 of them with one false track; worst location error 1.2 m over 20 seeds |
| `sar_walking` | The same people, walking about at 0.5 m/s | 200/200 find at least 9 of 10 (98 % on average). Someone is counted twice in 32 % of runs, at most two people in one run; every final position inside the tracker's own 3σ, which reaches tens of metres for someone last seen minutes ago |
| `sar_gps_denied` | Same search, GPS jammed for 240 s | 20/20 find everyone; worst location error 10.3 m, 3.2 m on average; a false track on 3 of 100 runs |
| `sea_search` | 6 people adrift at 0.4 m/s, sea clutter; drifting expanding square from a ship | 20/20 find everyone, inside the tracker's 3σ, and land back on the deck; one false track on 3 of 20 runs |
| `swarm_ddil` | 3 drones; radio 1.5 s late, 30 % loss, 5 messages/s, range shorter than the area | 20/20 cover every lane with none flown twice; closest approach 12.5 m (28 m typical) |
| `swarm_ddil_relay_off` | `swarm_ddil`, but the drone alone in the east fails at 250 s, out of range | 20/20 cover every lane, but 2 lanes are flown twice on every seed: the ones it finished unheard. Coverage 397 s |
| `swarm_ddil_relay` | The same with `relay_hold`: a multirotor flies out before the split, predicted from the routes, and holds as a relay | 20/20 cover every lane with none flown twice; no drone presumed lost before the failure on 8 of 20 seeds (2 at most); coverage 369 s; closest approach 12.5 m |
| `swarm_mixed` | A tail-sitter and 2 multirotors split 11 lanes; bids use each airframe's speed | 20/20 cover every lane, none flown twice. The tail-sitter flies 5 or 6 lanes and coverage takes 219–220 or 281–282 s (3 lanes and 293 s on every seed when all bid at one speed); closest approach 21.2 m |
| `swarm_relief` | Three drones, 24 km of lanes, about 5 km to a battery, `battery_swap = 60` | Every lane flown once on all 10 seeds, in about 29 minutes and three sorties each; without the swaps 6 of 15 lanes |
| `swarm_formation` | Five drones fly a 2.6 km route as a wedge, 25 m apart, losing 20 % of their messages; one drops out at 180 s | The other four close up and finish on all 12 seeds; 1.2 m RMS off their places, never closer than 17 m |
| `swarm_sensor_fault` | One drone's accelerometer and another's camera go wrong in flight | The first lands where it is, the second leaves its camera out, and every lane is flown on 10 seeds; worst navigation error 7.5 m |

Zero false spoofing alarms in 520 honest runs (40 seeds × 13 scenarios). The highest honest CUSUM reached 8.7 against an alarm threshold of 40.

## Live ground station

[Kestrel Command](https://kestrel-autonomy.com/live/) opens **Shoreline survey** at Mission Bay. Three simulated Shield AI V-BATs share seven 750 m survey legs spaced 150 m apart. Open **Plan → Review preflight** to check the route or **View → Flight review** to follow an aircraft in 3D.

For a guided handoff, choose **Menu → Guided demo**. In **Wildfire Watch**, KST-02 stops reporting at 55 seconds. Inspect its last valid report and watch the other aircraft reclaim the two unfinished lanes in **Fleet**. Run to the end, then compare lane completion with observed area in **Debrief**.

![Kestrel Command showing the aircraft list, survey map and selected aircraft](assets/live-ground-station.png)

- **Plan** offers 13 exercises across seven [survey landscapes](../dashboard/live/assets/atlas/README.md). Draw the survey and priority boxes, choose a fleet, review expected coverage, and launch a seeded simulation. The optional elevation grid feeds sampled terrain into the simulator.
- **View** switches among Command, Survey, Flight review, Cockpit and Split cameras. **Menu → Aircraft hangar** opens 42 unarmed [Blender models](COMMAND.md#edit-the-models-in-blender) with orbit controls, each with its reported cost, speed, ceiling and range, sorted into single-use and reusable drones. Every one flies in a plan at its own cruise over a [survey sized to it](COMMAND.md#each-aircraft-flies-its-own-survey), from a Mavic 3 over a few fields to an X-47B across the 32 km field map, including [Shield AI V-BAT](https://kestrel-autonomy.com/live/?hangar=vbat) and [X-BAT](https://kestrel-autonomy.com/live/?hangar=xbat).
- **Debrief** includes an instructor summary and printable PDF report. Its flight recorder synchronizes reports, camera views, bookmarks and events. Save a simulation link or download the run, telemetry and scenario.
- The **Command** view reads like operator C2 software. Aircraft are MIL-STD-2525-style friendly air tracks with 30 s speed leaders and data blocks (altitude, ground speed, heading, 2σ, MGRS). Range rings and a compass rose surround HOME, and a range-and-bearing line runs to the selected aircraft. The map also shows the camera footprint on the ground, the leg each aircraft is flying, numbered lanes, hatched no-fly zones, an MGRS grid and a cursor readout. A status strip carries mode, navigation source, link, fuel or battery with minutes left, wind and mission time. **Master warning** and **master caution** lights flash until acknowledged (red warning, amber caution, cyan advisory). The detail panel adds a primary flight display, and the camera adds a full-motion-video overlay with sensor and frame-centre coordinates. **Layers → Dark streets** gives the dark basemap of C2 displays.
- **Studio** runs paired experiments in the background, sharing the seeds among up to eight WebAssembly workers. Compare changes across matching seeds, review event timing, and inspect [recorded-data results](results/validation.json) from two EuRoC rooms.

See the [station walkthrough, model limitations and plug-in SDK](COMMAND.md).

The [simulation lab](https://kestrel-autonomy.com/live/lab) runs the same WebAssembly core on the original engineering map.

| In the simulation lab | What the stack does |
| --- | --- |
| Drag a **GPS jammer**, **spoofer** or **radio jammer** onto the map | Receivers inside lose lock, get walked off, or stop hearing the swarm. Drones without GPS range to drones that have it; spoofs face the CUSUM test; auctions route around the silence. |
| Draw a **no-fly zone** mid-flight | Legs re-plan around it; the safety monitor holds the line if a drone is already close. |
| **Kill a drone** | The others notice its silence after 10 s and re-auction its unfinished lanes. |
| **Cut the C2 link**, **lose visual odometry** or **GPS everywhere** | Return-home and navigation-degraded logic in the behavior tree. |
| **Change the wind** | Drag-aided wind estimation follows it. |
| **Rewind** with the slider | The newest checkpoint before that time is restored, given only the actions made before it, and replayed forward the last few seconds: the same state a rebuild from the start would reach. New actions branch the run from there. |
| **Export** the session | A scenario file: `kestrel_swarm session.cfg --seed N` replays it bit for bit. |

Each drone is drawn twice: a dot where it really is, and a ring where its filter thinks it is, inside its 3-sigma ellipse. The two drift apart when navigation degrades, which is the whole point of the stack. Exact replay is a tested property (`LiveSession.AnExportedSessionReplaysBitForBit`). It needed one subtle fix: a command is stamped half a step after the next step starts, because a step's measurements are taken at the end of its interval, and a command stamped on that boundary was seen differently by the live run and the replay.

Checkpoints are plain C++ copies: `AgentSim` and `SwarmWorld` copy-construct into an independent run (filters through `NavFilter::clone()`, plug-in skills through `api::Skill::clone()`, and each behavior tree rebuilt for its copy with every node's progress carried over), and a copy stepped on flies exactly as the original would (`Simulation.ACopiedRunFliesOnExactlyAsTheOriginal`). The session keeps up to 16, thinning to every other one and doubling the spacing when full. A plug-in skill without `clone()` still flies; its session's rewinds replay from the start.

## Multi-drone search

`kestrel_swarm` flies several full stacks (vehicle, filters, integrity, mission) in lockstep. Survey rows become lanes, and each drone runs a simplified **consensus-based bundle algorithm** (Choi, Brunet & How, 2009):

- **Bidding.** Each drone adds the lane with the best marginal score, inserted at its best place in its flight path. The score is time-discounted, Σ R·λ^(finish time), which keeps marginal gains diminishing so the auction converges.
- **Time-consistent bids.** Bids use the *absolute* finish time and are re-scored every round. A lane changes hands only if the newcomer would really finish it sooner, by a 5 % margin. Two bugs found by the Monte Carlo runs led here: lanes ping-ponging between drones, and a drone sitting idle behind a stale, optimistic claim.
- **Consensus.** Each drone broadcasts its own claims once a second over a radio that drops 30 % of messages and has limited range. A drone is the only authority on its own claims, done flags only ever turn on, and losing a lane releases every lane bid after it.
- **Failure.** A drone silent for 10 s is presumed lost, and its unfinished lanes go back to auction.
- **Lanes in progress.** A drone halfway along a lane bids on the distance it has left, and nothing is inserted ahead of it. Before this fix (found by the electronic-warfare scenarios), a mid-lane drone scored the lane as if it had to start again, an idle drone outbid it, and the two traded the lane for five minutes.

**Cooperative localization.** Once a second, a drone without GPS ranges to neighbours within reach that do have GPS and are at least twice as certain. The range is fused as a measurement to the neighbour's *estimated* position, with the neighbour's uncertainty along the line of sight folded into the noise. Anchors must have GPS so that information only ever flows from GPS-aided estimates to denied ones. A first version let any more-certain neighbour act as an anchor: drone A helped B, then B "helped" A with A's own information, both became overconfident, and one diverged by over a kilometre.

Ranging to the same anchor every second repeats the anchor's error, so those ranges are not independent, and fusing each as if it were collapsed the drone's covariance along the line of sight. The filter now limits how much a range can reduce variance along that line. Even with unknown correlation, the variance can only fall to the uncertainty of one range measurement, including both range noise and the anchor's own error. A range that would add nothing more is not fused.

**Collision avoidance.** Drones broadcast position beacons five times a second. Each keeps the last beacon it heard from every neighbour and dead-reckons it forward, so one lost beacon does not make a neighbour vanish. It then picks the velocity closest to the one it wants that keeps a 12 m radius plus both drones' 3-sigma clear for six seconds, taking half the avoiding itself (reciprocal velocity obstacles). Two drones meeting head-on both swerved the same way until a pass-on-the-right tie-break went in. A drone landing on its pad does not give way, so the others take all of the avoiding, and each beacon says how soon its sender stops at the end of its leg. Before both fixes (found at 20 seeds), a drone trailing another home ran up behind it as it braked over its pad, and passed 11 m from it.

**In 3-D, and against intruders.** Each drone keeps out of a cylinder around every neighbour: 12 m across and 8 m above and below, each plus both 3-sigma. Vehicles at other altitudes leave each other alone, so a multirotor no longer swerves for a wing surveying 20 m above it, and `swarm_mixed`'s closest approach rose from 13.0 to 21.0 m. With drones that share the work, a climb or descent counts only in the sense both agree on: the higher one goes up. Descending costs extra, because the ground is below.

An `intruder` is a non-cooperative aircraft: no beacon, and it does not swerve. Each drone sees it only through its own detect-and-avoid sensor: relative position to 1 km with 3 m noise, placed through the drone's own navigation estimate. That feeds the drone's own track, the same Kalman filter as the ground vehicles. The drone takes all of the avoiding, by turning or climbing, and looks further ahead for a faster neighbour (12 s for one at 30 m/s). Two failures came first:

- Climbs were offset from the velocity the drone wanted, and the altitude hold kept pulling that back, so a "climb" held the drone about 3 m off its height.
- Against the noisy track, the cheapest escape flipped between up, down, left and right every quarter second, so the drone committed to none. The worst seed passed 1 m from the intruder (median 8 m). Straying from the last escape now costs, so an escape once begun is kept: 17.3 m on the worst seed. This holding applies only against neighbours that do not give way. Between drones that share the work it cut `swarm_mixed`'s closest approach to 10.4 m, because each choosing afresh from the same picture is what keeps their choices mirrored.

**Radar detect and avoid.** With `daa_sensor = radar` the intruder is seen only by a radar on each drone's nose, as on a small-UAS DAA panel radar: 110° either side and 15° up and down (`daa_fov`), 5 m range error and 0.5° and 1° angle errors, so the error across the line of sight grows with range (17 m at 2 km). Each look detects it with a Swerling 1 chance, Pd = Pfa^(1/(1+SNR)) with Pfa = 10⁻⁶ and SNR falling as range⁻⁴, scaled to 0.5 at `daa_range` (2 km). A multirotor yaws toward where it flies, so a drone that turns hard away can lose the intruder off its sector. Each look's covariance goes into the drone's track, and the intruder's altitude is weighted by each look's own error: with the fixed smoothing the ideal sensor uses, early looks at 2.5 km (40 m of altitude error) often put the intruder above the drone, it dived, and the safety monitor's terrain floor caught it.

`well_clear = 609.6 76.2` keeps the small-UAS well clear of ASTM F3442/F3442M-20 (2000 ft horizontally, 250 ft vertically, no time term) from the intruder, in place of the 12 m cylinder, looking 60 s ahead. A third number adds DO-365's modified tau. Time out of well clear is scored against the truth with DAIDALUS's definition (DO-365 Appendix C): horizontal distance within DMOD, or modified tau within TAUMOD, with the miss distance at closest approach within DMOD; and height within ZTHR. Against such a volume a drone never descends: 76 m is more than it flies above the ground. In `swarm_daa_radar` the radar first sees the aircraft 2.2 to 3 km out and the drones climb over it, never out of well clear on 20 seeds. With the ideal sensor's 1 km the same volume is lost for up to 16 s. In `swarm_daa_blind` it comes from behind: the radar never sees it and it passes within 1.4 m, where the all-round sensor turns the drone 38 m away.

**Graded alerts and guidance bands.** `daa_alerts` grades each tracked aircraft every 0.2 s, as RTCA DO-365 and NASA's DAIDALUS do. Three volumes, each no larger and looking no further ahead than the one before, give three levels, and the level is the highest whose volume the aircraft is in or will enter in time if both keep their velocities. `daa_alerts = do365` takes the published values:

| Level | Meaning | Horizontal | Vertical | Modified tau | Alerts this long before well clear is lost |
| --- | --- | --- | --- | --- | --- |
| Preventive | Watch it, and keep your height | 4000 ft | 700 ft | 35 s | 55 s |
| Corrective | Manoeuvre soon | 4000 ft | 450 ft | 35 s | 55 s |
| Warning | Manoeuvre now | 4000 ft | 450 ft | 35 s | 25 s |

DO-365 itself is sold, so these come from public reports that quote it: the volume from Narkawicz, Muñoz and Dutle, [Sensor Uncertainty Mitigation and Dynamic Well Clear Volumes in DAIDALUS](https://ntrs.nasa.gov/citations/20190033163) (DASC 2018), the times and the preventive band from [DOT/FAA/AM-21/17](https://rosap.ntl.bts.gov/view/dot/57235) (Table 1), and the windows an alert must fall in from [NASA/TM-2016-219366](https://ntrs.nasa.gov/citations/20170000678): corrective 20 to 75 s before the loss, warning 15 to 55 s. The code is written from those definitions; DAIDALUS itself is not used. ASTM F3442 publishes no alert times, so for a small drone give its volume with DO-365's times, as `swarm_daa_alerts` does.

Each change of a drone's highest level is an event (`alert_preventive`, `alert_corrective`, `alert_warning`, `alert_clear`). A level that falls is held for 4 s, so noise does not make it flicker, and a track whose velocity is still less certain than 10 m/s raises none. The event carries the **bands**: which headings, speeds and climb rates keep well clear, the drone's other two held. When every value of one leads to a corrective alert or worse, it gives those that regain well clear soonest, of those that stay out of a near mid-air collision (500 ft and 100 ft), or that pass furthest off if none does. The bands take each value as flown at once, as DAIDALUS's instantaneous bands do.

`swarm.json` gains `alert_time`, the seconds the drones spent at each level (a drone counts at its highest), and `encounters`: per drone and aircraft, the time and range of closest approach and how long before it each level first came, from the truth. A level never raised is `null`, or 0 if the aircraft was inside its volume all the same. `expect_preventive_lead_min`, `expect_corrective_lead_min` and `expect_warning_lead_min` check the shortest.

**The bands advise; they do not fly the drone.** Steering by them was tried against the avoidance above, which searches turns and climbs together, on 10 seeds of five encounters that keep the F3442 well clear. Mean seconds out of well clear:

| Encounter | Avoidance | Bands, to the nearest clear value | Bands, 40 % inside the clear band |
| --- | --- | --- | --- |
| Head-on, forward radar | 0.0 | 13.2 | 18.3 |
| Head-on, all-round 1 km sensor | 9.8 | 35.8 | 33.6 |
| Overtaken from 390 m behind, all-round 1 km sensor | 113.8 | 110.6 | 100.0 |
| Crossing, forward radar | 8.1 | 56.6 | 46.4 |
| Overtaken from far behind, all-round radar | 0.0 | 25.2 | 26.5 |

The one gain, overtaken from close behind, came with a closest pass of 17 m against 45 m, and in the first and last encounters the bands left lanes unflown on up to 5 of 10 seeds. The avoidance searches turns and climbs together, where a band holds two controls and moves the third. So the avoidance is unchanged and there is no key to steer by bands.

**Predicting the turn, and the lag.** In `track_vehicles` two seeds of 40 came within 5–6 m. One drone's goal moved as its vehicle's track did, it turned onto the other's path under 3 s from the closest approach, and both drones, judging every candidate velocity as if it could be flown at once, braked straight at each other: stopping looked as safe as swerving. With `avoid_predict`, a candidate is judged from where the drone will be once its 1 s steering lag has settled on it, so braking toward a neighbour no longer looks free, and each beacon gives the sender's velocity turned toward its guidance target, so a turn is seen before it is flown. Over 40 seeds the closest approach rose from 5.1 to 16.2 m in `track_vehicles`, from 10.8 to 18.8 m in `swarm_mixed` (whose worst seed lies beyond the first 20) and from 14.1 to 17.5 m in `swarm_dense`; `swarm_intruder` was unchanged (18.1 against 18.4 m), and custody and coverage times barely moved. The lag alone gave most of it (13.9, 15.2 and 15.8 m). It is on in `track_vehicles`, `track_vehicles_nearest` and `swarm_mixed`.

**Mixed fleets.** `airframes = tailsitter multirotor multirotor` gives each pad its own type. Each drone bids at the speed it flies lanes: wing speed for a VTOL or tail-sitter, cruise speed for a multirotor. A lane then goes to whoever finishes it sooner. When every drone bid at the multirotor's 10 m/s, the tail-sitter in `swarm_mixed` took 3 of 11 lanes and coverage took 293 s on all 20 seeds. Bidding at its 18 m/s, it takes 5 or 6 lanes and coverage takes 219–220 s (11 seeds) or 281–282 s (9 seeds). Every simulated wing in a fleet gets a separate survey height, including when all aircraft are the same type. A wing on the first pad adds 20 m to the planned altitude, one on the second adds 40 m, and so on. Multirotors and solo flights use the planned altitude.

| Scenario | What happens | Result (5 to 20 seeds) |
| --- | --- | --- |
| `swarm_contested` | GPS jammed over the east of the area, visual odometry lost after a minute | All 7 lanes done and every drone completes; worst navigation error 19.7 m, median 11 m |
| `swarm_contested_solo` | The same, cooperative localization off | 6 or 7 of 7 lanes; worst navigation error 19 to 43 m (median 25 m). Crossing the jammer's widest lane takes a drone's uncertainty to 22 to 28 m, either side of the 25 m limit: on 14 of 20 seeds a drone turns home (all three on 9), on the other 6 the jammed drone finishes with up to 35 m of error. A drone that turns home inside the jammer plans its way out by its 3-sigma uncertainty, as for a no-fly zone; with the old fixed 10 m margin, three seeds flew home back through it and reached 105 to 172 m. A drone on its way home gives its lanes up at once; while it kept bidding for more until it had landed, three seeds ended with 5 lanes and four took 500 s or more |
| `swarm_dense` | Six drones in a small area, crossing transits | Closest approach 14.1 m, median 19 m (avoidance off: median 9 m, under 0.5 m on 3 of 20 seeds). Coverage takes no longer; on one seed two drones hover 27 s while a third lands between their pads |
| `swarm_fifty` | Fifty drones over a square kilometre, three of them failing | Every lane flown by 160 to 179 s on seeds 1 to 8 and the other 47 home; closest approach 13.2 m |
| `swarm_intruder` | `swarm_search` without the failure, plus an aircraft at 30 m/s flying head-on up the lane a drone flies down, at its height | Closest pass 17.3 m, median 21 m; with avoidance off, under 1.2 m on every seed. Coverage takes no longer |
| `swarm_daa_radar` | The same aircraft from 5 km south, seen only by each drone's forward-looking radar; the drones keep the F3442 well clear | Never out of well clear on 20 seeds; closest pass 112 m, as the drones climb over it. Coverage 466 to 524 s against about 445 s |
| `swarm_daa_blind` | It appears 390 m behind a drone and overtakes it down its lane | The radar never sees it: 0.05 to 1.4 m on 20 seeds. An all-round sensor turns the drone away (38 m at worst) |
| `swarm_daa_alerts` | Two drones on 2.4 km lanes, an all-round 4 km radar, F3442 alert volumes at DO-365's times; three aircraft at 30 m/s | Head-on: corrective 67 to 72 s and warning 38 to 41 s before closest approach (70 and 40 by hand). Overtaking: 80 to 92 s and 52 to 56 s (85 and 55 by hand). 100 m overhead: preventive only, 44 to 55 s. With a forward-only radar the overtaking aircraft raises its first alert 0 to 2 s before it passes |

### Fresh packs

With `battery_swap = 60` a drone that comes home because its battery is low is not done. Its pack is changed on the pad, which takes that many seconds, and it takes off again as long as there are lanes left. It gives its lanes back to the auction when it turns home, and bids for new ones once it is up and hears the others. Each sortie is a new flight, with a full pack and new sensor biases. A drone that comes home for any other reason stays down. `swarm.json` counts the `sorties` of each drone.

### Formation flight

`mission_type = formation` flies the team along `formation_route` in a shape: `wedge`, `line`, `column` or `circle`, with `formation_spacing` between neighbours.

- **No leader.** Every drone carries the same reference point along the route and flies to its own place beside it. Five times a second it says how far its reference is and how far it is from its place. The drones pull their references together, and all of them slow down when somebody falls behind, so a slow drone is waited for, not left.
- **Corners.** The shape swings round over a stretch of road about each corner, long enough for the drone on the outside.
- **Losses.** A drone that is not heard for 3 s, or says it is leaving, is counted out. Everybody keeps the place of their number, and whoever's number is too high for the smaller team fills the gap. So one drone moves and the others stay where they are. A first version moved everyone up by one: two drones had to cross in front of the others, collision avoidance held them apart, and the team stood still for 40 s.

| Shape, 12 seeds each | Off their places, RMS | Closest two drones |
| --- | ---: | ---: |
| `wedge` | 1.2 m | 17.1 m |
| `line` | 1.6 m | 16.3 m |
| `column` | 1.1 m | — |
| `circle` | 4.5 m | 17.3 m |
| `wedge`, half of all messages lost | 1.2 m | — |
| `wedge`, 9 m/s wind | 1.2 m | — |

The figures are the drones' true places against each other, leaving out the 20 s after a loss. A circle is worse because every place on it moves when the number changes. Formations are for multirotors over open ground: there is no route planning round zones or buildings, and no change of shape on the way.

### Large fleets

`agents` goes up to 100 multirotors. Wings stay at eight, because each flies its survey at a height of its own.

- **Work for everyone.** `lane_length` cuts the survey rows into pieces, which are auctioned like whole rows.
- **Out of the way.** Past eight drones, launch pads stand in rows of ten, 30 m apart, and a drone with nothing left to do waits over its own pad. Hovering where they finished, idle drones once blocked the last four lanes of a 60-drone survey until the batteries ran low.
- **Speed.** Collision avoidance leaves out neighbours too far away to matter and stops weighing an escape once it cannot win. It picks the same escapes as before, about 19 times faster over a whole 60-drone flight.

| Fleet | Survey | All lanes flown after | Closest approach | Computing time for the flight |
| --- | --- | --- | --- | --- |
| 30 | 1 × 1 km, 105 pieces | 159 s | 17.7 m | 11 s |
| 60 | 1 × 1 km, 105 pieces | 152 s | 16.2 m | 20 s |
| 100 | 2 × 2 km, 328 pieces | 304 s | 10.5 m | 66 s |

One run each, on one thread of a desktop. On 1 × 1 km a survey of 105 pieces gains little past 30 drones: most of the time goes into flying out. The station plans up to 24 aircraft.

## Air traffic and UTM

`kestrel_utm` flies several operators' single-drone flights in one airspace with manned traffic, each with its whole stack, in lockstep on one clock. A scenario lists the flights in `utm_flights` (pad, survey rectangle, filed cruise height and take-off time) and the traffic in `adsb_traffic`.

- **Strategic deconfliction before take-off.** Each flight files its planned 4-D route: a climb at the pad, the mission's own waypoints at its cruise height timed at 90 % of cruise speed, and the descent home. The tube around it is 3σ of its planned navigation (GPS, or the mission's own `nav_sigma_max` if it is planned to lose GPS) plus the avoidance radius wide, and 3σ of the barometer plus 10 m tall. Manned traffic gets `utm_traffic_margin` (300 m, 45 m). The service takes flights first come, first served, as U-space and FAA UTM do. A flight that conflicts with an earlier approved one, or with the traffic, gets the smallest delay (30 s steps, up to 15 min) and, at that delay, the nearest clear cruise height (15 m layers between 20 and 120 m). The conflict test is BlueSky's state-based detection, run per pair of planned legs: horizontal intrusion while the distance is under the summed margins (a quadratic in time), vertical while the height difference is, and a conflict where both windows and the legs' common time overlap. Timing uncertainty is ±`utm_time_buffer` (30 s), checked in 5 s steps.
- **ADS-B In.** Traffic is replayed from an OpenSky-style CSV (`time, icao24, callsign, lat, lon, geoaltitude, velocity, heading, vertrate`, time on the scenario clock), interpolated, and converted to the shared north-east-down frame about `utm_origin`. Each drone hears every aircraft within 15 km at 1 Hz. A message is lost with probability `adsb_drop`, and its position has `adsb_sigma` of horizontal noise and altitude in 25 ft steps. Heard aircraft become avoidance neighbours that never give way, dead-reckoned from their last message and dropped after 10 s. The drones do not hear each other: they belong to different operators, so only the strategic plan keeps them apart.
- **Remote ID.** Every drone broadcasts ASTM F3411 fields at 1 Hz from its own estimate: serial-number UAS ID, operator ID and the operator's location (the pad), status, latitude and longitude, geodetic altitude, height above take-off, track, speed, vertical speed, and horizontal, vertical and speed accuracy categories from its covariance (95 %), all at the standard's encoded resolutions. The messages are written to `remote_id.csv`, with the estimate's true error as an extra column for checking.

```bash
./build/kestrel_utm scenarios/utm_corridor.cfg --seed 1 --out runs/utm/1   # utm.json, remote_id.csv
PYTHONPATH=tools python -m kestrel_tools.utm run utm_corridor --seed 1     # plan and expectations
```

| Scenario | What it shows | Result (20 seeds) |
| --- | --- | --- |
| `utm_corridor` | Three operators file surveys over overlapping ground at 40 m in the same minute. A synthetic medical helicopter crosses at 90 m and a light aircraft passes at 350 m. | The service moves all three to 25 m (clear of the helicopter by its 45 m margin) and delays the third, which shares the first one's route, by 30 s. Closest two flights come is 58 m, and closest to the helicopter 92 m; every flight completes. With `utm_deconflict = 0`, two flights come within 8.4 m and the helicopter within 60 m; two flights filed on the same route from pads 15 m apart come within 1.7–3.6 m (8 seeds), against 58 m with it. A lone flight filed into the helicopter's path at its height, with no deconfliction, passes 34–37 m from it with avoidance off and 60–78 m with it on (5 seeds): only its ADS-B In track tells it the helicopter is there. |

The traffic sample (`scenarios/traffic/mission_bay_adsb.csv`) is synthetic, written by `python -m kestrel_tools.utm sample`, so it carries no data licence.

## Electronic warfare

Jammers and spoofers are circles on the map with optional start and end times (`gps_jammers = 200 0 110@60-180`). Inside a GPS jammer the receiver loses lock, or [fades out by signal strength](#gps-jamming-by-signal-strength). Inside a spoofer its fix walks east from the moment it entered, and the CUSUM test against the GPS-free filter has to catch it. Inside a radio jammer a drone neither sends nor hears swarm messages, beacons or ranges.

The command link is attacked too: command injection, replay and a ground-station hijack against `kestrel_mavlink --autopilot`, which MAVLink 2 signing stops (see [MAVLink ground station](#ros-2-px4-and-foxglove)).

Jammers whose position is known (from intelligence, or an earlier sortie) are a cost layer for the planner: a metre inside one costs four metres outside (`jam_cost = 3`). A* routes transit legs around a jammer when the detour is cheaper, and line-of-sight shortcutting may not spend more metres inside it than the grid path did. Survey rows are flown as planned, jammer or not. In `ew_transit`, a jammer between home and the survey area costs the drone 37 s without GPS when it flies straight through (`ew_transit_unrouted`). The routed version loses GPS for 0 s and flies 6.5 s longer.

### GPS jamming by signal strength

By default GPS is perfect up to the edge of a jammer's circle and gone inside. With `gnss_jamming = 1` (it needs `gnss_pseudorange = 1`) the circle becomes a power ([`jamming.hpp`](../include/kestrel/jamming.hpp)):

- **The jammer** is as strong as it takes for a receiver at the edge of its circle, with nothing between, to lose a satellite 45° up. Its signal falls with the square of the distance, and the worst hill or building in the way costs a knife-edge loss. How the antenna happens to look at it adds 2 dB (1σ), which changes every 30 m of flight.
- **Each satellite** stands 40 to 46 dB-Hz over the noise, the higher the better. The receiver loses one below 28 dB-Hz and finds it again above 33. So the low ones go first, about one and a half times as far out as the circle.
- **The ranges** get as rough as those of a textbook receiver: 1.5 m at 44 dB-Hz, 10 m at 28. The speed that `gps_velocity = 1` reads gets rough in the same way. The receiver measures this, so the filter is told.
- **The drone notices** long before GPS is gone: `gps_jamming` in the events, when the noise is 3 dB over the usual.

| [`jammer_fades`](../scenarios/jammer_fades.cfg), 30 flights each | Circle | By strength |
| --- | --- | --- |
| Without a GPS fix, median | 74 s | 99 s |
| Worst error, median flight | 3.7 m | 7.1 m |
| Worst error of all | 6.1 m | 10.7 m |
| NEES (3 is ideal) | 3.0 | 3.3 |

Hills help. On a survey of the same place flown 25 m over the ground, a drone was without GPS for 245 s in flat country and for 120 s among hills 25 m high.

### Finding the jammer

With `gps_jammers_known = 0` nobody tells the drones where the jammers are. Each notes every 50 m how loud it hears the jamming, tells the others by radio, and works out for itself where it comes from. Loudness has no direction, and the power is not known either: along a straight line a jammer to the left sounds like one to the right. So a drone tries every place on a grid, asks of each how well some power would explain all that was heard, and names a place only when the others are ruled out (to within 100 m, 1σ) and its next look agrees. Hills and buildings muffle the jammer on some of the ways, and the drone reckons with those on its own map. Routes then go round the place as round a known jammer. `jammer_found` is in the events, and the place in `summary.json` or `swarm.json`.

| One jammer in a survey of 800 by 900 m, 12 flights each | Place named after | Off in the end, rms | Honest all the way |
| --- | --- | --- | --- |
| 1 drone | 366 s | 53 m | – |
| 2 drones | 91 s | 13 m | 100 % |
| **3 drones** | **86 s** | **10 m** | 99.7 % |
| 5 drones | 76 s | 11 m | 100 % |
| 3 drones, hills 25 m high | 91 s | 2 m | 100 % |
| The same, with an elevation map as wrong as a real one | 96 s | 10 m | 83 % |

"Honest" is the share of all looks over the whole flight in which the jammer was within three times the stated sigma of the named place. Among hills the finder was then flown once over 30 flights with other seeds and five other places that played no part in making it: 1,942 of 1,945 looks were honest, and in the end every drone was within 5 m.

Walls are steeper than hills: past a corner, a few metres decide between hearing the jammer and not. So in a town the finder keeps the heights every 5 m, not every 12.5 m, and reckons with both sides of a wall that it hears past. Over 32 made-up towns that played no part in making it, 98 % of 435 looks were honest, and in the end the place was 9 m off (rms, 21 m at worst). A drone that knows of no buildings puts the jammer some 140 m off there.

Three mistakes were found on the way, and each has a test now:

- A drone that thought of open country put a jammer among hills 98 m off and was sure of it to 20 m.
- A drone that left out its oldest readings when it had too many forgot the loud ones from near the jammer, and lost it on the way home.
- Among hills several places can explain what was heard so far. The finder followed only the best of a coarse look, and three drones held a place 392 m off to be right to 7 m, for minutes. In the end they were right, so scores taken at the end did not show it. Now it looks closely at ten places, weighs them against each other, and names one when two sure looks in a row agree.

**Limits.** One jammer that stands still on the ground: two at once, or one on a truck, do not fit one place, and the drones then say nothing or grow unsure. With a wrong elevation map they are too sure of themselves in one look of six, and may hold a wrong place for a while. The jammer is plain noise; there is no pulsed or sweeping one, and no antenna that turns its back on it. The figures are those of textbooks and of no real receiver. Without `gnss_pseudorange` the circle stays a circle, on the map of the live station too.

### Radio link budget

By default a radio link is a fixed range, a random drop and a yes-or-no jammer. With `link_budget = 1` every link (the C2 link to home, and swarm claims and beacons) is judged by its signal-to-noise ratio (SNR) instead:

- **Signal.** `link_tx_dbm` (20 dBm, 100 mW, antenna gains included) less log-distance path loss: free space to 1 m at `link_freq_mhz` (2400), then `link_exponent` (2.5) × 10 dB per decade. The ground station's mast antenna adds 10 dB to the C2 link.
- **Hills.** With `radio_terrain` too, the worst obstacle on the path costs a single knife-edge diffraction loss (ITU-R P.526): 6 dB for a path grazing the ground, more the deeper it cuts in, instead of losing the link outright.
- **Noise and jammers.** Thermal noise over 10 MHz with a 6 dB noise figure (−98 dBm). A radio jammer's circle becomes the distance at which it doubles the noise, falling off with the same exponent, so inside it a link at full range fails while a short or powerful one burns through. Jammers act at the receiver.
- **Packets.** A swarm message arrives when its SNR, with `link_fade_db` (3 dB) of log-normal fading drawn per packet, reaches 0 dB, and then survives `comm_drop`. Half the packets arrive at 1.3 km on the defaults, and `comm_range` is set to that distance for the relay planner (so a scenario with `link_budget` leaves it out).
- **Command and video.** The C2 link holds while its mean SNR reaches 0 dB. `video_mbps` adds a downlink that needs the SNR at which 40 % of the Shannon capacity of 10 MHz carries that rate (4.8 dB for 8 Mb/s), logged as `video_lost` and `video_restored`.

On 20 seeds each:

| Scenario | What happens |
| --- | --- |
| `link_terrain` (no budget) | The hill cuts the link at 47 s; home |
| `link_budget_terrain` | Video fades at 56.6 s, command at 61.8 s; home, both back on the way |
| `link_jammer` (100 mW, jammer of 600 m over the far rows) | Command and video lost 55–56 m from the jammer; home |
| `link_jammer_burnthrough` (2 W) | Burns through; survey completes |
| `swarm_link_budget` (10 mW mesh, half delivery at 522 m) | 51–52 % of messages arrive, every lane once, coverage 292–296 s (293 s in `swarm_ddil`) |



## Magnetic anomaly navigation

With `mag_nav=1` the simulator adds a 2 Hz scalar magnetometer reading in nanotesla (nT), independent of the compass heading update. Try the same seeded survey with and without it.

```sh
./build/kestrel_sim experiments/magnetic.cfg --out runs/mag --seeds 1-20
./build/kestrel_sim experiments/magnetic.cfg --out runs/no-mag --seeds 1-20 --set mag_nav=0
```

The example cuts GPS and VO together from 25 to 115 s. It uses a synthetic, high-gradient field and a slightly different sensor grid. The simulated sensor samples `mag_truth_grid` at the true location and adds `mag_bias_nt` (default 0) and white noise with standard deviation `mag_noise_nt` (default 2). Omit the truth grid to use the same field as the map. A separate random stream keeps other sensors reproducible.

For a local survey, supply a compensated, constant-height anomaly grid as one whitespace-separated `mag_grid` line. Use an odd square (3–257 samples per side), centred on NED (0,0), with rows running south to north and columns west to east. Set `mag_step` to equal spacing in metres and `mag_height` to height above the NED datum (default mission altitude). No main-field or aircraft interference compensation is performed here. A raw compass or total field is unsuitable.

Each filter independently interpolates its reference map at its own estimate. Its scalar update uses the two local horizontal derivatives, so a single observation constrains only the direction of the gradient. It needs a nearby starting estimate and changing gradients to constrain both axes. It skips out-of-map samples, altitude offsets above 5 m, horizontal uncertainty above half a cell, field changes smaller than one noise sigma per cell, unhealthy heading and configured magnetic disturbances. The usual innovation and sensor health gates apply. Inspect `mag_nav_tracking`, `mag_nav_lost`, `mag_nav_isolated` and `mag_nav_readmitted`.

This is a local simulation experiment. The model holds the field constant within the height band and omits temporal field variation. Interference, map errors and low gradients can degrade it. The example includes no measured flight data.

## Map-matching navigation

Visual odometry and terrain matching are relative: they slow drift down but never remove it. With `map_nav = 1`, a gimballed nadir camera (24 × 24 pixels, 60° field of view) gives absolute fixes while GPS is out. Its image is correlated (normalized cross-correlation) against a reference orthophoto over the filter's 3-sigma area, on a coarse grid and then a fine one. A match is refused when the image has no texture, the peak is weak, or another place fits almost as well.

The simulation does not hand the matcher an easy problem. The camera sees today's ground (new detail the map lacks, exposure changes, pixel noise, a degree of pointing error), turned by the filter's own heading error. The reference map is registered with an error of about a metre that varies slowly over hundreds of metres and is drawn afresh each run. Over independent positions the fixes are consistent (a unit test measures mean NEES 2.1 against an ideal 2.0). In flight, fixes a few seconds apart share the map's registration error, so they are weighted 2.2× lighter, and the scenarios hold consistency to the same lower bar as terrain matching.

With GPS jammed and visual odometry gone, `gps_vo_loss` drifts to 56 m and gives up the survey. `map_nav` finishes it with a worst error of 5.0 m at altitude. Below about 12 m the image covers too little ground to match, so the last of the descent is inertial and the landing is within 9.7 m. Over the lake in `map_nav_featureless` the matcher refuses every frame, and the filter coasts with honestly growing uncertainty until the far shore.

### Over a real place

`map_source = atlas:<site>` replaces the procedural texture with one of the ground station's seven [atlas sites](../dashboard/live/assets/atlas/README.md). The camera sees the site's USDA NAIP aerial photo (about 5 m per pixel) in grey. The reference map is the same photo with its registration error. The ground follows the site's USGS elevation grid, so the simulator and the station's map show the same ground. Local north/east metres map to photo pixels exactly as the station's `FieldSite` maps them; a unit test checks heights against it. Water never looks the same twice (waves, glint, boats), so inside the census water mask the camera sees a fresh, nearly uniform surface instead of the photo's. `python -m kestrel_tools.atlas` (run from `tools/`) decodes a site's WebP once into raw grey levels beside it. These files are git-ignored, and the scenario runner decodes on demand.

Real imagery is harder than the procedural texture. At 120 m (6 m ground pixels), a unit test over Mission Bay accepts 81 % of frames over textured land. It accepts none of 68 frames over water and none of 5 over uniform ground (photo contrast below the camera's own noise). It makes no false fix, and its NEES is 0.84 per axis. The procedural texture accepts 400 of 400 at the same height. On land, the refusals are bare fields and straight roads, where a frame fits equally well anywhere along the road. An accepted fix's uncertainty is 0.4 ground pixels when that exceeds 1.4 m, as measured on the photo.

`map_nav_mission_bay` flies a VTOL from Fiesta Island across the bay's east arm and surveys the far shore at 120 m. GPS is lost after 60 s and visual odometry after 120 s. Over 20 seeds, against the same flight on the procedural texture:

| Same flight, 20 seeds | Time with matches refused | Mean RMSE | Worst error | Landing | Ensemble NEES in bounds |
|---|---|---|---|---|---|
| Mission Bay aerial photo | 17–22 % | 4.9 m | 60 m | ≤ 10.5 m | 84 % |
| Procedural texture | 0–3 % | 2.2 m | 12 m | ≤ 10.8 m | 82 % |

The worst error comes on the way back. Crossing about 450 m of water in wing flight, the aircraft has only the IMU (the simulator has no airspeed sensor). The error grows to 60 m, the filter's uncertainty grows with it, and the first match on the island pulls the estimate back to a few metres. The pad is 200 m south-east of the atlas launch marker, because the marker's bare field is refused at every height. Landing on the marker, the last 90 s of the hover descent would be inertial and end 6–155 m off, though always inside the filter's 3σ.

### Anywhere on Earth

```bash
cd tools
python -m kestrel_tools.place zermatt 46.0207 7.7491           # a name, and the launch point
python -m kestrel_tools.place yosemite 37.7390 -119.5850
cd ..
./build/kestrel_sim scenarios/terrain_nav.cfg --set map_source=atlas:place-zermatt --set terrain_amplitude=0 --set terrain_follow=1 --out runs/zermatt
```

[`place.py`](../tools/kestrel_tools/place.py) builds 10 by 10 km of real ground round a launch point:

| | Where | Detail | Source |
| --- | --- | --- | --- |
| Hills | everywhere up to 80° of latitude | about 30 m, finer in some countries | [Terrain Tiles](https://registry.opendata.aws/terrain-tiles) |
| The drone's map | everywhere | 10 m per pixel | [Sentinel-2 cloudless 2016](https://s2maps.eu) by EOX, CC BY 4.0 |
| Water | everywhere up to 78° north; beyond, whatever lies at sea level | 30 m | [Global Surface Water](https://global-surface-water.appspot.com), source: EC JRC/Google |
| What the camera sees | contiguous United States | 0.6 m per pixel | NAIP |
| | elsewhere | as your picture has it | `--photo` and `--bounds` |

The camera's photo and the drone's map are different captures, as they would be in a real flight. At Yosemite they correlate by 0.77 and lie within one pixel of the map, 10 m, of each other. Zermatt takes a minute to build, and Yosemite five, because the photo service is slow. The place stays on your computer, and its `site.json` names the sources to credit.

Flown there: 12 flights of 2.5 km through the valley of Zermatt, by laser and hills alone after losing GPS and camera, all came home, 6.2 m off (rms, 41 m at worst). So did 4 of 2 km over Yosemite Valley [on camera pictures](SLAM.md#flying-on-camera-frames), without GPS from take-off, 6.7 m off (13 m at worst).

**Limits.** Water is where it stood for most of 1984 to 2021. Rivers narrower than 30 m are land. Trees and houses are flat, and cliffs are as steep as 30 m between two measurements allow. At a fixed height a drone flies into the mountains: use `terrain_follow = 1` or fly above them.

## Radar altimeter and false echoes

`radar_altimeter = 1` replaces the laser altimeter with an FMCW radar ([`fmcw.hpp`](../include/kestrel/fmcw.hpp)). It sweeps 100 MHz at 4.3 GHz, as aircraft's altimeters do, so its profile has 256 bins of 1.5 m. Forty points of ground inside a beam of 70 degrees echo in each look of eight chirps. They add up differently from chirp to chirp as the drone moves, which makes the echo flicker, and those at the edge of the beam are further away, which gives it a tail. The height is the near edge of the echo: within 0.5 m on average, and at worst 5 m off at 120 m.

`altimeter_spoofs` are the times when a repeater plays the chirps back late. The false echo moves away from the ground's at `altimeter_spoof_rate`, up to 80 m, and is about 7 dB stronger. `altimeter_check` weighs each echo's tail, flicker and strength with a logistic regression, and the altimeter takes the nearest echo that passes. On 3,000 simulated looks that the fit has not seen it is right 98 % of the time. It refuses 2 % of the ground's echoes and believes 1 % of false ones. A unit test fits it again and compares.

| Flown on 20 seeds | Worst error, median flight |
|---|---|
| `altimeter_spoof` | 21 m |
| The same without a repeater | 20 m |
| `altimeter_spoof_unchecked`: the strongest echo counts | 353 m |

The altimeter gives optical flow its scale and map matching the size of its picture, so a false height misleads those as well. While it believes no echo, the drone takes its height from the estimate and the map. The repeater is a model of the idea. It does not follow the drone, and a better one would imitate the tail and the flicker too.

## Terrain maps that are wrong

A drone that finds its way by the height of the ground needs a map of it, and real maps are wrong. By default the drone's map here is the ground itself. These keys give it a worse one, for everything on board that reads it: terrain matching, following the ground, routes, the camera's scale, where a sighting lies, and which lidar echoes are only the ground.

| Key | As in a free global map | What it does |
| --- | --- | --- |
| `terrain_map_error` | 2.4 m | Height error, 1σ |
| `terrain_map_length` | 150 m, the default | How far that error stays much the same |
| `terrain_map_cell` | 30 m | Distance between its posts, with a smooth curve through them |
| `terrain_map_shift` | 2.8 m | The whole map lies this far off, 1σ per axis |

The figures are what Copernicus [states for GLO-30](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM), 4 m in height and 6 m sideways at 90 %. Over forest, buildings and steep slopes such maps are worse. The length is an assumption: [short-range errors](https://xdem.readthedocs.io/en/stable/advanced_examples/plot_variogram_estimation_modelling.html) are alike over some 20 to 200 m. The map is right at the launch point, where the drone stood on it. Each flight has its own errors.

| `terrain_nav`, without GPS or camera, 60 flights | Finish | Worst error, median flight | Mean NEES (3 is ideal) |
| --- | --- | --- | --- |
| An exact map | 60 | 17 m | 3.0 |
| The rough map, and nobody told the drone | 57, and 3 crash | **458 m**, while it is sure to 17 m | over 100,000 |
| The rough map, and it knows how rough | 58, and 2 turn home | 41 m | 2.6 |
| The same with the lidar fan (`terrain_nav_rough_map`) | 60 | 31 m | 2.5 |
| A map 6 m off and shifted by 5 m, and it knows (40 flights) | None: all turn home | 42 m | 2.9 |

**Learning the map's error.** A map that is 3 m too high here is 3 m too high 50 m further on as well. Reading it again and again does not average that out, and a filter that takes each height for a new one is led away. So the filter carries the map's error under the drone as one more state, for every filter variant. The heights teach it, and what then fixes the position is the shape of the ground and not how high the map has it. The particles that find a lost drone each learn it too. What the filter cannot learn is stated as noise that repeats: the shift, what lies between the posts, and how much the error differs where the drone may really be, or where a lidar beam lands.

To see what trusting the map does, give the errors to the ground truth alone: `sensor_mismatch = 1` with `truth_terrain_map_error` and so on.

**The others.** Following the ground is as good as before, since the altimeter guards the height. `camera_flight` takes its scale from the height above the map: its error grows from 2.5 to 3.5 m RMS over 8 flights, and its NEES stays at 3.1.

**Limits.** With errors that change within 50 m, 3 of 40 flights were surer than they should be; from 75 m on none was. The errors are the same over forest and field, and have nothing to do with the slope. Not together with `gnss_tight`.

## Radar velocity in the dark

A camera needs light and something to look at. `radar_velocity = 1` adds a small 4D radar ([`rio.hpp`](../include/kestrel/rio.hpp)), which needs neither. Ten times a second it returns up to 40 points of the ground, walls and roof around it, each with a direction and a Doppler shift. A point that stands still shows how fast the drone moves toward it, and three of them in different directions give the whole velocity.

The radar looks 45° below the nose, 120° wide and high. A point's speed is off by 0.1 m/s and its direction by 2° (1σ), one point in ten is false, and the radar is mounted half a degree crooked (1σ per axis). RANSAC leaves the false points out.

Two errors do not average out, and the filter would be too sure of itself without them:

- **Noisy directions make the drone seem slow,** by a percent at 40 m, on every scan. The fit takes that bias out. Before it did, the survey's error was 3.3 m RMS and its NEES 5.5; now they are 2.0 m and 2.9 (3 is ideal).
- **A crooked mount turns the velocity** to the same side all flight. The noise states that across the direction of flight, over a minute, about one leg of a survey. The speed itself stays exact.

| Flights that pass without GPS or light | On the IMU | With the radar | Worst error with it |
| --- | --- | --- | --- |
| `dark_tunnel` | 0 of 10 | 60 of 60 | 5.0 m |
| `env_warehouse`, `light = 0` | 0 of 10 | 10 of 10 | 4.2 m |
| `env_parking_garage`, `light = 0` | 0 of 10 | 10 of 10 | 4.0 m |

In the open it carries `radar_survey` home from 40 m. Echoes weaken with the fourth power of the distance and are of no use past `radar_range`, so above about 50 m the drone hears too few to use.

## Lidar odometry

`lidar_odometry = 1` finds the velocity from a spinning lidar ([`lidar_odometry.hpp`](../include/kestrel/lidar_odometry.hpp)), also without light. Five times a second it lays the turn it has just made over the last few seconds of them. The echoes of those lie in cells of 2 m, and of 6 m for walls far away, and a cell whose echoes are flat is a plane. The path that brings the new echoes back onto the planes is the way the drone has come. The idea is that of FAST-LIO2 and VoxelMap; no code of either is used.

The lidar turns 180 columns of 13 beams, or what `lidar_columns` and `lidar_rings` say, out to `lidar_range`, 0.1 m off (1σ) and mounted 0.2° crooked (1σ per axis). It is the lidar that [maps what the survey lacks](#mapping-what-the-survey-lacks), which turns 60 columns when it only does that. A denser one is not that much more exact, because neighbouring echoes share the errors of the mount, of the planes and of the tilt within a turn. So echoes beyond 2,340 a turn do not count as knowledge of their own. With 32 beams and 512 columns the filter is then as honest as with 13: over 40 flights of each course below its mean NEES is 2.2 to 2.9, and 12.7 in the worst flight, against 12.8.

**It says when it cannot tell.** Along a bare tunnel nothing changes as the drone flies, and the noise of the walls even seems to say that it stands still. So a direction counts as seen only if the planes facing it show three times what their noise would. In any other direction the filter is told nothing, and `lidar_plain` in the events says so.

| Without GPS or light, 40 flights each | Lidar | Radar | Both |
| --- | --- | --- | --- |
| `dark_garage`: pillars every 30 m | 40 of 40, worst 6.8 m | 40 of 40, 4.4 m | 40 of 40, **4.0 m** |
| `dark_warehouse`: bare shelves 60 m long | 40 of 40, worst 19 m | 40 of 40, 4.4 m | 40 of 40, **3.8 m** |
| `dark_tunnel`: 180 m with nothing in it | 40 of 40, worst 24 m | 60 of 60, 5.0 m | 40 of 40, **3.6 m** |

On its own the lidar keeps the drone off the walls, but along bare shelves or a tunnel only the IMU measures how far it has come. The filter knows that: its mean NEES is 1.9 to 2.7 (3 is ideal). The radar measures just that direction, so the two belong together.

Four mistakes made it sure of a wrong speed until they were found, and each has a test now:

- The first wall after a blind stretch sets right all that went wrong on the way. That is not how far the drone flew in that turn, so a path only counts if both of its ends were seen.
- Echoes from the side of a shelf were laid on its front as the drone passed the corner, and seemed to hold it back. An echo now has to face the same way as the plane.
- A drone that brakes tips over within a turn. The lidar therefore only corrects the path that the drone thinks it has come, and the IMU says how that went.
- With 16,000 echoes a turn it claimed to be up to four times more exact than it was. In one of five flights through [`lidar_hall`](../scenarios/lidar_hall.cfg) the filter then trusted its own wrong speed over the lidar, and flew into a wall. The [scoreboard](SCOREBOARD.md) found this one.

**Limits.** From high up it sees too little: over the unmapped buildings at 40 m it changes nothing, for better or worse. It uses planes only, not edges or trees. It does not know a place again, so it drifts, slowly, and it is not matched with the map of the buildings.

## Ship launch and recovery

With `ship = 1` the vehicle launches from a ship steaming at `ship_speed` and comes back to its deck. The deck heaves, rolls and pitches as a sum of 24 waves across a 6 to 14 s band, so quiet spells come and go irregularly. The ship broadcasts its deck state over the data link (dead-reckoned when the link is down), and "home" is the landing spot on the moving deck.

1. **Return.** Fly to the deck, matching the ship's speed on arrival, and hold 10 m above the landing spot.
2. **Wait for a quiet deck.** An autoregressive model per motion (roll, pitch, heave rate), fitted to the last two minutes of broadcasts, predicts the next 7 s. The descent starts only when the whole of it fits in a predicted quiet spell: roll under 5°, pitch under 2.5°, heave rate under 1 m/s. Over 100 simulated minutes in sea state 4, 76 % of predicted spells were really quiet, and none was off by more than half a limit. It found 91 % of the real ones.
3. **Descend relative to the deck**, so touchdown speed does not depend on the waves.
4. **Wave off** and climb back to the hold if the deck is predicted to exceed a limit by half again on the way down.

Near the ship, ship-relative beacons fix the vehicle's position without GPS. After a long dead-reckoned leg, each fix may shrink the uncertainty at most fourfold. Pulling the estimate 40 m in one linearised step had corrupted the attitude correction riding on it.

### Precision landing

With `landing_target = irlock` (or `apriltag`) a downward camera looks for a marker on the landing spot, the pad or the deck. It sees it inside a cone of `target_fov` and within `target_range`, in `target_detect` of its frames at `target_rate`, and reports it `target_latency` later. The bearing carries `target_noise` of noise per axis. An IR-LOCK beacon gives a bearing only, scaled to a position by the laser altimeter. An AprilTag also gives its distance, with the same relative noise, so its position error grows with distance. A multirotor's camera is in its belly; a tail-sitter's is in its tail, which points down in hover.

The sighting is turned into the world by the estimated attitude. A Kalman filter per horizontal axis tracks the spot's offset from the vehicle and the spot's velocity, driven by the vehicle's estimated velocity, as PX4's `landing_target_estimator` does. A late sighting is compared with the offset wound back over its latency. While the filter has had a fix in the last second, the deck hold and the descent steer onto the vehicle's position plus that offset, and the spot's velocity is fed forward. Between 10 Hz mission ticks, the controller carries the spot forward along that velocity. On a pad, the tracked velocity is the vehicle's own velocity error seen from outside, so feeding it forward cancels the drift that visual-odometry bias would cause. When the marker is lost, guidance falls back to the deck broadcast or the estimated home. The deck broadcast still decides when to descend.

Results over 20 seeds. On a deck in sea state 5 with an 8 m/s gusty wind, touchdown is 0.006 m from the spot (median), 0.016 m at worst. With the deck broadcast and GPS only, it is 0.23 m and 0.68 m. Part of that baseline error is the 10 Hz tick lag on a deck moving at 5 m/s; only the precision path compensates for it, because changing the old path would change existing replays. With GPS jammed from 40 s to the end of a pad mission, the AprilTag lands within 0.012 m (median), 0.022 m at worst, against 3.3 m and 9.9 m on visual odometry alone. A poorer camera degrades gracefully. On the deck, a camera that finds the marker in 30 % of frames, with 1° noise, 0.15 s latency and a 40° cone, lands within 0.06 m (mean) and 0.15 m at worst over 10 seeds. A camera that only sees 10 m out misses the pad when the drift is larger than its footprint, and falls back: 2 of 10 seeds landed 5.6 and 8.9 m off.

In sea state 5 the quiet-deck window cuts the deck tilt at touchdown from 8.4° to 4.4° at the 90th percentile, and from 12.2° to 5.6° at worst, over 20 seeds. With GPS and visual odometry both lost at sea, a multirotor turns back on degraded navigation, finds the deck by its beacons and lands within 0.6 m of the spot on every seed.

## Plug-in skills

[`autonomy_api.hpp`](../include/kestrel/autonomy_api.hpp) is a versioned interface for mission behaviour written by someone else. A skill sees only what the vehicle estimates about itself (position, velocity, uncertainty, battery). It can only ask for motion: go to a point (optionally with the target's velocity fed forward), hold, or say it is done. Requests pass through the same layers as Kestrel's own survey. The behavior tree's contingency branches sit above it: emergency landing, and return home on geofence, lost link, battery, navigation or safety-monitor grounds. The runtime safety monitor sits below it. A malformed request (not finite, or below ground) is refused and the vehicle holds. Plug-ins register a factory by name and API version. A scenario picks one with `skill = <name>` and passes it `skill_args`.

| Skill | What it does |
| --- | --- |
| `orbit` | An ISR loiter around a point for a set time |
| `expanding_square` | The IAMSAR expanding-square search around a datum that drifts with the surface current |
| `deliver` | Flies a slung load to a point, holds it there until it hangs still and drops it (`north east hover_height`); a skill asks for the drop with `Request::release` and sees the load's offset from the cable-angle sensor |
| `rogue` | Deliberately bad: flies straight at a point and refuses the planner's routing |

A skill can also be a shared library, loaded with `kestrel_sim --plugin FILE` without rebuilding Kestrel: see [`examples/figure_eight.cpp`](../examples/figure_eight.cpp) and [how to write one](COMMAND.md#extend-the-simulator).

`skill_rogue` aims the bad skill through a no-fly zone. The safety monitor, which knows nothing about skills, holds the vehicle at the edge. After 15 s the tree takes the mission away and flies home around the zone. `skill_rogue_fence` aims it past the fence, and the tree's geofence rule turns it home first. `sea_search` uses `expanding_square` from a ship to find six people drifting at 0.4 m/s in sea clutter. The tracker carries its tracks along with the current.

## Buildings

`buildings` puts solid blocks with flat roofs and upright walls into the world. Each is an outline of 3 to 512 corners with a base and a top, so a bridge deck can be raised off the ground and a tower can stand on a podium. The station fills it with the surveyed buildings of [KestrelBeam](../dashboard/live/assets/beam/README.md) for flights over Mission Bay and downtown San Diego.

- **Flight.** Flying into a wall or roof ends the flight as a crash. Routes are planned in 3-D among them (below), and the safety monitor brakes or turns away before half of `building_clearance` plus 3σ from one.
- **Routes.** Each leg is searched with A* on a grid of 4 m cells and 5 m heights over the surveyed ground and roofs, where a metre of climb costs as much as two of level flight. So a quad goes round a tower, down a street, or over a long low block, whichever is shorter. The result is cut to straight legs, and each is measured against the real walls. The margin is `building_clearance` (8 m) plus 3σ of position uncertainty. When GPS is lost and that grows, the route is planned again, wider or higher. A survey point inside a building is flown above its roof. Wings hold their height, with room for their turns, and skip a lane end they cannot reach.
- **Limits of the routes.** The surveyed buildings are the simulated world's own, with no survey error. What is missing from the survey has to be [found in flight](#mapping-what-the-survey-lacks). A route passes over a bridge and not under it. Teammates and other aircraft are avoided separately, on the level.
- **Sensors.** The laser altimeter and the lidar fan see roofs and walls. The search camera does not see a person behind a building, and no one is placed inside one.
- **Radio.** With `radio_terrain`, a building between two antennas counts as ground. An `antennas` entry on a roof sees over it.

## Mapping what the survey lacks

A survey is out of date the day a crane goes up. `scene_boxes` puts obstacles into the world that nothing on board has been told about, and without help the drone flies into the first one. `onboard_map = 1` gives it a spinning lidar and a map of its own.

- **The lidar** turns five times a second, with 60 columns of 13 beams from 30° below the level to 30° above, out to `lidar_range`. Each turn starts at a different angle, so the gaps fill in.
- **The map** is an occupancy grid of 2 m cells, kept where the drone believes itself to be. Two turns with an echo fill a cell, and beams that pass through it later empty it again, so something that has gone, or was mapped before the position drifted, is forgotten. The ground and the surveyed buildings are left out.
- **What it is for.** The occupied cells become blocks beside the surveyed buildings, for the same route planner and the same safety monitor. When a new block comes too close to the route, the route is planned again from where the drone is. A space nobody has looked into counts as free, so the drone flies on and finds the far side of a building when it gets there.
- **Speed.** It flies no faster than it can stop within what the lidar sees: 10 m/s is fine with 40 m, but with 20 m it slows to about 5.

| `unmapped_buildings`, flown with | Flights | Outcome | Closest to a building |
| --- | --- | --- | --- |
| No onboard map | 6 | Every one crashes | |
| As it is: 10 m/s, 40 m lidar | 20 | All complete | 6.5 m |
| GPS jammed from 60 to 280 s | 10 | All complete | 10.7 m |
| Cruise speed set to 15 m/s | 10 | All complete | 6.3 m |
| 20 m lidar | 6 | All complete | 8.5 m |
| 9 m/s wind | 10 | All complete | 6.5 m |
| [Realistic IMU](#realistic-imu-errors), noise scale 16, GPS jammed | 10 | All complete | 11.4 m |

It also surveys a town of 30 buildings, 20 to 60 m tall on a 65 m grid, of which it knows none: 12 of 12 flights complete, half of them with GPS jammed, and none comes closer than 8.1 m.

**Limits.** Multirotors only: a wing cannot stop for what it has just seen, and turning away in time failed in 2 of 6 trials. Obstacles stand still, and there is no rain or dust to give false echoes. The planner flies over a mapped overhang and not under it. Without [`lidar_odometry`](#lidar-odometry) the lidar does not correct the estimate, so with GPS gone the map drifts with it. A flight takes about five times as long to simulate.

`buildings_surveyed = 0` takes the scenario's `buildings` off the drone's map, so that a whole district has to be found this way. [KestrelNav](COMMAND.md#fly-san-diego-without-gps) flies through downtown San Diego like that.

## Following the ground

With `terrain_follow = 1`, `altitude` and every waypoint's height are above the ground below the aircraft, not above the launch point. A survey over hills then keeps its camera footprint and its clearance.

The drone follows a surface that lies on the mapped ground and is never steeper than it can climb: 31° for rotors, which slow down where it is steep, and half a wing's climb at its cruise speed. So it starts up before a cliff, comes down after it, and passes over a narrow gorge instead of diving in. It is never planned below its height above ground. Routes, buildings, return, landing, live control and swarms work as before, because everything the mission plans is converted to and from this surface in one place.

In `terrain_follow`, a survey at 40 m over hills up to about 45 m tall, the drone stays 38 to 52 m above the ground, 41 m on average, with no safety interventions. Flying the same survey 40 m above the launch point, it comes within 4 m of the hilltops.

- A ground station's mission in a terrain-relative frame (MAVLink frames 10 and 11) is flown this way. Heights above home and above the terrain cannot be mixed in one mission, or swapped in the air.
- In the station, tick **Follow the ground** in a plan that uses real elevations.
- A wing keeps its speed, so it follows gentle slopes only. A tail-sitter at 25 m/s over 20 m hills averages 69 m for a planned 60 m, and far more over mountains.
- Slowing down takes longer. The return reserve counts that; the station's time estimate does not. A minimum-snap trajectory (`trajectory = minsnap`) does not slow down and is refused.
- The ground comes from the map, not from the laser altimeter, which only guards the minimum height. The map is exact unless [`terrain_map_error`](#terrain-maps-that-are-wrong) says otherwise.
- The search camera now places people on the mapped ground, with or without following.

## Corners at speed

With `trajectory = waypoints` a multirotor flies at the next waypoint and slows to about 2 m/s before each one, however gentle the bend. It turns 4 m early and then flies straight at the next waypoint, so it starts every leg off its line. That is how fleets, VTOLs and the other kinds of mission fly. One multirotor on a survey does better since December 2026, with `trajectory = flythrough` as its default. It steers onto the line of the leg, and it passes the corner at the speed the turn allows within 4 m/s², which is the cruise speed when the route goes straight on.

Means over seeds 1 to 20, from the true position; the constants were chosen on seeds 101 to 108. "Path error" is the distance to the nearest planned leg. On today's rotor model, `nominal` flies its lanes 0.28 m RMS off instead of 0.59 m, and `dryden_wind` 0.43 m instead of 2.64 m (worst 2.1 m instead of 24 m).

| Route | Time, `waypoints` | Time, `flythrough` | Path error RMS, `waypoints` | RMS, `flythrough` | Worst, `waypoints` | Worst, `flythrough` | Battery, `waypoints` | Battery, `flythrough` |
|---|---|---|---|---|---|---|---|---|
| `nominal` | 248.6 s | 249.6 s | 0.44 m | 0.31 m | 1.62 m | 1.25 m | 35.6 % | 35.7 % |
| `high_wind` | 248.6 s | 249.6 s | 0.44 m | 0.31 m | 1.64 m | 1.26 m | 35.6 % | 35.7 % |
| `dryden_wind` | 249.7 s | 250.4 s | 0.56 m | 0.31 m | 1.57 m | 1.22 m | 35.7 % | 35.8 % |
| `nominal` with `rotor_model` | 249.6 s | 250.6 s | 0.55 m | 0.30 m | 1.61 m | 1.21 m | 35.7 % | 35.8 % |
| Short legs, corners of 45 to 135° | 98.8 s | 99.3 s | 0.61 m | 0.32 m | 1.51 m | 1.12 m | 11.9 % | 12.0 % |
| `corridor_survey`, bends of 10 to 30° | 83.9 s | 67.3 s | 0.37 m | 0.34 m | 1.12 m | 1.11 m | 11.0 % | 9.7 % |
| Legs of 8 m round two bends | 72.4 s | 32.4 s | 0.45 m | 0.55 m | 1.08 m | 1.13 m | 7.8 % | 4.5 % |
| `terrain_follow` | 341.0 s | 346.7 s | 0.75 m | 0.35 m | 1.92 m | 1.47 m | 43.2 % | 43.7 % |

`minsnap_survey` takes 354.6 s with 0.33 m RMS and 0.92 m at worst, so it still has the smallest worst case. Peak acceleration is the same for `waypoints` and `flythrough`, at the 4 m/s² limit.

The live station hands a single drone its lanes by auction and ignores the `waypoints` key, so only the survey can be flown there. It takes 273.4 s with `flythrough` and 273.6 s without (seeds 1 to 20).

Where it is worse: routes with sharp corners take 0.3 to 0.5 % longer, 1.7 % over steep ground, and use about 0.1 % more of the battery (0.5 % over steep ground). Round a tight curve of short legs it swings up to 1.1 m wide of the line. It does not save time at sharp corners: with 4 m/s² to brake, turn and speed up again, `waypoints` is already close to the fastest that stays near the corner.

**A predictive controller was tried and not adopted.** A linear model-predictive controller (a point mass with the 0.29 s lag, a 2.5 s horizon that sees past the corner, speed and acceleration limits, 40 fixed iterations of its own solver) flew the same routes. Set to a similar path error (0.32 to 0.34 m) it was 0.4 % faster than `flythrough` on the surveys, 1.8 % on the short legs and 2.5 % in the corridor. Set to cut corners more it was 1.0 %, 4.8 % and 3.6 % faster, with a path error of 0.34 to 0.40 m. Nearly all of the gain over `waypoints` came from following the line and from the corner speeds, which `flythrough` has without a solver. The rest did not justify about 200 more lines and some 33 µs more per control step.

## Patchy radio

Real links are late, lossy, rate-limited and short-ranged. `comm_latency` delays every message by its value ±25 % (so messages arrive out of order). `comm_bandwidth` caps each drone at that many messages a second, spent on its own lane claims first, then position beacons (slowed to 2 Hz), then relays. `comm_relay` makes each drone pass on the newest claims it has heard from each teammate, once.

**Hills block the radio.** With `radio_terrain`, a link also needs line of sight over the terrain, with the ground kept out of 60 % of the first Fresnel zone at 2.4 GHz (about 5 m at the middle of a 1 km link). That applies to the C2 link from an antenna on a 2 m mast at home, and to beacons, claims and cooperative ranging between drones. In `link_terrain` the usual 40 m survey over 20 m hills drops behind a hill within the first minute on all 20 seeds; the lost-link rule sends it home and the link returns on the way. At 60 m it still does; `link_terrain_high` flies at 80 m and finishes on all 20.

- **Stale claims.** Each set of claims carries the time it was sent, and an older copy arriving late, or through a relay, is ignored. Its done flags still count, because they only ever turn on.
- **Beacons.** Each beacon is dead-reckoned from when it was sent, and its position uncertainty grows with its age, so avoidance gives an old beacon more room.

In `swarm_ddil` the three drones cover every lane with none flown twice on all 20 seeds. Latency costs separation: the closest approach drops to 11.2 m on the worst seed (29 m typical), against 14.1 m with the same radio and no delay. It was 9.5 m before old beacons got more room. That margin is the one change on the default radio; with no delay, budget or relay, the messages and the auction are unchanged.

**Relay hold.** Passing claims on only helps when a drone is in between, and in `swarm_ddil` none is. The auction sends two drones west and one east, and the radio splits them at about 147 s. Each side presumes the other lost after 10 s and re-auctions its lanes; the sides agree again when they meet, so neither coverage nor lanes flown twice depend on radio range. The split does cost something when the lone drone fails out of range. Nobody heard which lanes it finished after the split, so the others fly them again. In `swarm_ddil_relay_off` it fails at 250 s, 2 lanes are flown twice on every seed, and coverage takes 397 s.

With `relay_hold = 1`, every drone's claims also carry the waypoints it has left to fly. From those routes, each teammate's last beacon and the speed it flies, a drone predicts where everyone will be over the next minute. A teammate gets a relay when it is predicted to end up beyond 0.9 × range of everyone else, or when its claims and beacons have both been silent for 5 s:

- **Who goes.** Of the multirotors that still hear each other, the one nearest the hold point, once it has finished any lane in progress. A drone that is itself being relayed for, is holding as a relay, or is on its way home, never goes. A first version sent the drone holding the fewest lanes, but those counts shift as soon as the silent drone's lanes are re-auctioned, and two drones flew out.
- **When it sets out.** Once it would reach the hold point only just before the predicted split, with 10 s to spare: it has to speed up, and the far drone moves on.
- **Where it holds.** On the line from the nearest teammate toward where the far drone is predicted to be: midway, or if they will be too far apart for that, as far out as that teammate stays within 0.8 × range. The hold point moves as the predictions do, and after a split it follows the far drone's route, not just its last beacon. A drone that has gone silent without a predicted split is looked for where its route says it is.
- **When it stands down.** When the far drone is predicted to stay within 0.8 × range of the others without the relay, or after 10 s in place without hearing it (it has failed, not drifted). It does not go back for that drone until it hears from it again; before that rule, it went straight back out, again and again until its 90 s limit.
- **Its own lanes** are given up while it holds, so a teammate free to fly them takes them; it bids again when it stands down.
- **It announces itself.** Its claims say who it is holding for, and, once it stands down, whom it gave up and the newest beacon it had from them. A drone that hears either does not fly out for that teammate unless it has a newer beacon from it. Before this, in `swarm_ddil_relay` a second drone with no lanes left flew out for about 18 s after the first relay had given the failed drone up; now one drone relays on every seed.

In `swarm_ddil_relay` the relay hears the east drone finish its lanes, so when it fails only its unfinished lane is flown again: no lane flown twice on any of 20 seeds, and coverage at 369 s instead of 397 s. Reacting to 5 s of silence, the relay set out at the split (147 s), and on every seed checked 4 presumed-lost events came before it was in place. Planned, it sets out at about 82 s, and nobody is presumed lost before the failure on 8 of 20 seeds (at most 2 events on the rest). Coverage pays 13 s for that (356 s reacting), because the relay leaves its lanes a minute earlier.

Three tries failed first. Counting a relay holding exactly 0.8 × range from its teammate as about to split off, other drones flew out to relay for the relay. Leaving the would-be relay's own route out of the prediction sent it out 80 s early, with coverage at 468 s. And a holding relay kept bidding for its lanes as if it could fly them at once, so nobody took them until it stood down: 424 s. Without the failure, `swarm_ddil` with relays takes 293 to 297 s, with no lane flown twice and closest approach 11.5 m.

## Finding failures

Twenty seeds per scenario show that a flight works on average. They do not show where it breaks. `kestrel_study falsify` searches a scenario's operating envelope for the flights that break its own `expect_*` lines.

- **The envelope.** You state the keys that may vary, as templates whose `{lo:hi}` placeholders are sampled. `{+lo:hi}` adds to the previous placeholder, so windows stay ordered.
- **The search.** Each flight is scored by its smallest margin on any check, as a share of the limit (negative is a failure). The cross-entropy method steers the samples toward the least robust flights.
- **The output.** Each failure found is written out as a scenario file that reproduces it, ready to become a regression test. The exit status is 1 when a failure was found.

```bash
./build/kestrel_study falsify gps_denied_survey \
    --vary "wind_speed={0:12}" --vary "wind_from={0:360}" --vary "wind_gust={0:2}" \
    --vary "vo_bias_sigma={0.05:0.3}" --vary "vo_scale_sigma={0:0.05}" --seeds 1,2
```

Every flight runs in the same process and is scored in memory, so nothing is written per flight. The scenario is a name in `scenarios/` (or in the folder `--scenarios` gives) or a `.cfg` path; `--set key=value` changes it for the whole study. `--log FILE` saves every flight of the search as JSON. `kestrel_study fly` flies a list of flights from standard input the same way and prints their scores; the fault combinations and the investigator below use it. What the first searches found (96 flights each):

| Scenario | Envelope searched | Least robust flight |
| --- | --- | --- |
| `gps_denied_survey` | Wind 0–12 m/s from any direction, gusts 0–2 m/s, VO bias 0.05–0.3 m/s, VO scale error 0–5 % | Holds: worst drift 9.9 m against the 15 m limit, with a strong VO bias and scale error |
| `geofence` | The same wind, cruise speed 6–16 m/s | Holds, but only just: about 15 m inside the fence, the tree's buffer, at the slowest cruise speeds |
| `link_loss` | Wind, and a link loss starting anywhere from 30 to 400 s | "Fails" when the link drops after the survey is done. The vehicle is already flying home, so it is right not to log a lost-link return. The scenario's expectations assume a loss mid-survey, and the search found that unstated assumption. |

### Combinations of faults

`falsify` searches the keys you name. `kestrel_tools.combos` picks the faults itself, to try combinations nobody thought of: GPS outage, glitch and slow spoof, camera loss, link loss, stuck gyro, frozen or biased barometer, magnetic disturbance, motor failure, cold or part-charged battery, strong and changing wind.

- **What it flies.** Every fault alone, then every pair, and with `--order 3` every triple. The first seed flies each fault in the middle of its range; each further seed draws its own strengths. A fault has the same strength alone and in every combination on a seed, so they can be compared. Faults the scenario already sets, that its airframe cannot have, or that contradict each other are skipped and named.
- **What counts as a failure.** Not the scenario's own `expect_*` lines: coming home on a dead link breaks `expect_outcome = completed` and is right. Each flight must instead *survive*, by rules that already exist: it lands (`events = landed`: no crash, timeout or diverged filter), stays inside the fence (`fence_respected`) and out of no-fly zones (`nfz_respected`), keeps at least 1 % in the pack (`min_battery`), and comes down at home to within its own 3-sigma (`landing_within_3sigma`). The last is waived for a stuck gyro or lost rotor, where landing at once is right, and for a plan that ends elsewhere. Of the shipped single-vehicle scenarios only the two built to fail do not survive: `gps_spoof_unmonitored` and `motor_failure_quad_weak`.
- **What it reports.** An *interaction* fails although every smaller combination inside it passes on the same seed. A combination that only contains a smaller failure is counted apart. `kestrel_study falsify` then looks for the most damaging version of the worst few; a version whose parts fail alone at those strengths is dropped, and the rest are written as scenario files.
- **Cost.** The number of flights is stated first; `--max-flights` caps it and the output says what was cut. The scenario files and a CSV of every flight go to `runs/combos/`. The exit status is 1 when anything failed, 2 when the scenario does not survive even without added faults.

```bash
PYTHONPATH=tools python -m kestrel_tools.combos gps_denied_survey --seeds 1 2 3
```

What the first searches found (`nominal`, `gps_denied_survey` and `motor_fdi_dryden_hex`; pairs on 3 seeds, 1152 flights, about 75 s each):

| Found | What happens | Now |
| --- | --- | --- |
| `frozen_baro`, alone on some seeds and with `vo_loss`, `part_charged_battery` or `strong_wind` | The frozen reading passed its gate while it dragged the height along, so the vehicle sank believing it was level; the spoofing test then threw out a healthy GPS, and it flew up to 9 km away | Fixed: a barometer that repeats itself for 10 readings (0.4 s) is set aside. On 12 seeds of `nominal` with a 115 s freeze the worst height error went from 40–3000 m to 0.7–1.6 m |
| `slow_spoof` + `vo_loss` | Without the camera the GPS-free reference is too uncertain to expose the spoof, so the vehicle lands up to 190 m from home, sure of its position to 1.3 m | Cannot be detected, so it is reported: `gps_unchecked`, see [Spoofing](#limitations-and-next-steps) |
| `stuck_gyro` + `changing_wind` | Only when the wind steps as the gyro freezes: the gyro stuck at the fast turn rate of the vehicle's reaction, and the filter turned with it for the 0.5 s before detection. Its heading, tilt and velocity were then wrong, it isolated the magnetometer that disagreed, and the vehicle flew up to 14 km away | Fixed: the filter takes that half second again without the gyro. In 750 flights with a 7.5 m/s wind step at 30 moments, on every filter and for a yaw or a roll gyro, 601 never landed before and all land in place now |
| `vo_loss` + `stuck_gyro` + `mag_disturbance` (triples) | The filter gave the magnetometer it had already isolated a fresh hearing when the gyro failed, and believed it | Fixed: a sensor isolated before the freeze stays isolated (13 of 20 flights failed, now none). Open with one [navigation channel](#redundant-navigation-channels) when camera, gyro and magnetometer all fail in the same instant: nothing honest is left to measure heading, and 55 of 150 flights failed before and after |
| `slow_spoof` + `mag_disturbance`, `gps_glitch` + `mag_disturbance`, `gps_glitch` + `slow_spoof` | The first version of [sensors judging each other](#every-sensor-every-way) took GPS and the compass for two witnesses against the IMU, and drones flew on up to 400 m off | Fixed the same day: the camera has to contradict the IMU too, and a jump in GPS is no evidence of how it parts from the reference. 0 of 18 flights fail |
| `motor_failure` + `part_charged_battery` | Since the default physics models battery voltage, a quad with 2:1 thrust that loses a rotor on a pack at 65 % cannot hold itself up | Not a fault of the autonomy: 0 of 10 flights land, and with `thrust_to_weight = 3` all 10 do |
| `motor_failure` + `stuck_gyro` | A quad that has lost a rotor spins, and without its yaw gyro it no longer knows which way its camera points | Open: 0 of 10 flights land, with more thrust as well |

### Every sensor, every way

`sensor_faults` breaks any navigation sensor in any way: `sensor_faults = vo scale 100-300 1.5, gyro.z bias 60-200 0.05`. The sensors are `accel`, `gyro`, `gps`, `baro`, `mag`, `vo` (the camera's velocity) and `range` (the altimeter), with `.x`, `.y` or `.z` for one axis. The kinds are `out`, `stuck`, `bias`, `drift` (per second), `noise` (1 sigma), `scale` and `spikes` (one reading in twenty). `kestrel_tools.faults` flies all of them, each at three strengths:

```bash
PYTHONPATH=tools python -m kestrel_tools.faults nominal --seeds 1 2 3
```

A flight survives by the rules of [`combos`](#combinations-of-faults). Each fault lasts 120 s of `nominal`, with GPS, camera and compass otherwise well; 94 faults on 10 seeds:

| Sensor | Survived, one set | Survived, three sets | Faults that still lose a flight (how many of 10) |
| --- | ---: | ---: | --- |
| Accelerometer, one axis (m/s²) | 160 of 160 | 160 of 160 | — |
| Gyro, one axis (rad/s) | 159 of 160 | 160 of 160 | drift 0.0001 (1) |
| GPS (m) | 140 of 140 | 140 of 140 | — |
| Barometer (m) | 170 of 170 | 170 of 170 | — |
| Compass (rad) | 133 of 140 | 140 of 140 | stuck (1), bias 0.1 (3), drift 0.002 (2), drift 0.01 (1) |
| Camera velocity (m/s) | 170 of 170 | 170 of 170 | — |
| **All** | **932 of 940** | **940 of 940** | |

The full tables, with how soon each fault is noticed, are in [`faults.json`](results/faults.json) (one set of IMU, barometer and compass) and [`faults_redundant.json`](results/faults_redundant.json) (three, of which one fails).

The first time this was flown, 97 of 282 flights were lost. Nearly all had one cause. The test for spoofing compares GPS with a solution that never uses GPS. When the camera, the IMU or the compass was the broken one, that solution went wrong, and the drone threw out a healthy GPS for the rest of the flight. Now the sensors judge each other:

- **Camera against IMU.** Every camera velocity is held against what the IMU says. Their mismatch, smoothed over 2 s, stays below 4.5 in healthy flights and passes 8 when either is broken (`camera_doubted`). The camera is then left out for up to 8 s. If GPS fits the IMU without it, the camera was wrong (`vo_isolated`). If GPS or the compass contradicts the IMU too, the IMU was (`imu_fault`): the filter leans on the other sensors and the vehicle lands. GPS and the compass alone do not convict it, because they can fail together, each for its own reason: the camera must have stopped fitting it as well. With spare IMUs, the odd one out is found without GPS.
- **Without GPS** there is nobody to ask, but a camera can give itself away. Its velocity jumps between two frames as no vehicle's can, or repeats itself to the last digit, and then it is left out for good. If the two simply agree again after a few seconds, as when a crooked camera brakes hard, nothing happens. Otherwise the IMU is taken to be wrong and the vehicle lands. With GPS jammed for the whole of every fault (`gps_denied_survey`), 892 of 940 flights survive on one set of sensors. What is lost there is mostly the heading: a compass or gyro that drifts slowly, which only GPS would show.
- **A noisy IMU.** The filters trust the IMU as far as its data sheet goes. When it becomes far noisier and nobody tells them, they stay sure of a solution that wanders, and a healthy GPS looks spoofed: noise of 3 m/s² on one accelerometer axis lost about half of 200 flights, spikes of 10 m/s² about 30 %. So a multirotor on the rotor model, the default, measures the noise in flight, from what changes faster than a vehicle can move. When more than 7 % of the readings are more than 10 times the expected noise off (`imu_noisy`, within 0.3 s for faults of that size), the filters use the measured noise until it is over (`imu_quiet`), and with several sets a quiet spare takes over. All 100 flights of each of the six such faults tried then finish their survey, never more than 3.6 m off. VTOLs and vehicles with `rotor_model = 0` do not have this: their simple models jerk as no real vehicle does.
- **A broken witness.** If GPS was dropped because it parted from a camera that later turns out to be broken, GPS is trusted again (`gps_trusted_again`), and stays marked as unchecked.
- **GPS against the GPS-free solution.** The way they part gives the cause away. A spoofer walks the fix steadily over the ground whatever the vehicle does. A camera or heading that is off moves the solution with the vehicle, so its error turns when the vehicle turns. Each cause is weighed by its Bayesian evidence over the last minute, allowing for the small errors every healthy camera has. On one straight leg the two can look alike, so it may wait up to 30 s for a turn, with `gps_unchecked` in the log.

What this costs: a real spoofer is found about 7 s later on `gps_spoof` (31 s after it starts instead of 23, and worst error 14 m instead of 13), and of 240 flights with a spoofer walking at 0.2 to 2 m/s, 4 blamed the camera instead. What it cannot see: a heading or camera that drifts so slowly that it fits the IMU, until it has bent the route.

### Finding the cause

A failing scenario often carries several troubles at once. `kestrel_tools.investigate` finds which of them made the flight fail. Runs repeat bit for bit, so it flies the same seed again without each one.

```bash
PYTHONPATH=tools python -m kestrel_tools.investigate runs/falsified/nominal_falsified_1.cfg
```

- **What it takes away.** Every outage, attack, fault, zone and platform in the file, one entry at a time; wind; battery, temperature, sensor-noise and clock settings; and protections that are switched off, which it switches back on. The mission and the aircraft stay as they are, and it lists what it left alone.
- **The same failure.** A check has to fail in the same way: not landing at all is not a wide landing, and coming home for the battery is not coming home for the link.
- **Causes that hide each other.** With two outages that are each enough, taking either away changes nothing. It strips conditions until nothing more can go, then looks again without each condition of that set in turn, so it also finds sets that share one.
- **Luck.** One seed can fail by chance of its sensor noise. What is left is flown on 20 other seeds with and without each condition, and only a condition whose absence lowers the failure rate (Fisher's exact test, 5 %) is called a cause.
- **The output.** The evidence for each cause, and the smallest scenario that still fails, as a file, with the events of that flight. The exit status is 0 when every failed check was traced to a condition.

What it said about some failures (about 10 to 25 s each):

| Failure | Conditions in the file | Cause | On 20 other seeds, with and without it |
| --- | --- | --- | --- |
| `nominal` lands 14.0 m from home (found by `falsify`) | Wind, GPS outage, visual odometry outage and bias, battery at 92 % | The GPS outage. The 8 s visual odometry outage tipped this seed over, but could be luck elsewhere (15 against 10). | 15 and 0 |
| `armor_column`, asked to lose no drone, loses two | Wind, four vehicles, 20 % radio loss | The SAM launcher | 17 and 0 |
| `gps_spoof_unmonitored`, asked to stay within 10 m, is 17.3 m off | Wind, spoofing, spoof monitor off | The spoofing. With the monitor switched back on it is still 11.4 m off. | 12 and 0 |
| `link_loss` with the link lost on the way home does not turn back | Wind, link loss | None: it "fails" with every condition gone, because the check expects a reaction. | 20 and 20 |

A cause here is a condition of the scenario, not a line of code. It says what to look at, and the smallest scenario is the one to debug.

## Sensitivity and failure probability

The failure search finds *where* a scenario breaks. `kestrel_study sobol` and `kestrel_study failure` answer two other questions about the same envelope, given in the same `--vary` templates (each `{lo:hi}` placeholder is one input, uniform over its range):

- **Which inputs drive a result** (`sobol`). Saltelli sampling, `n × (inputs + 2)` runs, gives Sobol first-order indices S1 (the share of a metric's variance an input causes alone; Saltelli et al. 2010) and total indices ST (its share including every interaction; Jansen 1999), with bootstrap 95 % intervals. The run's random seed is one more input, so the table also says how much of the spread is just the noise of one flight.
- **How likely a rare failure is** (`failure`). The probability that a flight breaks one of the scenario's `expect_*` limits (robustness below zero, as in the failure search), by the multilevel cross-entropy method with a Gaussian proposal in standard-normal space and one final importance-sampling stage with exact likelihood-ratio weights. It reports a 95 % interval, the runs it cost and the plain Monte Carlo runs the same standard error would need; `--mc-runs` also runs plain Monte Carlo (Wilson interval) beside it. The seed is not importance-sampled: it is drawn from its own distribution on every run.

Both estimators take any function of the unit cube, and are checked on ones with known answers (the Ishigami function's indices, a 10⁻⁴ corner probability). The figures below came from their first version, in Python: the method is the same, the random draws are not, so a rerun lands inside the intervals but not on the same digits.

```bash
./build/kestrel_study sobol gps_denied_survey -n 256 \
    --vary "wind_speed={0:12}" --vary "accel_noise={0.02:0.3}" --vary "gyro_noise={0.0005:0.01}" \
    --vary "vo_delay={0:0.3}" --metric landing_error --metric max_err_denied
./build/kestrel_study failure gps_denied_survey --runs 200 --levels 15 \
    --mc-runs 1400 --vary "vo_sigma={0.05:0.3}" --vary "vo_bias_sigma={0.05:0.4}" \
    --vary "vo_scale_sigma={0:0.06}" --vary "wind_speed={0:12}"
```

What three questions about `gps_denied_survey` (GPS jammed from 40 to 280 s, back for the landing) found, on 24 cores:

**1. Do wind, IMU noise or VO latency drive the errors?** No. Wind 0–12 m/s, accelerometer noise 0.02–0.3 m/s², gyro noise 0.0005–0.01 rad/s and VO latency 0–0.3 s, n = 256 (1792 runs, 2 min). Total indices (95 % interval):

| Input | Landing error ST | Worst GPS-denied error ST |
| --- | --- | --- |
| Wind speed | 0.01 [0.01, 0.02] | 0.03 [0.02, 0.04] |
| Accelerometer noise | 0.01 [0.01, 0.02] | 0.06 [0.04, 0.08] |
| Gyro noise | 0.01 [0.01, 0.02] | 0.08 [0.06, 0.11] |
| VO latency | 0.00 [0.00, 0.01] | 0.01 [0.00, 0.01] |
| Seed (noise of the run) | 1.07 [0.96, 1.19] | 1.01 [0.86, 1.16] |

Landing error (mean 0.45 m, with GPS back) varies only with the run's own noise, and question 2 shows the denied drift (mean 4.6 m) comes from the VO bias each run draws. The filter is told the IMU noise and models the VO delay, so neither hurts within these ranges.

**2. Which part of the VO error budget drives the drift?** The slowly varying bias. VO white noise 0.05–0.3 m/s, bias 0.05–0.4 m/s, scale error 0–6 %, wind 0–12 m/s, n = 256:

| Input | Worst GPS-denied error S1 | ST |
| --- | --- | --- |
| VO white noise | 0.03 [−0.12, 0.20] | 0.11 [0.07, 0.16] |
| VO bias | 0.49 [0.20, 0.86] | 0.63 [0.51, 0.79] |
| VO scale error | 0.03 [−0.00, 0.06] | 0.00 [0.00, 0.01] |
| Wind speed | −0.05 [−0.10, 0.00] | 0.02 [0.01, 0.02] |
| Seed (noise of the run) | 0.28 [−0.02, 0.60] | 0.43 [0.36, 0.52] |

The bias accounts for about two-thirds of the variance; the scale error, which the filter estimates, for none. A better VO front end should go after bias stability first.

**3. How often does the scenario fail in that wider VO envelope?** Rarely, and importance sampling does not help here. Plain Monte Carlo saw 5 failures in 1400 runs: 3.6 × 10⁻³, 95 % interval [1.5 × 10⁻³, 8.3 × 10⁻³]. Cross-entropy stalled at a threshold of robustness 0.28 after 8 levels and stopped (1800 runs in all): 2.1 × 10⁻³, interval [0, 5.2 × 10⁻³], from 2 failures. Its proposal moved to high VO bias, as question 2 predicts, but even there a failure needs an unlucky draw of the run's own noise (the bias's random walk), which an input-space proposal cannot steer. For failures that the inputs decide, such as the 10⁻⁴ corner in the tests, it needs under a twentieth of plain Monte Carlo's runs; for noise-driven ones like this, plain Monte Carlo is the honest tool, and the cross-entropy output says so (the stall warning).

## Designed experiments

AFSIM is mostly used for studies: the same mission flown many times while a few things change, with the answer as a table. `kestrel_study experiment` does that over any scenario. An experiment file names the scenario, the seeds, each factor (a scenario key and its levels, separated by `|`, so a level can be a whole `platforms` line) and the measures to tabulate (any metric of the run, such as those in `score.json` from `--check`):

```
scenario = armor_column
seeds = 1-10
factor comm_drop = 0 | 0.5
factor agents = 3 | 4
measures = custody, shot_down, track_error_mean, min_separation
```

```bash
./build/kestrel_study experiment experiments/armor_column_radio.exp --out results/radio
```

Every design point of the full factorial runs on every seed, in parallel, one drone or a swarm. It writes `experiment.csv` (one row per point and seed, with whether the seed passed every `expect_` check) and `experiment.md`, where each cell is the mean over seeds with a bootstrap 95 % interval (percentile method, fixed resampling seed). A seed whose flight stops with an error counts as failed and has no measures; a cell with fewer samples than seeds says how many it has. A design the simulator refuses stops the run with exit status 2. That file, run on seeds 1 to 10:

| comm_drop | agents | passed | custody | shot_down | track_error_mean | min_separation |
|---|---|---|---|---|---|---|
| 0 | 3 | 10/10 | 0.844 [0.821, 0.866] | 1.2 [0.7, 1.6] | 24.6 [22.9, 26] | 20.2 [18, 22.9] |
| 0 | 4 | 10/10 | 0.846 [0.837, 0.859] | 1.2 [0.7, 1.6] | 24.5 [23.5, 25.3] | 16.6 [15.2, 17.7] |
| 0.5 | 3 | 10/10 | 0.832 [0.817, 0.846] | 1.2 [0.7, 1.6] | 25.4 [24.4, 26.4] | 19.6 [16.9, 22.7] |
| 0.5 | 4 | 9/10 | 0.84 [0.83, 0.849] | 1.2 [0.7, 1.6] | 24.4 [23.7, 25.3] | 16.3 [14, 17.9] |

Neither losing half the radio messages nor a fourth drone moves custody of this compact column outside the intervals; the fourth drone brings the drones closer together. Losses are the same at every point because each seed draws the same missile outcomes from its own stream, whatever else changes: common random numbers, which make the points directly comparable.

## Search-and-rescue perception

A nadir camera (80° cone) sees people with 85 % probability per frame, plus occasional false alarms. Each detection is **geolocated with the navigation estimate**: the ray from the estimated camera pose is intersected with the ground. Its covariance combines position, altitude-along-the-ray and attitude error. Navigation error therefore becomes location error, and the tracker knows by how much.

The tracker associates detections by global nearest neighbour inside a χ² gate and confirms a track after 3 hits. It never lets a track claim more certainty than the shared navigation error allows (detections made around the same time share it). It merges split tracks, but never two tracks that were ever detected in the same frame, because one person gives at most one detection per frame. Each of those rules came from a failure in the Monte Carlo runs.

## Tracking moving vehicles

With `mission_type = track`, drones keep track of ground vehicles driving between random points, each cued with a rough (30 m) position. Every drone's camera feeds a shared picture: one Kalman filter per vehicle, updated with detections geolocated through the observing drone's *own* navigation estimate. An unseen vehicle's velocity decays toward zero, because vehicles turn, and its track is kept inside the area they drive in.

Once a second, each drone is tasked with the vehicle where a visit is worth the most per second spent. That is the information a detection would add once the drone arrives (the track's covariance grown over the flight) times the chance of actually finding the vehicle: the camera footprint and a short search against the track's 2-sigma area. Without that detection-chance factor, plain information gain sent drones chasing hopelessly lost vehicles and dropping the ones they could keep. A drone that arrives and sees nothing spirals out around the prediction. Each drone heads home in time to land, based on its own distance and altitude.

| Scenario (2 drones, 3 vehicles, 20 seeds) | Custody (track within 20 m) | Worst seed | Median track error |
| --- | --- | --- | --- |
| `track_vehicles`, information-gain tasking | **65.5 %** | 36 % | 73 m |
| `track_vehicles_nearest`, chase the nearest | 57.5 % | 32 % | 108 m |
| `track_vehicles_jpda`, JPDA association | 63.8 % | 35 % | 65 m |

Detections carry no identity. Each frame every track takes the detection that global nearest neighbour pairs with it, the same association the search-and-rescue tracker uses, with three changes for vehicles, each from a failure in the runs:

- **Turns.** Vehicles reverse at the end of a leg, and a 99 % gate on the tracker's gentle motion model lost them: custody fell to 15 %. Detections are gated against the track as it would be had the vehicle turned hard since it was last seen, and one that only fits that way widens the track first.
- **Likelihood, not distance.** Pairs are ranked by Mahalanobis distance plus the log-determinant of the innovation covariance. On distance alone, a track unseen for a minute, wide enough to fit anything, took its neighbours' detections.
- **Two tracks on one vehicle.** Every vehicle is cued, so two tracks both seen lately that cannot be told apart mean another vehicle is unwatched. The one seen less recently is widened again, so the next detection nothing else explains is its.

**JPDA** (`association = jpda`). Instead of one hard pairing per frame, every joint assignment of the frame's detections to tracks (each detection to one track or to clutter, each track at most one detection) is weighted by its likelihood, and each track is updated with the probability-weighted mix of the detections in its gate, its covariance widened by their spread (Bar-Shalom's PDA update). The turn-tolerant gate and the two-tracks-on-one-vehicle rule above are kept. Two settings mattered. The tracking camera reports no false alarms, so the clutter density is set all but to zero: at 10⁻⁶ per m², a detection far out in a stale track's gate was called clutter and custody fell to 56 %. And pairings under 30 % are dropped: a small share, applied five times a second through a wide track's large gain, dragged it onto a neighbour's vehicle (56 % at a 10 % cut). With both, JPDA's custody is GNN's within the spread of 20 seeds (mean 63.8 % against 65.5 %, median 66.9 % against 67.8 %, worst seed 35 % against 36 %) and its median track error is lower (65 m against 73 m). It did not beat GNN: the swaps JPDA prevents are rare here, and the worst seeds lose a vehicle while both drones watch the other two, which is a tasking problem.

**Roads** (`road_spacing`). The vehicles drive along a grid of roads, junction to junction, turning at random (never straight back unless the road ends). With `road_prediction` (on by default when there are roads) a track sure where it is (position sigma under a quarter of the spacing) and clear of any junction it could have reached (2 sigma along the road plus 15 m) is moved onto its road, its cross-road sigma set to half a road's width and its velocity turned along the road. Over 20 seeds on a 150 m grid:

| Roads, 20 seeds | Custody | Worst seed | Median track error |
| --- | --- | --- | --- |
| GNN, predicting freely | 58.2 % | 0.6 % | 78 m |
| GNN, road-constrained | 55.2 % | 12 % | 102 m |
| JPDA, road-constrained (`track_vehicles_roads`) | 53.6 % | 21 % | 127 m |

Road-constrained prediction did not raise custody. It stops the collapse of the worst seed, but on average it costs a few points: holding a track tightly on its road makes it look better known than it is, so the information-gain tasking visits it less, and a vehicle that turned at a junction while unseen is not followed. Applied everywhere (also near junctions and to tracks a block off), it was no better (55 % with GNN).

Custody is scored by matching tracks to vehicles one to one each second, since a track can end up following a different vehicle from the one it was cued on. When each detection said which vehicle it came from (before the motor model), custody was 67.8 % and 60.9 %; the worst seeds lose a vehicle while both drones watch the other two, which the tasking, not the association, would have to fix.

## Cameras over the real city

`kestrel_tools.city` draws the surveyed San Diego and Mission Bay for a camera at any pose, with depth, classes and objects for every pixel, and writes labeled datasets. See [Pictures of the real city](FLIGHT_LAB.md#pictures-of-the-real-city).

## Tail-sitter VTOL

`airframe = tailsitter` models a V-BAT-style aircraft. It stands on its tail on the pad with the thrust along body x, so the accelerometer feels the ground's push along the nose. It pitches over 90° into wing flight and back up to land, rotating no faster than 120°/s, so the gyros see the transition. In hover, rotor drag acts in the body y-z plane, and the filter's multirotor drag model is switched off.

Nose-up, a yaw angle is undefined (gimbal lock), so the tail-sitter's magnetometer is fused as a 3-axis field vector in the body frame, a measurement with a Jacobian checked against finite differences like every other. `tailsitter_survey` flies the 1.2 × 1.0 km survey and lands within 0.7 m of the pad, with a worst navigation error of about 1.5 m.

The truth attitude is renormalised every step. Before that fix, the rate-limited pitch built each step's attitude from the last one, so rounding grew until the airframe turned tens of degrees that the gyro never reported. The filter, which believed the gyro, isolated the magnetometer and then GPS and drifted kilometres away. It looked like estimator divergence after the pitch-up to hover. A unit test now dead-reckons the gyro through twelve transitions and requires it to match the truth. With the fix, 20 of 20 seeds pass for each of these: the 2 × 2 km survey, the V-BAT preset's three-drone sandbox, and `ship_recovery_gps_denied` flown as a tail-sitter. None logs an isolation event.

## Learned contingency pilot

The behavior tree decides when to give up on a survey with two hand-tuned rules: battery below the reserve plus the cost of getting home, and horizontal sigma above a limit. `contingency = learned` hands that decision to a linear policy over six mission features: battery margin, sigma against its limit, sigma growth over 10 s, survey left, the margin to finish and return, and a bias. The hard safety rules (geofence, lost link, safety monitor, critical battery) stay hand-written in every mode.

The policy is trained with the cross-entropy method on flights that are always battery-limited and often lose GPS or visual odometry. Training runs on whole C++ flights through `kestrel_py` (pybind11, which releases Python's GIL so flights run in parallel threads). The same decision is exposed as a Gymnasium environment (`ContingencyEnv`, one step per second) for other learning libraries. A flight's score is the share of survey flown, minus 2 for coming down away from home, minus 1 for landing more than 15 m off home.

| 300 held-out flights | Score | Survey flown | Came down away from home | Landed over 15 m off home |
| --- | --- | --- | --- | --- |
| Hand-written rules | 0.294 | 43.8 % | 0 % | 14.3 % |
| Learned policy | 0.448 | 54.5 % | 0 % | 9.7 % |
| Learned policy inside a battery floor (`shielded`) | 0.363 | 46.6 % | 0 % | 10.3 % |

**Batched training.** `ContingencyVectorEnv(num_envs)` steps N flights per call through `kestrel_py.Batch`, which flies them on Kestrel's native thread pool with the GIL released and hands back NumPy arrays; finished episodes restart on the next step (Gymnasium's next-step autoreset). With `randomize=True` (the default) every episode also draws its wind gusts, IMU, GPS and baro noise, ambient (battery) temperature, thrust-to-weight (1.6–2.6) and motor lag (20–60 ms) from the ranges in `contingency.RANDOMIZATION`. Its seeding follows `SyncVectorEnv`, so a seeded run is bit for bit the same as `SyncVectorEnv` over `ContingencyEnv`s at any thread count (a test checks both). `contingency bench` runs the same cross-entropy iteration (24 candidates, every candidate on the same two scenarios, the policy deciding once a second in Python) both ways: 1,178 env steps/s one flight at a time, 8,075 batched, 6.9× faster on 24 cores, ending on identical weights.

The learned policy flies a quarter more survey and lands off home less often, because it turns back sooner when uncertainty grows fast. Nothing guarantees its safety, though: an earlier training run produced a policy that ran out of battery away from home on 5.5 % of held-out flights while still scoring higher than the rules. The `shielded` mode keeps the battery rule as a hard floor, the same runtime-assurance idea as the safety monitor, and still beats the rules on both counts. That is the version a team could field.

```bash
cmake -S . -B build -DKESTREL_PYTHON=ON && cmake --build build --target kestrel_py
PYTHONPATH=tools python -m kestrel_tools.contingency train --mode shielded
PYTHONPATH=tools python -m kestrel_tools.contingency evaluate --episodes 300
PYTHONPATH=tools python -m kestrel_tools.contingency bench   # single vs batched env: docs/results/batched_env.json
```

## Real flight data

The [recorded flight dashboard](https://kestrel-autonomy.com/live/validation) compares five-second IMU-only predictions with a synthetic IMU and a constant-velocity baseline. Its [protocol](RECORDINGS.md) uses a separate `--mode coast` path. The reference initializes each window and supplies the scoring trajectory. The estimator receives no further aiding. The earlier tests below have a different initialization and aiding policy.

### EuRoC with synthetic aiding and optional stereo

Simulation can only show the filter agrees with its own models. To test it against a real IMU, `kestrel_replay` runs it on the [EuRoC MAV dataset](https://projects.asl.ethz.ch/datasets/euroc-mav/) (ETH Zurich): sequence `V1_02_medium`, 83 s of aggressive indoor flight, with the ADIS16448 IMU logged at 200 Hz and Vicon motion capture as truth.

EuRoC has no GPS, barometer or magnetometer, so position fixes, height and heading are synthesised from the motion-capture truth plus noise. Velocity aiding is either synthesised the same way, or measured by real stereo visual odometry from the sequence's cameras (below). **The IMU data is real**, so this tests the strapdown model, bias estimation and, above all, whether the covariance is honest about real inertial errors. Each mode runs over 10 seeds of aiding noise.

The 95 % band is that of the average of ten independent flights. The seeds change only the aiding, not the IMU log. So the ten free-inertial flights all drift the same way: their figures, marked \*, say how long that shared error stayed inside the band and are no test of consistency.

| IMU noise model | Mode | Horizontal RMSE | Worst | Average NEES (ideal 3) | Time in 95 % band |
| --- | --- | --- | --- | --- | --- |
| Datasheet | Aided throughout | 0.039 m | 0.12 m | 4.93 | 58 % |
| Datasheet | Position fixes stop at 15 s | 0.209 m | 0.62 m | 7.45 | 25 % |
| Datasheet | Free-inertial after 15 s | 41.2 m | 93.9 m | 57.8 | 14 % \* |
| Datasheet × 8 | Aided throughout | 0.032 m | 0.12 m | 3.20 | 91 % |
| Datasheet × 8 | Position fixes stop at 15 s | 0.124 m | 0.30 m | 3.47 | 88 % |
| Datasheet × 8 | Free-inertial after 15 s | 27.7 m | 84.9 m | 2.67 | 83 % \* |

With the datasheet's noise figures the filter is **overconfident** on real data, badly so in free-inertial flight. Real MEMS errors include scale factor, axis misalignment, vibration and temperature effects that a white-noise-plus-random-walk model leaves out ([simulated here](#realistic-imu-errors)). Inflating all four IMU noise terms by 8× makes the filter consistent in both aided modes and brings the free-inertial NEES near 3. It is also *more accurate*, because the filter stops over-trusting its own prediction. VIO systems commonly inflate EuRoC's datasheet figures by a similar or larger factor.

The factor was chosen on `V1_02_medium` and does not carry over. On `V1_01_easy` (145 s, same IMU and room, gentler flight), 10 seeds:

| `V1_01_easy` | Mode | Horizontal RMSE | Worst | Average NEES (ideal 3) | Time in 95 % band |
| --- | --- | --- | --- | --- | --- |
| Datasheet | Aided throughout | 0.074 m | 0.22 m | 16.2 | 18 % |
| Datasheet | Position fixes stop at 15 s | 0.443 m | 1.20 m | 12.5 | 16 % |
| Datasheet × 8 | Aided throughout | 0.048 m | 0.13 m | 6.52 | 38 % |
| Datasheet × 8 | Position fixes stop at 15 s | 0.409 m | 0.95 m | 9.15 | 32 % |
| Datasheet × 8 | Free-inertial after 15 s | 163 m | 613 m | 2.65 | 83 % \* |

At 8× the filter is still overconfident with aiding on this sequence; three seeds put the consistent factor between 16× (aided ANEES 3.99, denied 6.56) and 32× (3.12 and 4.26). A single white-noise inflation is standing in for errors (vibration, scale factor, timing) whose size depends on the flight, so the 8× default is a starting point, not a calibration.

```bash
PYTHONPATH=tools python -m kestrel_tools.euroc V1_02_medium --evaluate   # streams ~670 MB once, then replays
```

**Real stereo visual odometry.** `stereo_vo.py` turns EuRoC's two cameras into body-frame velocities, frame to frame:

1. Rectify the stereo pair.
2. Track corners from the left image into the right to get their depth.
3. Follow those 3-D points into the next left image (with a forward-backward check).
4. Solve the camera's motion with PnP inside RANSAC, and move it into the IMU frame with the calibrated extrinsics.

It uses no IMU data. On `V1_02_medium` it produces 1,682 velocities from 1,710 frames, 0.13 m/s RMS from motion capture. Fused as delayed measurements at the middle of each frame interval:

| Velocity aiding (IMU noise × 8) | Mode | Horizontal RMSE | Worst | Average NEES | Time in 95 % band |
| --- | --- | --- | --- | --- | --- |
| Synthetic | Aided throughout | 0.032 m | 0.12 m | 3.20 | 91 % |
| **Stereo VO** | Aided throughout | 0.044 m | 0.15 m | 2.77 | 79 % |
| Synthetic | Position fixes stop at 15 s | 0.124 m | 0.30 m | 3.47 | 88 % |
| **Stereo VO** | Position fixes stop at 15 s | 0.210 m | 0.52 m | 2.18 | 54 % |

On real images, with no position fixes after 15 s, the filter stays within half a metre over the remaining 68 s. It is slightly cautious (NEES 2.2), because the VO noise is set to 0.15 m/s against the measured 0.13.

```bash
PYTHONPATH=tools python -m kestrel_tools.euroc V1_02_medium --cameras    # both cameras, about 1 GB
PYTHONPATH=tools python -m kestrel_tools.stereo_vo data/euroc/V1_02_medium
```

**Autopilot logs.** `flightlog.py` turns a PX4 `.ulg` or ArduPilot `.bin` into a `kestrel_replay` folder: the IMU (PX4 `sensor_combined`; ArduPilot's full-rate `RISI` delta angles and velocities when the log was made for EKF replay, else `IMU`), GPS, barometer and magnetometer as logged, in body FRD and local NED about the autopilot's EKF origin. `kestrel_replay` fuses them as they come (GPS 1.5/3 m, baro 0.5 m tied to the reference height at its first sample, magnetometer heading through the current attitude estimate with the declination taken once at the start). There is no truth in a flight log, so the reference is the autopilot's EKF (PX4 `vehicle_local_position`, ArduPilot `XKF1`/`NKF1` core 0): the RMS is how far Kestrel sits from it, and NEES measures that gap against Kestrel's covariance. Two public logs:

| Log (GPS, baro, mag throughout) | IMU noise | Horizontal RMS from the autopilot | Worst | Velocity RMS | Average NEES | Time in 95 % band |
| --- | --- | --- | --- | --- | --- | --- |
| PX4, S500 quadrotor, real 141 s mission | Kestrel's simulated MEMS | diverges | 17.9 km | 212 m/s | 10,950 | 8 % |
| PX4, S500 quadrotor, real 141 s mission | × 64 | 1.79 m | 6.8 m | 1.71 m/s | 3.19 | 79 % |
| ArduCopter SITL, 139 s autotest flight | Kestrel's simulated MEMS | 1.32 m | 4.0 m | 0.54 m/s | 10.4 | 51 % |
| ArduCopter SITL, 139 s autotest flight | × 4 | 0.95 m | 3.5 m | 0.53 m/s | 3.95 | 63 % |

The real flight is the hard one. Its logged IMU drops about one sample in ten, on an airframe vibrating at about 1 rad/s RMS in roll, so integrating the log loses 5–10° of attitude in 5 s even from the autopilot's own attitude. With Kestrel's simulated noise the filter believes its prediction, gates out most GPS fixes and diverges; inflated 64×, every fix passes and it holds within 2 m of PX4's EKF, consistently. Cut GPS at 15 s (`--mode denied`, baro and magnetometer only) and both logs drift kilometres over two minutes, with NEES 13–120: Kestrel's free-inertial covariance on these IMUs is far too small.

```bash
PYTHONPATH=tools python -m kestrel_tools.flightlog --sample px4 --imu-noise-scale 1 64      # 6 MB from PX4 Flight Review
PYTHONPATH=tools python -m kestrel_tools.flightlog --sample ardupilot --imu-noise-scale 4    # newest ArduCopter replay-test log
PYTHONPATH=tools python -m kestrel_tools.flightlog my_flight.ulg                             # or .bin
```

The fetcher reads only the one sequence out of a 6 GB archive, using HTTP range requests and a streaming ZIP reader. The data is licensed for non-commercial use, stays in the git-ignored `data/` folder, and is never committed.

## Your own navigation program

Kestrel can be the drone for a navigation program that knows nothing about it, such as OpenVINS, FAST-LIO or KISS-ICP. The drone flies a scenario by its own navigation, and the other program gets what the sensors measured and nothing else.

**As files.** `--sensors` writes them beside the telemetry, in the layout of the EuRoC recordings that such programs already read:

```bash
python -m kestrel_tools.atlas mission-bay            # from tools/, once: decodes the photos that the camera looks at
./build/kestrel_sim scenarios/camera_flight.cfg --seed 1 --sensors --out runs/camera
./build/kestrel_sim scenarios/dark_garage.cfg --seed 1 --sensors --set lidar_motion_comp=1 --out runs/garage
```

| File | What it holds |
| --- | --- |
| `sensors/mav0/imu0/data.csv` | Turn rate (rad/s) and specific force (m/s²) at 200 Hz, with the noise, bias and faults of the scenario |
| `sensors/mav0/cam0/data/<ns>.png` | With `camera_flight`: grey pictures of 320 × 240 pixels, 10 a second |
| `sensors/mav0/lidar0/data/<ns>.pcd` | With `lidar_odometry` or `onboard_map`: the echoes of one turn, 5 turns a second, each with its ring and the time its beam was fired |
| `sensors/mav0/*/sensor.yaml` | Calibration: noise densities, lens, and where each sensor sits (`T_BS`) |
| `truth.tum` | The true path at 20 Hz in the format of [`evo`](https://github.com/MichaelGrupp/evo). It lies outside `sensors/`, so a program that is given that folder cannot see it |

Everything is in north, east, down and in an airframe of forward, right, down. The time of a frame is that of its middle row, and an IMU sample's is the middle of the 5 ms it covers. The calibration is what the drone has been told, not the truth: the lens is off by 0.3 % and the mounts by a tenth of a degree or two, as on a real drone. `lidar_motion_comp = 1` lets the drone move while its lidar turns. Without it a turn is instant. `lidar_rings` and `lidar_columns` make the lidar as dense as the one you mean to carry: with the default 13 beams, 5° apart, most programs for lidars lose their way. A camera flight takes about 0.8 MB per second of flight, and a folder that already holds a recording is never overwritten.

**Over ROS 2.** The same samples as topics, live:

```bash
ros2 launch kestrel_ros kestrel_sensors.launch.py scenario:=$PWD/scenarios/dark_garage.cfg set:="['lidar_motion_comp=1']"
```

| Topic | Type |
| --- | --- |
| `/kestrel/imu` | `sensor_msgs/Imu` |
| `/kestrel/camera/image_raw`, `/kestrel/camera/camera_info` | `sensor_msgs/Image` (`mono8`), `sensor_msgs/CameraInfo` (`plumb_bob`) |
| `/kestrel/lidar/points` | `sensor_msgs/PointCloud2`: `x`, `y`, `z`, `time` (s after the stamp, which is that of the turn's first echo) and `ring`; no intensity |
| `/tf_static` | Where `camera_optical` and `lidar_frd` sit in `base_link_frd` |
| `/kestrel/truth`, `/kestrel/odometry` | `nav_msgs/Odometry`: the true path, and Kestrel's own estimate to compare with |
| `/kestrel/outcome` | `std_msgs/String`, once, at the end |

How other programs do on it is on the [scoreboard](SCOREBOARD.md).

**What it is not.** The other program watches and does not steer. There is one camera, which looks down, and no stereo pair or depth. Buildings and trees are flat in its pictures ([limits](SLAM.md#where-it-fails)), and no scenario gives camera and lidar a good view at once: the camera flight is 120 m up, and the garages have no camera.

## ROS 2, PX4 and Foxglove

[`ros2/kestrel_ros`](../ros2/kestrel_ros) wraps the same core library as ROS 2 Jazzy nodes:

| Node | Subscribes | Publishes |
| --- | --- | --- |
| `kestrel_sim` | `/kestrel/accel_cmd` | IMU, position fix, altitude, heading, VO (stamped at capture time, delivered late), truth, battery |
| `kestrel_sensors` | | raw IMU, camera and lidar of a scenario flight ([your own navigation program](#your-own-navigation-program)) |
| `kestrel_nav` | the sensor topics | `/kestrel/odometry` with covariance, at 50 Hz |
| `kestrel_mission` | odometry, battery | `/kestrel/accel_cmd`, the active tree branch, and the outcome |
| `kestrel_px4_bridge` | `/fmu/out/sensor_combined`, `/fmu/out/vehicle_air_data`, `/fmu/out/vehicle_gps_position`, `/fmu/out/vehicle_attitude` (alignment); in simulation, SIH's ground truth for a stand-in camera and compass | `/fmu/in/vehicle_visual_odometry` |

On `/kestrel/odometry` and `/kestrel/truth`, pose uses `map_ned` and linear velocity uses `base_link_frd`. The mission node rotates that velocity back into NED. PX4 external vision still uses NED velocity.

The navigation node uses sensor timestamps for delayed measurement replay. Both navigation and the PX4 bridge ignore repeated or older IMU samples. Restart the receiving node if the sensor clock resets.

**PX4 software-in-the-loop: a GPS-denied survey.** `px4.yml` builds PX4 v1.15.4 and the Micro XRCE-DDS agent, starts PX4's SIH simulator, and runs Kestrel's bridge against it. PX4 then flies a small lawnmower survey on Kestrel's estimate with GPS denied:

1. PX4 takes off to 15 m on GPS, with EKF2 ignoring Kestrel.
2. In the hover, EKF2 starts fusing Kestrel's horizontal position and velocity as external vision, and PX4 flies the first 40 m leg, still on GPS.
3. SIH's GPS receiver loses its fix (`SIM_GPS_USED=0`), for EKF2 and Kestrel alike. PX4 flies the other five legs (three 40 m lanes 20 m apart, then back to launch: about 180 m and two minutes) and lands, with EKF2 aided by Kestrel alone. Each leg uses a `DO_REPOSITION` command over DDS. The check records PX4's acknowledgement and measures arrival using EKF2. If the aircraft makes less than 1 m of progress, the check can repeat the same target at 4 and 8 seconds. All attempts share one 45-second deadline. Arrival requires a valid position within 1.5 m and a valid horizontal speed below 0.5 m/s.

The SIH launch script loads `px4-rc.params` before the DDS client starts. It keeps sensor, odometry and command timestamps on PX4's simulation clock (`UXRCE_DDS_SYNCT=0`) so changes in simulator speed cannot shift the IMU timestamps relative to the other data. The test measures deadlines with the host's monotonic clock.

The bridge aligns once from PX4's attitude and measures its IMU's noise on the ground, then estimates from PX4's IMU and barometer, from GPS while there is a fix, and from a stand-in camera and compass. SIH has no camera and PX4 does not export its compass, so the bridge makes visual-odometry velocity and a compass heading from SIH's ground truth with the error model of Kestrel's own simulator: 0.10 m/s white noise, a drifting 0.15 m/s bias and a 2 % scale error on VO, and 0.03 rad on heading. The camera's error is drawn from a fixed seed, so every run flies with the same camera: a scale of 0.974 (a 2.6 % error, 1.3 sigma) and a bias of (0.11, −0.04, 0.24) m/s, which Kestrel learns only partly in its short time on GPS. `px4.yml` adds the barometer and SIH's ground-truth topics to PX4's DDS topic list.

The check scores Kestrel's estimate, and EKF2's, which is what PX4 flies on, against SIH's truth as displacement since arming. Three CI runs:

| Phase | Kestrel horizontal error, RMS (max) | EKF2 horizontal error, RMS (max) | Worst height error, Kestrel / EKF2 | Kestrel velocity error, RMS |
| --- | --- | --- | --- | --- |
| GPS, EKF2 ignoring Kestrel | 0.17–0.24 m (0.45) | 0.30–0.37 m (0.64) | 0.16 / 1.70 m | 0.11–0.13 m/s |
| GPS, EKF2 fusing Kestrel | 0.18–0.23 m (0.47) | 0.33–0.50 m (0.97) | 0.14 / 0.63 m | 0.13–0.16 m/s |
| GPS denied, EKF2 fusing Kestrel | 1.5–2.8 m (4.4) | 1.8–2.8 m (4.5) | 0.18 / 1.11 m | 0.13–0.18 m/s |

Without GPS the horizontal error grows with distance flown, as dead reckoning on VO does: 2.1 to 4.4 m at worst after about 180 m, under the 4.7 m that the camera's scale error alone would give. PX4 lands 1.8 to 4.1 m from where it took off, believing it is home, and the barometer holds Kestrel's height to 0.2 m. Kestrel accepts all but a few of its 20 Hz VO updates, and PX4 never enters a failsafe. CI fails if either estimate's horizontal error exceeds 8 m or its height error 3 m without GPS, if PX4 lands more than 8 m from launch, if EKF2 is not navigating on Kestrel alone after GPS is lost, or if PX4 enters a failsafe or does not land and disarm. Getting there took five fixes, each found in CI:

- **Heading:** the bridge started with an unknown heading, which GPS alone cannot observe in a hover.
- **Noise:** its IMU noise was tuned to Kestrel's own simulator rather than an unknown sensor.
- **Clock:** it integrated each IMU message over the message's own sample period, so every message the best-effort DDS link dropped slowed the filter's clock. That one put Kestrel 66 m adrift.
- **Measured noise:** SIH's simulated IMU is noisier still (up to 1.7 m/s² and 0.14 rad/s per sample), so once GPS was gone the overconfident filter rejected VO updates and drifted 42 m; PX4 followed it and landed 40 m from launch. The bridge now measures its IMU's noise on the ground before starting.
- **Height:** without GPS, Kestrel had nothing but VO to hold its height, and the camera's vertical bias drifted it 15 m. EKF2 fuses Kestrel's vertical velocity, so it drifted 3.5 m, and on one run PX4 had still not detected its landing a minute after the land command. The bridge now fuses PX4's barometer.

CI also builds the package in a `ros:jazzy` container and runs a `launch_testing` test that flies the nominal survey over ROS topics and expects `completed`, and builds the PX4 bridge against `px4_msgs` (release 1.15) in a second job.

**MAVLink HIL: PX4 flying Kestrel's physics.** The bridge above runs Kestrel's estimator next to PX4's own simulator. `kestrel_mavlink` turns that around: Kestrel is the simulator and PX4 the autopilot, over the MAVLink HIL protocol PX4's `simulator_mavlink` module speaks to Gazebo Classic and jMAVSim. It listens on TCP 4560, on loopback unless `--listen` names another address (the link has no authentication). When PX4 SITL connects, it steps in lockstep at 250 Hz. Each step it sends HIL_SENSOR, then waits for HIL_ACTUATOR_CONTROLS and puts the four motor outputs straight onto the rotor model (`Rotorcraft::stepRotors`, which bypasses Kestrel's own attitude loops and mixer). HIL_SENSOR carries the IMU as body FRD specific force and rate with Kestrel's noise and biases, the magnetometer in gauss, and the barometer in hPa from the ISA. PX4 keeps that IMU in 16 bits, which wrap to the other sign past 16 g and 2000°/s, and Kestrel's ground stops and levels the aircraft within one 4 ms step, which can be more. What does not fit goes into the next samples, so PX4 sees the whole change of speed and attitude. HIL_GPS goes out at the scenario's GPS rate and HIL_STATE_QUATERNION (ground truth) at 25 Hz.

- **Speed.** Real time while PX4 boots, then `--speed` (0 means as fast as PX4 answers).
- **Scenario.** `--scenario` brings terrain, wind (Dryden included), ground effect and payload.
- **Ground station.** `--gcs 127.0.0.1:14550` streams HEARTBEAT, ATTITUDE and GLOBAL_POSITION_INT, so QGroundControl or MAVProxy shows Kestrel's truth as a second vehicle (system 42) next to PX4's estimate.
- **Origin.** `--origin lat,lon,alt` places the NED origin; the default is PX4's SITL home. `--mag` sets the Earth field there.

The motor mapping follows PX4's quad X (the `none_iris` airframe): output 0 front right CCW, 1 rear left CCW, 2 front left CW, 3 rear right CW. Kestrel's rotor *i* sits at π/4 + *i*π/2 clockwise from the nose, with even rotors CCW, so Kestrel's rotors 0 to 3 take PX4's outputs 0, 3, 1, 2. An output is a fraction of the rotor's maximum thrust (PX4's linear thrust model, `THR_MDL_FAC = 0`). A fake autopilot in pytest checks the frames, units and lockstep timing. It flies Kestrel to 5 m with a small attitude loop mixed in PX4's order, then turns each pair of motors up and checks the body rate it gives. The `mavlink-hil` job in `px4.yml` starts PX4 v1.15.4 SITL with `none_iris` against `kestrel_mavlink`. It arms, takes off to 10 m with PX4's own commander, hovers and lands, and fails unless Kestrel's truth log shows the hover at the take-off height, a landing and a disarm, and PX4's height estimate agrees with Kestrel's truth. It ran green in CI on its first run (commit 5d3e26b): PX4 armed, climbed to a 10.22 m peak and held 10.10 m ± 0.27 m for 15 s, then landed and disarmed. PX4's height estimate tracked Kestrel's truth to 0.77 m RMS. The parser dropped no frames and lockstep had no timeouts. 58 s of simulated flight took about 2 s of wall clock at `--speed 0`.

**MAVLink ground station: QGroundControl planning and flying Kestrel.** `kestrel_mavlink --autopilot` turns it around again: Kestrel's own stack (navigation filter, behavior tree, controller) flies, and a ground station talks to it over UDP as system 42. It sends to `--gcs` (default 127.0.0.1:14550, where QGroundControl listens) and answers whoever spoke last; it binds `--listen` (loopback by default, since without `--signing-key` message signatures are not checked) on `--port` (default: any free port).

- **Telemetry.** HEARTBEAT (generic autopilot; armed and auto flags) and SYS_STATUS (sensor health from Kestrel's fault monitors, battery %) at 1 Hz, ATTITUDE and GLOBAL_POSITION_INT at 10 Hz. Position, velocity and attitude are the navigation estimate, as a real autopilot reports, not the truth.
- **Missions.** Upload (MISSION_COUNT, then MISSION_REQUEST_INT for each MISSION_ITEM_INT, repeated or skipped items asked for again, then MISSION_ACK), download and clear, for the flight plan and the geofence; the rally list is always empty. Items: NAV_TAKEOFF (sets the climb height), NAV_WAYPOINT, NAV_LAND (flies to its position, if it has one, at the last height and lands there) and NAV_RETURN_TO_LAUNCH, in a global frame with heights above home, or above the terrain for a [terrain-following](#following-the-ground) mission. Anything else is refused with MAV_MISSION_UNSUPPORTED, a sea-level frame with UNSUPPORTED_FRAME, and a misordered plan with INVALID.
- **Commands.** COMMAND_LONG arm and disarm (never in the air), NAV_TAKEOFF (param7 is the altitude above sea level; climbs over the pad and holds), DO_CHANGE_SPEED (the speed over the ground only), MISSION_START (from the pad, or in the air while taking off, holding or flying the plan), NAV_RETURN_TO_LAUNCH and NAV_LAND (where it is: one that names another place is UNSUPPORTED), each answered with a COMMAND_ACK. Heights above home are above the pad, also where `home` lies on a hill. A command sent again because its answer was lost (`confirmation` above 0) gets the same answer and is not done twice. Anything else is UNSUPPORTED.
- **Geofence.** Polygons and circles to stay inside or out of become `fence_areas`, in the air too. An upload is accepted only once it is enforced, and adds to the scenario's own areas. Routes go round them and the safety monitor stops short of them. `GF_RADIUS` is the separate limit on distance from home, where the drone turns back.
- **Live control.** While the drone flies its mission leg or holds, a companion computer can steer it with SET_POSITION_TARGET_LOCAL_NED or _GLOBAL_INT: a position (routed round buildings and zones), a velocity, or both; yaw and acceleration are ignored. As with PX4, setpoints must already be arriving when DO_SET_MODE asks for offboard mode, and must keep coming at least once a second. If they stop, the drone holds where it is. DO_REPOSITION flies to a place and stays; a place outside the fence is refused. DO_CHANGE_SPEED sets the speed. The battery, fence and fault rules stay in force throughout, and take over from live control. So does the link rule, on the scenario's simulated link: a ground station that goes quiet is not noticed. Rotorcraft only.
- **Modes.** HEARTBEAT's `custom_mode` and DO_SET_MODE use PX4's mode numbers: offboard, and auto takeoff, hold, mission, return and land. The autopilot type is still reported as generic, because this is not PX4.
- **Settings.** The parameter protocol reads and sets seven scenario keys: `MIS_SPEED`, `MIS_ALTITUDE`, `GF_RADIUS`, `GF_BLD_CLEAR`, `BAT_RESERVE`, `BAT_CRITICAL` and `NAV_SIGMA_MAX`. A value the scenario parser refuses is answered with the old one. They last until the program ends.
- **Python.** `kestrel_tools.drone` starts the simulator, over the real city if asked, and flies it: `takeoff`, `go`, `move`, `set`, `fence`, `home`, `land`. The same class connects to a drone that is already running.
- **MAVSDK.** MAVSDK-Python 3 connects unchanged. Telemetry, parameters, arming, takeoff, offboard velocity and position, geofence upload, go-to and return were flown with it by hand; that check is not in CI.
- **Mapping.** A plan becomes the scenario keys `waypoints` and `mission_end` (`rtl`, `land` or, with no final item, `hold`, as PX4 loiters at a mission's end), parsed and checked like any scenario. The behavior tree flies them as its Survey leg; at the end it flies home, lands in place, or holds. Return and land commands go through the tree too: RTL latches `rth:operator` in the ReturnToHome branch, land enters the LandInPlace branch (outcome `landed`), so the battery, geofence and fault rules stay in force throughout. The launch prints the scenario lines, so `kestrel_sim` replays the flight.
- **Clock.** The vehicle waits on its pad, simulation not yet started, until it is armed and told to take off or start the mission; then it runs at `--speed` × real time.
- **Signing.** `--signing-key FILE` (the 32-byte key as 64 hex digits) turns on [MAVLink 2 message signing](https://mavlink.io/en/guide/message_signing.html). Every frame the vehicle sends is signed: link ID, a 48-bit timestamp in 10 µs units since 2015-01-01 UTC (from the system clock, stepped up by one per frame), and the first 48 bits of SHA-256 over the key, the frame, the link ID and the timestamp. Every frame it reads must be signed with the same key. An unsigned frame, a bad signature, or a timestamp no newer than the last one from the same (system, component, link) stream, or over a minute behind the vehicle's clock for a new stream, is dropped. Each one is logged with its reason and counted in SYS_STATUS: `errors_comm` all of them, `errors_count1` unsigned, `errors_count2` bad signature, `errors_count3` replay. Only a sender whose frame passed becomes the ground station the vehicle answers. SHA-256 is Kestrel's own (`src/core/sha256.cpp`, checked against the NIST vectors); a signed frame matches pymavlink's byte for byte. Off by default, and nothing changes then.

`scenarios/gcs_mission.cfg` is such a plan (three waypoints, land at the last) and holds its expectations on 20 seeds. A pytest plays the ground station with pymavlink: it checks the new frames byte for byte, uploads a takeoff, two waypoints and a land item, is refused a start before arming, arms, starts, watches GLOBAL_POSITION_INT pass each waypoint and touch down at the land point, sees the disarm, and downloads the plan back.

**Command-link attacks.** Another pytest attacks the ground-station link, once without signing and once with it; the ground station signs with pymavlink's own implementation (`setup_signing`), so each run also checks that the two interoperate both ways. (a) *Injection*: a second ground station with no key starts a mission upload, and a third signs an arm command with the wrong key. (b) *Replay*: the ground station's own signed arm command, captured off the air, is sent again after a disarm. (c) *Hijack*: a sender takes the ground station's system and component IDs (255/190) and disarms the vehicle. Without signing every attack is obeyed, and after the hijack the vehicle's telemetry goes to the hijacker. With signing none is answered, the vehicle stays armed, the telemetry stays with the real ground station, and SYS_STATUS counts two unsigned frames, one bad signature and one replay. These attacks exist only to show signing working on Kestrel's own endpoint.

Any simulator run exports to [MCAP](https://mcap.dev) for [Foxglove Studio](https://foxglove.dev):

```bash
PYTHONPATH=tools python -m kestrel_tools.mcap_export --scenario gps_vo_loss --seed 3 -o loss.mcap
```

The file has truth and estimated poses and transforms, a 3D scene (route, geofence, no-fly zones, paths, live 3-sigma ellipse), every telemetry column on `/telemetry`, and the decision log on `/events`. Coordinates are converted from NED to ENU for the 3D panel. Open it with the layout in [`docs/foxglove/kestrel-layout.json`](foxglove/kestrel-layout.json).

## Rotor aerodynamics

A multirotor meets different air at each rotor, and the air changes what the rotor gives. With `rotor_aero` (on by default) every rotor is worked out on its own, 800 times a second, from its own velocity through the air: the airframe's, less the wind, a wake from above, and what the airframe's rotation adds at the end of the arm.

- **Thrust** comes from blade-element momentum theory ([`propeller.cpp`](../src/vehicle/propeller.cpp)). At a steady rotor speed the default propeller loses 17 % of its thrust climbing at 3 m/s and gains 31 % flying across the air at 10 m/s.
- **Rotor drag** is proportional to the airspeed in the rotor plane and to rotor speed (`drag_k`, 0.16 /s in a hover). That is what two recorded flights of multirotors this size show: 0.159 for [EuRoC's hexacopter](FLIGHT_LAB.md) and 0.162 for a PX4 quad.
- **Airframe drag** grows with the square of airspeed (`body_cda`).
- **Moments** follow from where those forces act: rotors above the centre of mass pitch the nose up in a headwind, rotation is damped, and speeding a rotor up turns the airframe the other way.
- **Battery voltage** caps the thrust: at 20 % charge the rotors give about three quarters of what a full pack does.
- **Power**, if `rotor_merit` is set: the battery drains by what the rotors do, pushing air down, climbing, beating drag and turning their own blades. Slow flight then costs less than a hover, as [makers' data sheets](FLIGHT_LAB.md#aircraft-from-a-data-sheet) say it does. By default the drain is `battery_drain_hover` plus `battery_drain_speed2` times speed squared.

[How well this model predicts recorded flights](FLIGHT_LAB.md#how-well-it-predicts-real-flights), including where others do better, is measured on two Crazyflies.

The flight controller is not told any of this. Its rate loop has an integral term that finds steady moments, and it corrects its thrust from what the accelerometer feels, as real autopilots do. The navigation filter's drag model has the airframe's part and the commanded rotor speed, like PX4's. The motor-failure detector learns the steady loads of the air, allows for the rotors' momentum, and wants to see the yaw kick of a rotor that stops.

What it changed when it became the default: a quad that has lost a rotor spins at about 12 rad/s where the simple drag let it reach 20, wind is harder to estimate because there is less drag to feel, and a helicopter overtaking a drone is met with the tracker that follows turns (`air_tracker = imm`) in `swarm_helo_patrol` and `swarm_air_picture`. The simple model is still there: `rotor_model = 0`.

`rotor_aero = 2` flies on [RotorPy](https://github.com/spencerfolk/rotorpy)'s rotors instead ([notice](../THIRD_PARTY_NOTICES.md)). Thrust goes with the square of rotor speed whatever the air does, less `rotor_climb_k` in a climb and plus `rotor_glide_k` in forward flight, and the motors lag in speed and not in thrust. PX4's Gazebo drones use the same equations, so an aircraft described for either flies the same here: [within 4 mm](BENCHMARKS.md#flight-physics) of them. RotorPy's `k_eta`, `k_d`, `k_z` and `k_h` become `thrust_to_weight`, `drag_k`, `rotor_climb_k` and `rotor_glide_k`: the last three per kilogram, for all rotors together and at hover speed. Its `k_flap` is the same moment as a greater `rotor_height_m`. These rotors do not lose thrust in a climb unless told to, which [real ones do](BENCHMARKS.md#flight-physics).

## Battlefield platforms

Constructive military simulations such as AFSIM model a battlefield as platforms on sides. The scenario key `platforms` adds them to a swarm (`include/kestrel/platform.hpp`). Each entry is `kind side speed` and a route: `tank red 5 550 -140 550 150` drives from (550, −140) to (550, 150) at 5 m/s and holds there; aircraft give an altitude above home with each point (`jet red 150 0 -2000 300 0 2000 300`). A route of one point is a parked platform.

| Kind | Domain | Top speed | DIS type (SISO-REF-010) | Weapon (notional) |
|---|---|---|---|---|
| `tank` | ground | 18 m/s | 1.1.*c*.1 tank | none |
| `apc` | ground | 20 m/s | 1.1.*c*.2 armoured fighting vehicle | none |
| `sam` | ground | 15 m/s | 1.1.*c*.28 air defence | 2 missiles, 600 m reach, 300 m/s, kill chance 0.5, 10 s reload |
| `jet` | air | 250 m/s | 1.2.*c*.1 fighter | none |
| `helo` | air | 80 m/s | 1.2.*c*.20 attack helicopter | none |

The figures are notional, chosen for a swarm's few-kilometre world; none is a real system's.

**Platform types.** As AFSIM's `platform_type` does, a scenario can field its own types derived from these kinds with `platform_types`, comma separated: `name base field value ...`. `speed` sets the type's top speed (0 to 400 m/s) and `dis` its full SISO-REF-010 entity type (kind.domain.country.category.subcategory.specific.extra, a platform in its base's domain), so a federate shows the exact model: `t90 tank speed 16 dis 1.1.0.1.2.3.0` then `platforms = t90 red 12 ...`. A type keeps everything else from its base. Its name goes in markings and events in place of the kind's, and a name may not shadow a built-in kind. Ground platforms keep to the terrain and slow on slopes, from full speed on the flat to a quarter at a 60 % grade, measured 5 m ahead, and turn on the spot at route points.

**Aircraft** fly at constant speed and turn no faster than their bank allows, rate = g·tan(bank)/speed, as AFSIM's air movers do: notionally 60° for `jet` (a 1.3 km radius at 150 m/s) and 30° for `helo` (160 m at 30 m/s). They climb or descend at up to 50 and 8 m/s. A route point counts as passed once the aircraft is inside its turn radius of it (fly-by), and it turns onto the next. At the end of its route a helicopter slows onto the last point and hovers; a jet circles it. Ending an entry with `loop` sends any platform back to its first point after the last, round and round: `helo neutral 30 450 -500 40 450 500 40 loop` flies a racetrack patrol.

**Units.** As VBS groups do, `units` fields a formation: `formation count spacing` and then a platforms entry, for example `wedge 4 40 tank red 4 600 -200 250 -200 ... loop`. The first vehicle leads along the route. The others, 2 to 12 in all, hold places in a `column` (one behind another), `line` (abreast, alternating right and left) or `wedge` (behind and to alternate sides), `spacing` metres apart, fixed to the leader's heading. Each drives toward its place at up to its kind's top speed, so the unit swings round at corners and closes up when the leader halts, then faces the leader's way. Members are ordinary platforms: tracked, sent over DIS and logged. A column holds rigid places too, so it cuts corners rather than following the leader's track. In `armor_platoon` three drones keep custody of a four-tank wedge patrolling a square over open ground: 77 to 86 % (mean 82 %) with JPDA over seeds 1 to 10, 80 to 88 % (84 %) with GNN.

By default the drones' detect-and-avoid track of an aircraft predicts a straight line. In `swarm_helo_patrol` a helicopter's racetrack crosses the survey lanes and every drone of the simple vehicle keeps clear (11.4 to 15.2 m at closest over seeds 1 to 10); with the default physics that straight line passes within 2 to 6 m, so the scenario now uses the tracker below. Lined up along a lane, the helicopter comes out of its turn onto a drone from behind, at 20 m/s closing speed. The track lags the turn, the conflict is seen late, and it passes within a few metres.

**Following a turn** (`air_tracker = imm`). Each drone then tracks an aircraft with an interacting multiple model filter: one model flies straight, one turns at a rate it estimates, and each look says which fits. In simulation it halves the velocity error in a helicopter's turn (5.6 to 2.8 m/s) and on the straight (1.8 to 0.8 m/s). While the aircraft is more likely turning than not, avoidance keeps clear of its arc and of every line it could straighten out onto. Checking only the full turn and the straight line is not enough: the helicopter does something in between, and an escape from both can lead straight into it.

`swarm_helo_patrol` with the racetrack moved north in 50 m steps from 50 to 800 m, 20 seeds each, 320 flights:

| `air_tracker` | Passes under 5 m | Under 8 m | Median closest pass |
| --- | --- | --- | --- |
| `line` | 58 | 63 | 18.3 m |
| `imm` | 5 | 8 | 21.6 m |

Six of the remaining eight are one place, where the helicopter flies straight and begins its turn about 60 m from a drone. No track of the past shows that; only a larger `avoid_radius` or `well_clear` leaves room for it. The graded alerts of `daa_alerts` still assume straight flight.

What the swarm does with them (the drones fly for blue):

- **Tracked vehicles.** In a track mission the non-blue ground platforms are the vehicles, in place of `ground_targets` (a scenario sets one or the other, at most six). Each is cued where it starts, 30 m out, with a speed prior of the fastest one's speed. Blue ground platforms are friendly and are not tracked.
- **Air picture.** Every aircraft platform is non-cooperative traffic, alongside the `intruder` key's aircraft (or a DIS federate's). Each drone keeps its own detect-and-avoid track of each one, with `daa_sensor` as for the intruder, and avoids them all; none gives way. `intruder_miss` is the closest any aircraft came to a drone, and `well_clear_lost` counts time out of well clear from any of them. In `swarm_air_picture` a helicopter patrol, a second helicopter and a jet overhead share a survey's sky: every drone tracks all three, every lane is flown, and the closest pass was 10.9 to 16.9 m over seeds 1 to 10.
- **Air defence.** A red `sam` fires at the nearest airborne drone within its reach whose line of sight from a radar 4 m up clears the terrain (60 % of the first Fresnel zone at 3 cm), unless a missile is already on its way to that drone. Then it reloads. The missile's flight time is set at launch from the range (range / 300 m/s), and on arrival it downs the drone with its kill chance, drawn from a stream of its own, or misses (`missile_missed`), after which the drone can be engaged again. An `air_defenses` circle still always hits, without a draw, so older scenarios replay as before. Neutral and blue SAMs never fire.

`swarm.json` gains a `platforms` list, each with its kind, side, missiles left and a 1 Hz track (t, north, east, altitude). The swarm metric `shot_down` counts drones downed, with `expect_shot_down_max` and `expect_shot_down_min` checks.

In `armor_column` the column drives south toward the launch pads at 3 m/s, 40 m apart, then turns east and back west; three drones track it with JPDA and road-constrained prediction. Over seeds 1 to 10 custody was 78 to 86 % (mean 83 %) and the SAM downed 1.2 drones on average (0 to 2). Swapping the SAM for a third APC gave custody of 82 to 86 % (mean 84 %) and no losses: one surviving drone covers a column this compact, so the escort costs drones, not custody. The drones know nothing of the SAM; threat-aware tasking is next on the [military simulation roadmap](MILITARY_ROADMAP.md).

## Threat-aware drones

In `armor_column` the drones know nothing of the SAM and lose 1.2 of 3 on average. With `threats = known` every drone is told where each red air defence is and how far it reaches, as an intelligence feed would tell it, and keeps out:

- **Moving no-fly zones.** Once a second each known air defence becomes a no-fly zone in every drone's mission: its reach plus `threat_margin` (default 100 m), plus as far as it drives in 30 s, so an envelope on the move does not sweep over a drone waiting at its edge. The existing A* planner routes round them and the safety monitor brakes before them. A mission now re-plans when one of its zones moves, not only when one appears or a goal changes (quietly: a `replan` event still marks only zones appearing or going).
- **Lookouts.** In a track mission a drone whose vehicle is inside an envelope watches it from the nearest point 50 m outside, on the vehicle's side. A drone inside an envelope, or at its edge, first flies straight out.
- **Stand-off camera.** From 700 m a downward camera (84 m across at 100 m) sees nothing. `camera = gimbal` points the camera at the drone's tasked track, where the drone believes the vehicle is, from where it believes it is. It detects at `detect_prob` out to half of `camera_range` (default 1000 m, slant), fading linearly to nothing at `camera_range`. A grazing look fixes a vehicle far less surely along the line of sight than across it: the angular error spreads along the ray by 1/sin(elevation), about six times at 600 m from 100 m up, and each detection's covariance now says so (a nadir camera keeps its round spread, so earlier scenarios replay unchanged). Over 3000 looks the errors average two in their own covariance's metric, as two degrees of freedom should.

`armor_column_aware` puts a column with a SAM at the rear 1.1 to 1.7 km north of the pads, coming south and then turning east, so the pads stay outside its envelope. Over seeds 1 to 10 (`--set` for the other rows):

| Threats | Camera | Custody | Drones lost |
|---|---|---|---|
| none | nadir, 80° | 64 % (55 to 67 %) | 1.2 (0 to 2) |
| known | nadir, 80° | 0 % | 0 |
| known | gimbal, 20°, 1 km | 49 % (44 to 78 %) | 0 |
| none | gimbal, 20°, 1 km | 60 % (32 to 85 %) | 1.2 (0 to 2) |

Knowing the threat alone saves every drone and loses the column; the gimbal keeps most of the custody from outside the SAM's reach. Losses with no threat knowledge are the same 1.2 with either camera because each missile's outcome comes from the SAM's own stream: the drones fly in either way. The threat picture is perfect and shared: no drone has to find the SAM first (the next section drops that). Overlapping envelopes are handled one at a time by the lookout and left to the planner beyond that.

## Radars and listening for them

With `sam_radar = 900 4` a red air defence no longer sees every drone in its reach. It has a search radar (`include/kestrel/emitters.hpp`), and with `threats = emitters` that radar gives it away. All figures are notional.

- **The radar** turns once every 4 s. One look sees a drone at 900 m half the time, on the same Swerling 1 curve as the drones' own radar (96 % at half that range, 0.2 % at twice it). Hills and buildings hide a drone, and so does ground clutter under 3° above the horizon. Two hits in three looks start a track, three misses end it, and only a tracked drone is fired on. For a drone with another radar cross-section, the range goes with its fourth root.
- **Silence.** `sam_blink = 8 52` is on the air 8 s and off it 52 s, over and over. `sam_cue = 800` keeps the radar silent until a red ground platform sees a drone within 800 m, and for 30 s after the last sighting. A silent radar holds no tracks.
- **Hearing it.** A radar's own signal reaches a receiver far stronger than its echo reaches the radar, so drones hear it out to `esm_range`, 3 km. Each turn a drone in the clear gets a bearing (3° 1σ) and a signal strength, and sends both over the swarm radio, with its losses and range. Each drone keeps its own picture from what it heard and was told.
- **Placing it.** The radar's power is not known, so one strength gives the range only to about 30 %. Flying straight at a radar, the bearing says nothing about range either, but how fast the strength grows does. Seven Kalman filters start at ranges from 0.55 to 1.8 times the first guess. Each tracks position, velocity and power together, and what is heard next decides between them. Over 400 simulated approaches a single drone flying straight in cuts the error from 524 m to 167 m in 100 s, and two drones 200 m apart, crossing, to 76 m. The error agrees with the covariance claimed each time.
- **Keeping out.** The no-fly zone is the one of `threats = known`, around the estimate, with 1.5σ of its doubt added. It is dropped after two minutes of silence. A track that no guess can square with what is heard starts again from there. The signal is taken to give the kind of air defence away, and so its reach.

`armor_column_emitters` is `armor_column_aware` with nobody told anything. Seeds 1 to 10, the first two rows without listening. "Placed to" is the mean error of the drones' estimates from a minute after each first heard the radar:

| Drones | Radar | Placed to | Custody | Drones lost |
|---|---|---|---|---|
| know nothing | always on | | 64 % (32 to 85 %) | 1.2 |
| told | always on | | 49 % (44 to 78 %) | 0 |
| listen | always on | 47 m | 43 % (33 to 67 %) | 0 |
| listen | 20 s on, 40 s off | 98 m | 33 % (16 to 69 %) | 0.1 |
| listen | 8 s on, 52 s off | 158 m | 19 % (0 to 44 %) | 0.1 |
| listen | on when a drone is seen within 800 m | 145 m | 32 % (17 to 44 %) | 0.1 |

Listening does nearly as well as being told. Silence works for the red side: the drones hold further off for want of a good fix, and now and then one flies into reach.

`swarm.json` gains a `threat_picture` list, one entry for each drone and radar it knows of, with a 1 Hz track (t, north, east, 1σ in metres). The events `radar_heard` and `radar_track` mark a drone finding a radar and a radar finding a drone. Left out: telling two radars apart by their signals (each is known by its own), bearings that arrive late under `comm_latency`, false tracks, and jamming.

## Military simulations over DIS

`kestrel_dis` runs a swarm scenario on a DIS network, the Distributed Interactive Simulation protocol (IEEE 1278.1-2012, protocol version 7) that VBS4, MAK VR-Forces, AFSIM and most military training simulations speak, so they see Kestrel's drones and Kestrel's drones see their entities. It only speaks Entity State PDUs.

```bash
./build/kestrel_dis scenarios/track_vehicles.cfg --send 192.168.1.255:3000 --listen 0.0.0.0:3000 --exercise 1 --site 12 --application 1
```

**Outbound.** Every drone sends a 144-byte Entity State PDU (no articulation records) at `--rate` (default 5 Hz) to `--send` (default 127.0.0.1:3000; a broadcast address works, the socket has `SO_BROADCAST`). Each drone has entity ID site.application.*i* (*i* = 1, 2, ... in drone order), force Friendly, and the marking `KESTRELi`. Its entity type is the SISO-REF-010 *Enumerations for Simulation Interoperability* platform / air / United States / category 50, unmanned air vehicle: 1.2.225.50.0.0.0. `--entity-type` replaces it with a specific airframe's enumeration. The PDU carries the truth. NED is placed on the earth at `--origin` (default: the scenario's `utm_origin`) through the same flat-earth latitude and longitude Remote ID uses, then WGS-84 geodetic to ECEF. Velocity and acceleration are rotated into ECEF at the drone's own latitude and longitude. Orientation is the DIS z-y-x Euler angles (ψ, θ, φ) of the body-to-ECEF rotation: a level drone facing north at 0° N 0° E has θ = −90°. Dead reckoning is algorithm 5 (FVW: constant world-frame velocity and acceleration), so a receiver extrapolates between PDUs. Timestamps are DIS relative time: simulated seconds past the hour in units of 3600 s / 2³¹. A downed drone's appearance says destroyed. The scenario's [platforms](#battlefield-platforms) follow the drones, numbered on after them in scenario order, each with its kind's entity type, its side as the force (blue Friendly with country 225, red Opposing and neutral Neutral with country 0, other), its velocity and the heading it last moved on, and a marking of its kind and number (`TANK4`, `SAM7`).

**Inbound.** Entity State PDUs arriving on `--listen` (default 127.0.0.1:3000) are read if they are whole (versions 5 to 7 share the layout), have finite numbers, belong to the same exercise, and come from another site or application. Each is converted back to NED and dead-reckoned from when it arrived: position plus velocity times elapsed time, plus half the acceleration for the world-frame algorithms 4 and 5. An entity is dropped 12 s after its last PDU (DIS's default 5 s heartbeat times its 2.4 timeout multiplier). Air platforms (kind 1, domain 2) become the scenario's non-cooperative intruder: the one nearest a flying drone, re-placed every step, which the drones see only through their own detect-and-avoid sensor tracks and avoid as they avoid any intruder. While no federate flies one, the scenario's own `intruder` stands. The scenario's aircraft [platforms](#battlefield-platforms) are tracked beside it. Land platforms (kind 1, domain 1) not of force Friendly take the places of a track mission's ground vehicles in entity ID order, up to its vehicle count (`ground_targets`, or its non-blue ground platforms); friendly ones are the drones' own side and are ignored; a vehicle no camera has yet seen is cued where the federate says it is. The drones still find and track them through their own cameras and tracker. Other kinds (life forms, munitions, sensors) are ignored. `SwarmWorld::setIntruder` and `SwarmWorld::placeVehicles` are the only hooks into the swarm. Without a federate, `kestrel_dis` flies a scenario exactly as `kestrel_swarm` does, byte for byte in `swarm.json`.

It writes `swarm.json` and `dis.csv`, one row per PDU sent or received with its NED position. It is paced at `--speed` times real time (default 1; 0 runs flat out). A federation runs at 1, since remote entities are dead-reckoned on Kestrel's clock.

**Checked.** A C++ test encodes an Entity State PDU and compares it byte for byte with one worked by hand from the standard (header, big-endian fields, 144 bytes). It decodes it back and rejects truncated, other-type, other-version, over-long and NaN PDUs. It checks timestamps and WGS-84 against the semi-axes, and that ψ, θ, φ rebuild the body-to-ECEF rotation. A pytest runs `kestrel_dis` over loopback UDP. It decodes every PDU with its own WGS-84 code and checks each converts back to the drone's logged position within 3 cm, and cross-checks one with the `opendis` package when that is installed. It also plays a federate, sending an aircraft, two ground vehicles and four entities to be ignored (another exercise, Kestrel's own site and application, a life form, one at the centre of the earth): the accepted three come in within 1 cm of where they were sent, and the drones' sensors track the aircraft. A third test checks the byte-for-byte replay against `kestrel_swarm`.

## Embedded build and hardware-in-the-loop

The filter was written for embedded use from the start: fixed-size Eigen matrices, a preallocated delay buffer, and no allocation after construction. Three checks hold it to that:

- **Benchmark gate.** `kestrel_bench --json` reports time, allocations and accepted calls. CI fails on a heap allocation, a rejected valid measurement or an accepted GPS outlier. Earlier timings mostly measured rejection, so they cannot establish a speed change for accepted updates.

  Median microseconds per call across seven runs on an Intel Core Ultra 9 285, Windows x64, MSVC 19.44 Release, 2026-12-28. Each call starts from a copy of the same 64-step filter state. Copying falls outside the timers and allocation counts. The delayed visual odometry (VO) observation comes from step 48.

  | Filter | Predict (200 Hz) | GPS update | VO update | VO 80 ms late | Drag update | GPS rejection |
  | --- | ---: | ---: | ---: | ---: | ---: | ---: |
  | ESKF | 0.56 | 1.26 | 1.30 | 6.68 | 1.07 | 0.62 |
  | Iterated ESKF | 0.46 | 2.67 | 2.75 | 8.25 | 2.20 | 0.64 |
  | UKF | 8.16 | 5.62 | 5.83 | 137.56 | 5.57 | 4.83 |
  | Invariant EKF | 2.33 | 2.96 | 2.98 | 37.67 | 2.74 | 0.64 |

  All 24 cases recorded zero heap allocations during the measured operation. All valid readings passed and all outliers failed. Each case ran 5,000 calls (500 for UKF), with one fifth as many for delayed VO.

- **Cross-compile.** CI builds the device firmware with `arm-none-eabi-g++` for a Cortex-M7 (`-mcpu=cortex-m7 -mfpu=fpv5-d16`), with `EIGEN_NO_MALLOC` so any hidden heap use fails at run time, and reports its size. It builds it a second time in single precision (`-DKESTREL_SCALAR=float`, `-mfpu=fpv5-sp-d16`) for parts whose FPU has no double precision.
- **Single precision.** The navigation code's number type is `kestrel::Scalar`, double unless `KESTREL_SCALAR=float`. `kestrel_tests_f32` builds the filters and the device firmware in float and runs the same Monte Carlo consistency test as the double build: 20 runs of a 90 s banked, climbing circle with a 30 s GPS outage, truth simulated in double. Every filter's mean NEES over position, velocity and attitude matches double to within 0.05 (ESKF 8.01, iterated ESKF 8.02, UKF 7.92, IEKF 8.40, ideal 9), and the covariance stays symmetric and positive definite. The Joseph-form update was enough; no square-root or UD factorisation was needed.
- **Serial protocol and HIL.** [`firmware/`](../firmware) defines COBS-framed messages with CRC-16 (IMU, GPS, baro, mag, VO in; estimates out). `kestrel_hil_feed` scripts a flight and writes the sensor stream plus the desktop filter's reference estimates. The HIL test pipes the stream through the device (the host build in CI, or a board over a serial port with `--port`) and requires its 900 estimates to match the desktop filter exactly. They do, to 0.0 m. A second test corrupts frames and checks the device drops them and recovers. A fuzzer feeds the device random bytes.

Board integrations supply UART functions through the hardware abstraction layer. These override the weak stubs in the repository. The serial protocol results above come from the CI host build.

## Dashboard

The [Monte Carlo tab](https://kestrel-autonomy.com/live/#monte-carlo) in the live station loads the latest published batch on demand. Choose a scenario and seed in Run explorer, compare two runs, or open Scenarios and Studies for the full tables. **3D** over the flight path flies all 20 seeds at once over Mission Bay, as a drone of the hangar that you choose: the picked seed with its true path, its estimate and the 3-sigma circle round it, the others with their numbers, and failed ones in red. The paths are the simulator's, once a second. How each drone leans is worked out from its motion, and the simulator flew over ground of its own, mostly flat, not over the real one in the picture. Copy the browser URL to share a run. Opening this tab pauses the current simulation and keeps your draft plan.

<p align="center">
  <img src="assets/dashboard-overview.png" alt="Dashboard overview: 500 of 500 runs passing across 25 scenarios and 20 seeds, average NEES 3.01, worst drift without GPS 6.5 m, lost-link decision 3.0 s, geofence margin 15.4 m, a link to the live ground station, and the scenario table" width="900">
</p>

<p align="center">
  <img src="assets/dashboard-explorer.png" alt="Run explorer for the GPS-and-VO-loss scenario: top-down flight path with truth and estimate diverging after the return-home decision and a playback slider, position error growing inside the 3-sigma bound, and a behavior-tree timeline aligned with GPS and VO outages" width="900">
</p>

<p align="center">
  <img src="assets/dashboard-studies.png" alt="Study panels: every multi-drone scenario (lanes done, drones completing, closest approach, worst navigation error, ranges fused, tracking custody); the learned pilot against the hand-written rules; and the EuRoC real-data table, including rows flown on real stereo visual odometry" width="900">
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
| Every multi-drone scenario | Lanes done, drones completing, closest approach, worst navigation error, ranges fused and tracking custody, side by side, so feature-on and feature-off pairs show the feature's effect. |
| Learned pilot | Hand-written rules, the learned policy and the shielded policy on the same held-out flights. |
| Filter variants | ESKF, iterated ESKF, UKF and invariant EKF on the two hardest scenarios (consistency, RMSE, worst error), plus the benchmark timings and allocation counts. |
| Sensitivity heatmap | Worst drift without GPS against outage length (60–240 s) and VO bias (0.05–0.35 m/s). |
| Real flight data | The EuRoC replay results: datasheet and inflated IMU noise, synthetic and real stereo-VO velocity. |

Light and dark themes follow the system setting, with a toggle. The three series colors pass colorblind-safety checks in both themes. Every chart has a legend and hover readouts, the time charts and timeline also work from the keyboard, and the tables carry the same information without relying on color.

## Testing

| Layer | What it checks | Where |
| --- | --- | --- |
| C++ unit tests (GoogleTest) | Map matching (finds the truth from a wrong prior with honest uncertainty; refuses water and a badly turned image; samples an atlas photo where the ground station draws it; on the Mission Bay photo refuses water and uniform ground, with no false fix), deck-motion prediction (predicted quiet spells are really quiet), the precision-landing camera (its cone, range and detection rate, beacon and tag fixes, a tag's error growing with distance) and its target filter learning a moving deck's velocity, plug-in skills (registry checks, pattern geometry, a bad request refused in a closed-loop run), stale lane claims ignored, drifting search targets. Behavior-tree semantics and preemption. Live sessions: an exported session replays bit for bit, rewind replays the earlier actions, restoring the nearest checkpoint equals a replay from the start (also after branching from it), a refused action changes nothing. A run copied mid-flight (behavior tree mid-sequence, plug-in skill, ship, terrain navigator, spoofing reference filter, cameras) flies on bit for bit. Reciprocal avoidance (head-on pair, six-way swap, a vehicle at another altitude left alone, an intruder known only from a track cleared head-on), jam-aware routing, an in-progress lane kept against an idle bidder, the moving-vehicle Kalman filter, identity-free association through a crossing and a turn, a second track on one vehicle released, and tasking, the battery's sag, self-heating and the charge a cold pack locks away, the battery's sag, self-heating and the charge a cold pack locks away, a thrust limit that gives up sideways acceleration before height and the motor lag, the tail-sitter's attitude on the pad and on the wing and a gyro that accounts for every turn through repeated transitions, and learned or outside contingency decisions. A* routes (including goals just outside a zone's margin) and safety-monitor interventions, including a vehicle that starts inside a zone and a wing that turns away from the fence, toward the side that stays clear longer; CBBA convergence, outbidding, re-auction; repeated ranges to one anchor that no longer collapse the covariance; a relay that announces itself so no second drone flies out, and one sent out before a predicted split so nobody is presumed lost; camera footprint, geolocation error propagation, track confirmation, merging and separation. For ESKF, IESKF, UKF and IEKF: gating, delayed-equals-on-time fusion (also with two different delays), covariance symmetric and positive definite after mixed updates. Plus Kalman gain by hand, UKF = KF on a linear measurement, every Jacobian against finite differences, the invariant EKF's transition against finite differences and its yaw staying unobservable on GPS alone, sparse = dense covariance propagation, spoof CUSUM (quiet on honest data, catches a slow walk), sensor isolation and re-admission, stuck-sensor detection, the backup heading (found from any start with honest uncertainty, never claimed in a hover), terrain particle filter convergence, the terrain plane fit and a laser height pulling the estimate uphill, closed-loop runs, and bit-for-bit replay, also with seeds run side by side on a thread pool. The binary telemetry log round-trips and matches the CSV, and its diff finds a planted divergence at the right step and field. | [`tests/`](../tests) |
| Scenario regression (pytest) | Every scenario × seed meets its `expect_*` lines; every scenario's ensemble NEES stays in bounds; the iterated ESKF, UKF and invariant EKF meet the same expectations; the simulator rejects unknown scenario keys. | [`tools/tests/`](../tools/tests) |
| Fault combinations (pytest) | The simulator accepts every fault in the catalogue at both ends of its range; faults that do not fit are skipped; a right return home or landing in place survives; an interaction is told from a fault that fails alone; results repeat and a written scenario reproduces its failure. | [`tools/tests/test_combos.py`](../tools/tests/test_combos.py) |
| Failure investigator (pytest) | It finds one planted cause among harmless conditions, tells two outages that are both needed from two that are each enough, blames nothing when a check only expects a reaction, does not call a condition that tipped one seed a cause, and writes a smallest scenario that fails alone. | [`tools/tests/test_investigate.py`](../tools/tests/test_investigate.py) |
| Air traffic and UTM (GoogleTest, pytest) | Geodetic round trip; BlueSky-style conflict times for head-on, crossing (closest point of approach), height-separated, time-separated and climbing legs, and the timing buffer; first-come-first-served deconfliction keeps the first filer, re-altitudes or delays the rest, and refuses past the maximum delay; OpenSky-style CSV parsing (empty fields, bad files); ADS-B In drop rate, 25 ft altitude steps and expiry; Remote ID field encoding and accuracy categories. Every UTM scenario meets its expectations; the committed traffic sample is the generated one; without deconfliction flights and traffic come close; ADS-B drops about its share and a drone avoids the traffic it hears; Remote ID is 1 Hz per drone and its declared accuracy holds 95 % of the time. | [`tests/test_utm.cpp`](../tests/test_utm.cpp), [`tools/tests/test_utm.py`](../tools/tests/test_utm.py) |
| Studies (GoogleTest) | Sobol indices match the Ishigami function's analytic values and an additive model's; rows with a missing metric are dropped; over 40 random seeds, importance sampling averages to a known 10⁻⁴ failure probability and its 95 % intervals cover it; the Wilson interval stays sane with no failures; the failure search finds one, and the scenario it writes reproduces it; experiment files, tables and bootstrap intervals; one thread or four give the same search. | [`tests/test_study.cpp`](../tests/test_study.cpp) |
| Metric logic (GoogleTest) | NEES, glitch and outage windows, vehicle custody, early alarms, fences and expiring zones, reassigned lanes, margins, unknown and unreadable rules, ensemble NEES bounds, and that scoring leaves a flight unchanged. | [`tests/test_scoring.cpp`](../tests/test_scoring.cpp) |
| Results in Python (pytest) | NEES of recorded flights with cross-covariance, window parsing, the dashboard's report and its parts, and that a crash or timeout in a batch is pinned on the flight that caused it. | [`tools/tests/test_metrics.py`](../tools/tests/test_metrics.py) |
| Real data, learning, HIL, export, traceability (pytest) | EuRoC replay accuracy and consistency, with synthetic and real stereo VO (skipped until the data is fetched), and the streaming ZIP reader; the Gymnasium environment passes Gymnasium's checks, its rewards add up to the episode score, and the shielded policy never comes down away from home; device estimates equal the desktop filter's, corrupted frames are dropped; MCAP topics, counts and NED-to-ENU; the requirements table resolves. | [`tools/tests/`](../tools/tests) |
| CI | Build with warnings on, run both suites and the allocation gate, fly 440 Monte Carlo runs plus the studies, deploy the dashboard. | [`ci.yml`](../.github/workflows/ci.yml) |
| Quality CI | Clang build and tests (`ci.yml` has the GCC ones); clang-tidy (warnings are errors); 60 s of libFuzzer per target; Cortex-M7 cross-compile. | [`quality.yml`](../.github/workflows/quality.yml) |
| After-merge CI | The slowest checks, on `main` only: MSVC and AppleClang builds; the learned pilot, and an aircraft fitted to a real flight, which need PyTorch and a downloaded log; ASan + UBSan over the C++ tests; coverage (91.6 % of lines, 95.7 % of functions in `src`, `include`, `apps` and `firmware`). | [`after-merge.yml`](../.github/workflows/after-merge.yml) |
| ROS 2 CI | Build in `ros:jazzy`, fly the survey over ROS topics with `launch_testing`, build the PX4 bridge against `px4_msgs`. | [`ros2.yml`](../.github/workflows/ros2.yml) |
| PX4 SITL CI | Build PX4 v1.15.4, exporting the barometer and SIH's ground truth over DDS, and the XRCE-DDS agent; have PX4's SIH simulator take off on GPS, fly a lawnmower with GPS denied on Kestrel's estimate and land; score Kestrel and EKF2 against SIH's truth. | [`px4.yml`](../.github/workflows/px4.yml) |
| Live ground station CI | Build the WebAssembly module with `emcmake` and smoke-test a session (commands, behavior tree, export, rewind) in Node. | [`ci.yml`](../.github/workflows/ci.yml) |
| Regression report (pull requests) | Build the base branch and the pull request, fly every scenario with both on the same seeds, and post which scenarios gained or lost a passing seed and which headline metrics moved more than 10 % to the job summary. | [`compare.py`](../tools/kestrel_tools/compare.py), [`ci.yml`](../.github/workflows/ci.yml) |

The scenario suite uses 5 seeds by default to keep CI quick. The swarm test runs 3 seeds (`KESTREL_SWARM_SEEDS`). Set `KESTREL_SEEDS=20` for a heavier run. At the defaults about 250 Python tests pass. The skipped ones are the consistency check on scenarios that declare none, and the real-data and learned-pilot tests until their data or module is built.

## Requirements and traceability

[`docs/REQUIREMENTS.md`](REQUIREMENTS.md) lists the requirements across navigation, integrity, mission, planning and assurance, electronic warfare, swarm, perception, verification and software. Each one names what verifies it: GoogleTest cases, pytest tests, scenarios (whose `expect_*` rules run on every seed) or CI jobs. For example:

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
| Harness | Python 3.10+, NumPy, PyYAML, mcap, Gymnasium, pybind11, OpenCV (stereo VO only) |
| Browser | Emscripten (WebAssembly), Canvas 2D, no framework |
| Robotics | ROS 2 Jazzy (rclcpp, launch_testing), px4_msgs, Foxglove (MCAP) |
| Embedded | arm-none-eabi-g++ (Cortex-M7), COBS + CRC-16 framing |
| Quality | AddressSanitizer, UBSan, clang-tidy, gcovr, libFuzzer |
| Dashboard | Vanilla JavaScript, inline SVG and canvas, no build step |
| CI/CD | GitHub Actions, Cloudflare Workers |

```text
.
├── apps/kestrel_sim.cpp        # CLI: run one scenario, write telemetry/events/summary
├── apps/kestrel_swarm.cpp      # CLI: multi-drone search, write swarm.json
├── apps/kestrel_study.cpp      # CLI: failure search, sensitivity, failure probability, experiments
├── apps/kestrel_utm.cpp        # CLI: operators' flights, deconfliction, ADS-B, Remote ID -> utm.json
├── apps/kestrel_replay.cpp     # CLI: run the filter on a real EuRoC IMU log
├── apps/kestrel_bench.cpp      # Filter timings; fails if the hot loop allocates
├── apps/kestrel_hil_feed.cpp   # Scripted flight -> sensor frames + reference estimates
├── apps/kestrel_mavlink.cpp    # PX4 simulator endpoint (MAVLink HIL in lockstep); --autopilot: missions and commands from a GCS
├── apps/kestrel_pilot.cpp      # Kestrel flying another autopilot (PX4, ArduCopter) over MAVLink
├── apps/kestrel_dis.cpp        # a swarm on a DIS network: Entity State PDUs out, federates' entities in
├── apps/kestrel_live_wasm.cpp  # C interface to LiveSession, compiled to WebAssembly
├── apps/kestrel_py.cpp         # pybind11 module: one flight, stepped from Python
├── firmware/                   # Serial protocol (COBS, CRC-16), device loop, host and MCU mains
├── fuzz/                       # libFuzzer targets: scenario parser, device serial input
├── ros2/kestrel_ros/           # ROS 2 nodes, PX4 bridge, launch file, launch test, PX4 SITL check
├── cmake/Quality.cmake         # Sanitizer, coverage and fuzzing options
├── include/kestrel/
│   ├── autonomy_api.hpp        # Plug-in skill interface (versioned) and registry
│   ├── avoidance.hpp           # Reciprocal velocity obstacles
│   ├── bt.hpp                  # Behavior-tree engine
│   ├── commander.hpp           # Mission Commander: typed orders and the survey that meets an objective
│   ├── config.hpp              # key = value scenario parser
│   ├── formation.hpp           # Leaderless formation flight: shapes, and each drone's own part
│   ├── gnss.hpp                # Pseudorange GNSS: satellites and orbits, least squares, RAIM
│   ├── integrity.hpp           # Sensor health, stuck detector, spoofing CUSUM, and which sensor is to blame
│   ├── live.hpp                # LiveSession: a run an operator can change, export and rewind
│   ├── mapnav.hpp              # Ground texture or atlas photo, camera image, map matching
│   ├── visual_odometry.hpp     # Corners, tracks and the camera's velocity from two pictures
│   ├── camera_flight.hpp       # Frames made from a real aerial photo, and flying on them
│   ├── mission.hpp             # Mission tree, contingency rules (or a learned policy), controller
│   ├── nav.hpp                 # State layout, propagation, measurement models, Jacobians
│   ├── nav_filter.hpp          # NavFilter base (gating, delay replay), Eskf, Ukf, Iekf
│   ├── yaw_estimator.hpp       # Heading from the IMU and GPS velocity, without a compass
│   ├── patrol.hpp              # V-BAT Sim: the night patrol
│   ├── perception.hpp          # SAR camera, geolocation, multi-target tracker
│   ├── planner.hpp             # No-fly zones, jammer cost layer, A* with shortcutting
│   ├── rescue_picture.hpp      # The people a rescue has found, from several aircraft and sensors
│   ├── safety.hpp              # Runtime safety monitor (simplex)
│   ├── ship.hpp                # Ship and deck motion, autoregressive deck-motion predictor
│   ├── landing_target.hpp      # Precision-landing camera (IR-LOCK, AprilTag), relative target filter
│   ├── scenario.hpp            # Typed, validated scenario
│   ├── sensors.hpp             # Sensor error model (overridable per scenario)
│   ├── simulation.hpp          # AgentSim: closed loop truth -> sensors -> filter -> autonomy
│   ├── sortie.hpp              # Ukraine Sim: an aircraft flown by hand, and the V-BAT's strike
│   ├── swarm.hpp               # CBBA, SwarmWorld: cooperative localization, beacons, tracking
│   ├── terrain.hpp             # Procedural terrain, local terrain planes and the terrain-matching particle filter
│   ├── tracking.hpp            # Ground traffic, vehicle Kalman filter, information-gain tasking
│   └── vehicle.hpp             # Truth dynamics: drag, wind, tail-sitter attitude, sensors
├── src/                        # Implementations of the above, a folder for each domain; the headers stay together, as plug-ins include them
│   ├── core/                   # Configuration files, SHA-256
│   ├── world/                  # Ground, buildings, cities, ships, other platforms, and the software camera that draws them
│   ├── vehicle/                # How an aircraft flies: rotors, propellers, wind, motor faults
│   ├── sensors/                # What the instruments say of the truth, and how they fail
│   ├── navigation/             # Where the drone is: the filters, GNSS, jamming, odometry, map matching
│   ├── perception/             # What else is there: detections, tracks, emitters
│   ├── planning/               # How to get there: routes, trajectories, found obstacles, places to land
│   ├── mission/                # What to do next: behavior tree, skills, orders, safety monitor
│   ├── swarm/                  # Several aircraft: task sharing, formation, avoidance, traffic
│   ├── comms/                  # Links and other systems: MAVLink, DIS, radio budget, telemetry
│   ├── simulation/             # The closed loop: scenarios, flights, scores, studies, live sessions
│   └── pages/                  # The engines behind the web simulators
├── tests/                      # GoogleTest unit and closed-loop tests
├── scenarios/*.cfg             # 43 scenarios, each with its own expectations
├── tools/kestrel_tools/
│   ├── runner.py               # Run the simulator and kestrel_study, load their output and scores
│   ├── metrics.py              # Error and NEES of recorded flights, for the charts
│   ├── atlas.py                # Decode the atlas sites' photos for map_source = atlas:<site>
│   ├── dashboard.py            # Monte Carlo suite and studies -> site/
│   ├── contingency.py          # Gymnasium environment, cross-entropy training, rules vs learned
│   ├── euroc.py                # Stream one EuRoC sequence (IMU, cameras); score the replay
│   ├── combos.py               # Combine faults and find the combinations that break the autonomy
│   ├── faults.py               # Every single sensor fault, and what is survived and noticed
│   ├── investigate.py          # Which condition made a flight fail, and the smallest scenario that still does
│   ├── hil.py                  # Drive the device over serial, compare with the desktop filter
│   ├── utm.py                  # Synthetic ADS-B sample, kestrel_utm runs and their expectations
│   ├── mcap_export.py          # Run -> MCAP for Foxglove
│   ├── stereo_vo.py            # Stereo visual odometry on EuRoC's cameras
│   └── trace.py                # Requirements traceability checker
├── tools/tests/                # pytest suites
├── dashboard/                  # Home page and Monte Carlo results (copied into site/)
├── dashboard/live/             # The live ground station page (site/live/)
├── dashboard/live/shaders/     # Every shader, in GLSL; tools/shaders.ts makes the modules that the pages import
├── models/                     # Trained contingency policies
├── docs/DESIGN.md              # Filter equations, Jacobians, design decisions
├── docs/REQUIREMENTS.md        # Requirements, each traced to what verifies it
├── docs/results/               # Real-data and learned-pilot results shown here and on the dashboard
├── docs/foxglove/              # Foxglove Studio layout
└── .github/workflows/          # ci.yml (tests, WebAssembly, dashboard), quality.yml, after-merge.yml, ros2.yml, px4.yml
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

On Windows with Visual Studio, add `--config Release` to the build command and `-C Release` to `ctest`. The simulator ends up at `build/kestrel_sim.exe` either way, which is where the Python harness looks. Set `KESTREL_SIM` to the exact simulator executable to select a different build. The runner looks for its companion binaries in the same directory and reports missing files.

### Run one scenario

```bash
./build/kestrel_sim scenarios/gps_vo_loss.cfg --seed 3 --out runs/demo
./build/kestrel_sim scenarios/nominal.cfg --set gps_outages=60-200 --set fence_radius=300
```

Each run writes `telemetry.csv` (10 Hz truth, estimate, covariance, sensor flags, active behavior), `events.csv` (every decision and sensor change) and `summary.json`.

For a Monte Carlo batch, `--seeds` takes a comma-separated list of unsigned integers or inclusive ranges. Each seed must occur only once. Use `--seed` for a single run. The optional `--threads` sets a positive pool size and defaults to the number of cores. Each seed goes to its own folder, `runs/sweep/<seed>/`, with the same files a single run writes:

```bash
./build/kestrel_sim scenarios/gps_denied_survey.cfg --seeds 1-20 --threads 8 --out runs/sweep
./build/kestrel_sim scenarios/gps_denied_survey.cfg --seeds 1-20 --out runs/sweep --check   # and score them against its expect_ lines
```

Runs share no mutable state (each has its own seeded RNGs, filters and map), so the batch is bit for bit the same at any thread count.

`--log` also writes `telemetry.klog`: the CSV's columns at full precision plus the filter's whole covariance diagonal, the guidance mode, the active behavior and the events, per 10 Hz step, behind a versioned header (layout in [`telemetry_log.hpp`](../include/kestrel/telemetry_log.hpp)). `kestrel_logdiff` compares two of them and names the first step and field that differ by more than `--tol` (exit 1), which pins down where a code change or a different setting first changes a flight:

```bash
./build/kestrel_sim scenarios/nominal.cfg --seed 3 --log --out runs/a
./build/kestrel_sim scenarios/nominal.cfg --seed 3 --log --out runs/b --set gps_outages=100-110
./build/kestrel_logdiff runs/a/telemetry.klog runs/b/telemetry.klog --tol 1e-6
# first divergence at record 1000 (t = 100 s): ex = 141.912023 vs 141.92313
```

### Build the dashboard

```bash
npm ci && npm run build     # the pages' TypeScript and shaders, compiled into build-web/
PYTHONPATH=tools python -m kestrel_tools.dashboard --seeds 20
```

The command writes the report and exits with status 1 if a single flight, ensemble or swarm fails its scenario checks. CI publishes only after a successful run.

Open `site/monte-carlo.html` directly for the standalone results, or serve `site/` over HTTP for the full station. On Windows PowerShell, set `$env:PYTHONPATH = "tools"` first.

### Other tools

```bash
./build/kestrel_bench --json                                   # filter timings, allocations and acceptance counts
./build/kestrel_mavlink --gcs 127.0.0.1:14550                  # then start PX4 SITL: PX4_SYS_AUTOSTART=10016 build/px4_sitl_default/bin/px4
./build/kestrel_mavlink --autopilot                             # then open QGroundControl: plan, arm, start the mission
./build/kestrel_mavlink --autopilot --signing-key gcs.key       # the same, MAVLink 2 signed: gcs.key holds 64 hex digits, the same key as the GCS's
./build/kestrel_pilot --connect udpin:127.0.0.1:14540 --plan survey.cfg --check   # fly PX4 or ArduCopter: docs/FLIGHT_LAB.md
./build/kestrel_dis scenarios/track_vehicles.cfg               # DIS Entity State on UDP 3000: point VBS4 or VR-Forces at it
./build/kestrel_hil_feed --out runs/hil && PYTHONPATH=tools python -m kestrel_tools.hil --feed runs/hil
PYTHONPATH=tools python -m kestrel_tools.trace                 # requirements traceability
PYTHONPATH=tools python -m kestrel_tools.contingency bench     # batched VectorEnv vs one env at a time (needs -DKESTREL_PYTHON=ON)
PYTHONPATH=tools python -m kestrel_tools.flightlog flight.ulg --imu-noise-scale 1 64   # replay a PX4 .ulg or ArduPilot .bin against its own EKF
colcon build --base-paths ros2 && colcon test --base-paths ros2   # in a ROS 2 Jazzy environment
cmake -S . -B build-asan -DKESTREL_SANITIZE=ON                 # GCC or Clang
emcmake cmake -S . -B build-wasm -DKESTREL_BUILD_TESTS=OFF && cmake --build build-wasm --target kestrel_live
npm run build && PYTHONPATH=tools python -m kestrel_tools.dashboard --live-only # site/live: the ground station page
npm run typecheck && npm test                                  # type-check and run the TypeScript tests (tools/tests/*.test.ts)
```

The live page loads `kestrel_live.wasm` with `fetch`, so serve `site/` over HTTP (for example `python -m http.server --directory site`) rather than opening it from disk.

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

The Python runners score the effective scenario after applying `--set` overrides in order. GPS outage time counts the elapsed intervals with GPS unavailable, including any partial final interval.

`landing_error` is `null` until the mission finishes with confirmed ground or deck contact. Both landing distance and 3σ checks fail without a landing. For rotor and ground-effect simulations, the controller reduces thrust during the final settling interval on land to prevent hovering just above the pad.

If no drone is airborne while the intruder is present, the configured `intruder_miss` and `well_clear_lost` measurements are `null` and fail their checks. An alert level that no aircraft raised has no lead time, so its `expect_*_lead_min` fails too. A measured zero remains valid. Only approved air traffic plans with an actual change of altitude or departure time count toward `expect_utm_changed_min`.

| Key | Default | Meaning |
| --- | --- | --- |
| `duration`, `altitude`, `cruise_speed` | 600 s, 40 m, 10 m/s | Run length and flight profile. With `safety_monitor` on, altitude and waypoint heights start at 8.5 m: the monitor holds 8 m |
| `imu_profile` | `default` | `rotors` selects the [RotorS ADIS16448 sensor model](RECORDINGS.md#simulating-imu-drift), `mems` the [errors a datasheet's noise leaves out](#realistic-imu-errors). Explicit IMU settings override the profile. |
| `imu_noise_scale` | 1 | The filters' IMU noise is this many times the simulated IMU's (1 to 1000) |
| `accel_scale`, `gyro_scale`, `imu_misalign` | 0, 0, 0° | 1σ scale error of each axis (a fraction) and tilt of each sensing axis |
| `accel_temp`, `gyro_temp`, `imu_warmup` | 0 m/s², 0 rad/s, 0 °C | 1σ bias drift per °C, and how far the board warms up |
| `vib_accel`, `vib_gyro`, `vib_freq` | 0 m/s², 0 rad/s, 90 Hz | Rotor vibration, RMS on each axis at hover thrust, and the rotors' speed there |
| `accel_range` | 0 (never) | m/s² at which the accelerometer saturates |
| `survey`, `survey_spacing` | `100 -150 400 150`, 60 m | Survey rectangle (north0 east0 north1 east1) and row spacing |
| `fence_radius` | 800 m | Circular geofence around home |
| `battery_start`, `battery_reserve`, `battery_critical` | 100, 12, 6 % | Battery model and thresholds |
| `link_timeout`, `nav_sigma_max` | 3 s, 25 m | Contingency thresholds |
| `gps_outages`, `vo_outages`, `link_losses` | none | Time windows such as `40-280, 400-420` |
| `gps_glitches`, `gps_glitch_offset` | none, 80 m | Windows in which GPS reports a position offset north |
| `gps_spoofs`, `gps_spoof_rate` | none, 0.5 m/s | Windows in which GPS walks east |
| `gps_jammers`, `gnss_jamming`, `gps_jammers_known` | none, 0, 1 | Jammers as circles `north east radius[@from[-until]]`; 1 lets them [fade with distance and behind hills](#gps-jamming-by-signal-strength), with `gnss_pseudorange = 1`; 0 tells the drones of none, so that they have to [find them](#finding-the-jammer) |
| `gnss_pseudorange`, `gnss_satellites`, `gnss_range_sigma`, `raim` | 0, 8, 1 m, 1 | Pseudorange-level GNSS with RAIM instead of a noisy position |
| `gnss_tight`, `gnss_rate_sigma` | 0, 0.05 m/s | Tightly coupled GNSS: the filter fuses pseudoranges and their rates itself, with receiver clock bias and drift states; RAIM tests the innovations (needs `gnss_pseudorange`) |
| `gnss_orbits` | 0 | Satellites move along circular orbits (GPS radius and period) instead of standing still |
| `gnss_multipath`, `gnss_multipath_tau` | 0 m, 30 s | Multipath on each range: first-order Gauss-Markov, 1σ at zenith growing as 1/sin(elevation) |
| `gnss_canyons`, `gnss_canyon_keep` | none, 3 | Windows when only the `gnss_canyon_keep` highest satellites are in view |
| `sat_fault_prn`, `sat_faults`, `sat_fault_bias`, `sat_fault_rate` | 0 (none), none, 0 m, 0 m/s | A satellite whose range is wrong in the given windows: a step plus a ramp |
| `nav_channels`, `faulty_channels` | 1, 1 | Sets of IMU, barometer and magnetometer (1 to 3), each with a filter of its own, and how many of them the gyro and barometer faults hit ([Redundant navigation channels](#redundant-navigation-channels)) |
| `gyro_stuck`, `gyro_stuck_axis` | none, 2 | A gyro axis freezes at its last reading |
| `gyro_offsets`, `gyro_offset` | none, 0.05 rad/s | Windows in which that axis reads that much too high, still live |
| `baro_frozen`, `baro_biases`, `baro_bias` | none, none, 15 m | Barometer freezes, or reads high |
| `sensor_faults` | none | [Any sensor failing in any way](#every-sensor-every-way): `[drone:]sensor[.axis] kind start-end [amount]`, comma separated; `1:gps out 60-90` is drone 1's alone |
| `mag_disturbances`, `mag_disturbance` | none, 0.35 rad | Magnetometer heading offset |
| `mag_outages` | none | Windows without a magnetometer. One that covers 0 s starts the drone at an unknown heading |
| `gps_velocity`, `gps_vel_sigma` | 0, 0.1 m/s | The receiver also gives its velocity, with that noise per axis (not with `gnss_tight`, which fuses range rates already) |
| `backup_yaw` | 0 | A second heading from the IMU and GPS velocity, used when the compass is wrong or missing (needs `gps_velocity`; [Heading without a compass](#heading-without-a-compass)) |
| `wind_speed`, `wind_from`, `wind_gust` | 4 m/s, 270°, 0.8 m/s | Mean wind and Gauss-Markov gusts |
| `filter` | `eskf` | `eskf`, `ieskf`, `ukf` or `iekf` |
| `terrain_follow` | 0 | 1 holds `altitude` and waypoint heights above the ground below ([Following the ground](#following-the-ground)) |
| `drag_aiding`, `spoof_monitor`, `terrain_nav` | 1, 1, 0 | Switch navigation features on or off |
| `terrain_amplitude` | 0 m | Hilly terrain (0 = flat) |
| Any `SensorSpec` field | see `sensors.hpp` | For example `vo_delay = 0.25` or `gps_sigma_h = 3` |
| `no_fly_zones` | none | Circles `north east radius[@t]`; `@t` makes a zone appear at t seconds |
| `path_planning`, `safety_monitor` | 1, 1 | Switch the planner or the runtime safety monitor off |
| `airframe`, `wing_speed` | `multirotor`, 18 m/s | `vtol` for the quad-plane |
| `airframes` | none | One per swarm drone, e.g. `tailsitter multirotor multirotor`. Each wing adds 20 m per pad position, counting from one. |
| `camera`, `camera_range` | `nadir`, 1000 m | Track missions: `gimbal` points the camera at the tasked track, detection fading from half `camera_range` to nothing at it (see [Threat-aware drones](#threat-aware-drones)) |
| `threats`, `threat_margin` | `none`, 100 m | `known`: the drones keep out of every red air defence's reach plus this margin, as moving no-fly zones. `emitters`: only of those whose radar they have heard, around where they think it is |
| `sam_radar` | none | `range scan`: red air defences see drones through a search radar that detects one at this range (m) half the time and turns once in this many seconds (see [Radars and listening for them](#radars-and-listening-for-them)); without it they see perfectly |
| `sam_blink`, `sam_cue` | none, 0 | Radar silence: seconds on the air, then off it; or silent until a red ground platform sees a drone within this many metres |
| `esm_sigma`, `esm_range` | 3°, 3000 m | How well a drone's receiver measures a radar's bearing, and how far off it hears one |
| `sar_targets`, `camera_fov`, `detect_prob`, `false_alarm_rate` | 0, 80°, 0.85, 0.05 | Search-and-rescue targets and camera |
| `agents`, `agent_failures`, `comm_drop`, `comm_range` | 1, none, 0, 1000 m | Swarm scenarios (`kestrel_swarm`), up to 100 multirotors or 8 with wings; failures look like `1@150` |
| `battery_swap` | 0 | Seconds on the pad to [change the pack](#fresh-packs) of a drone that came home for it, which then flies on; 0: it stays down |
| `formation`, `formation_spacing`, `formation_speed`, `formation_route` | wedge, 25 m, 0.75 × cruise, none | [Formation flight](#formation-flight), with `mission_type = formation`: the shape, the distance between neighbours, the speed along the route and its points `north east, north east, ...` |
| `lane_length` | 0 | Longest piece of a survey row one drone takes, m (at least 30; 0 = whole rows). A team with more drones than rows needs it |
| `intruder` | none | A non-cooperative aircraft, straight and level: north east altitude v_north v_east start time |
| `platform_types` | none | Scenario types from the built-in kinds: `name base speed m/s dis k.d.c.c.s.s.e`, comma separated |
| `units` | none | Formations, comma separated: `column`, `line` or `wedge`, vehicle count (2 to 12), spacing (5 to 500 m), then a ground `platforms` entry for the leader |
| `platforms` | none | Battlefield platforms, comma separated: `kind side speed north east ...` (`north east altitude ...` for `jet` and `helo`), ending in `loop` to go round; kinds `tank`, `apc`, `sam`, `jet`, `helo`; sides `blue`, `red`, `neutral`. See [Battlefield platforms](#battlefield-platforms) |
| `daa_sensor`, `daa_fov`, `daa_range` | `ideal`, 110 15°, 2000 m | Sensor that tracks the intruder: `ideal` (all-round, 1 km, 3 m noise) or `radar` (forward sector of these half-angles, range-dependent error, one-look detection chance 0.5 at `daa_range`) |
| `air_tracker` | `line` | How drones track aircraft: `line`, a straight-line filter, or `imm`, which follows turns and has avoidance keep clear of every way out of one |
| `well_clear` | none | Well-clear volume kept from the intruder and scored: horizontal and vertical m, optional modified tau s (`609.6 76.2` is ASTM F3442) |
| `daa_alerts` | none | Graded alerts for each aircraft: `do365`, or three comma-separated levels (preventive, corrective, warning) of horizontal m, vertical m, modified tau s and alert time s, each no larger than the one before. Logged and scored; changes nothing that flies |
| `avoid_predict` | 0 | Avoidance allows for the drone's own 1 s steering lag, and beacons carry each drone's heading to its target |
| `radio_terrain` | 0 | Hills and buildings block the C2 link and the swarm radio (line of sight with Fresnel clearance) |
| `fence_areas` | none | Areas to stay inside or out of at every height, comma-separated: `in` or `out` and the corners' `north east ...` (3 to 128), or `in_circle` or `out_circle` and `north east radius`. Routed around and guarded like `no_fly_zones` |
| `buildings`, `building_clearance` | none, 8 m | Solid blocks, one after another: `base top corners north east north east ...`, heights above the launch datum, up to 10,000 (see [Buildings](#buildings)); metres a route keeps from walls, roofs and the ground, on top of 3σ |
| `safe_landing` | 0 | In an emergency, land on the best ground in reach instead of straight down (see [Choosing where to come down](#choosing-where-to-come-down)); multirotors over land |
| `ground_cover` | none | What `safe_landing` keeps off, comma-separated: `water`, `road` or `people` and two opposite corners `north east north east`, up to 20,000 |
| `antennas` | one 2 m above home | The ground station's antennas, up to 8: `north east height ...`; the C2 link uses whichever hears best |
| `link_budget`, `link_tx_dbm`, `link_freq_mhz`, `link_exponent`, `link_fade_db`, `video_mbps` | 0, 20 dBm, 2400 MHz, 2.5, 3 dB, 0 | Links by signal-to-noise ratio (see [Radio link budget](#radio-link-budget)); `comm_range` then comes from the budget |
| `utm_flights` | none | Operators' flights for `kestrel_utm`, comma-separated: `home_n home_e survey_n0 survey_e0 survey_n1 survey_e1 altitude takeoff` |
| `adsb_traffic`, `adsb_drop`, `adsb_sigma` | none, 0.1, 15 m | Manned traffic CSV (OpenSky layout, relative to the scenario file); share of ADS-B messages lost; horizontal position noise |
| `utm_origin` | 32.7767 −117.2283 0 | Latitude, longitude and height above sea level of north 0, east 0 (ADS-B and Remote ID) |
| `utm_deconflict`, `utm_time_buffer`, `utm_traffic_margin` | 1, 30 s, 300 45 m | Strategic deconfliction on or off; timing slack of a plan; horizontal and vertical margin around manned traffic |
| `comm_latency`, `comm_bandwidth`, `comm_relay`, `relay_hold` | 0 s, 0 (unlimited), 0, 0 | Late (±25 % jitter), rate-limited (messages per second) and relayed swarm radio; a multirotor flies out to hold as a relay (needs `comm_relay` and `collision_avoidance`) |
| `map_nav`, `map_featureless`, `map_change` | 0, none, 0.15 | Camera-to-map matching while GPS is out; circles of ground with no texture; scene change since the map was made |
| `radar_altimeter`, `altimeter_check` | 0, 1 | An FMCW radar in place of the laser altimeter ([Radar altimeter and false echoes](#radar-altimeter-and-false-echoes)); leave out echoes that are not the ground's |
| `altimeter_spoofs`, `altimeter_spoof_rate` | none, 3 m/s | When a repeater lies to it, and how fast the false echo moves away |
| `buildings_surveyed` | 1 | 0: the drone's map lacks the `buildings`, and its lidar has to find them (needs `onboard_map`) |
| `camera_flight`, `camera_mount_error`, `vo_rate` | 0, 0.1°, 20 Hz | Velocities and map matches from frames made of a real aerial photo ([Flying on camera frames](SLAM.md#flying-on-camera-frames)); how well the camera's direction in the airframe is known; frames, or velocities of the model, a second |
| `map_source` | procedural | `atlas:<site>`: match against that atlas site's real aerial photo and fly over its elevation grid |
| `ship`, `ship_speed`, `ship_heading`, `sea_state`, `deck_window`, `deck_beacon` | 0, 5 m/s, 90°, 3, 1, 1 | Launch from and recover to a moving ship; wait for a predicted quiet deck; ship-relative beacons near the deck |
| `association` | gnn | How vehicle tracks take detections: `gnn` (global nearest neighbour) or `jpda` (joint probabilistic data association) |
| `road_spacing`, `road_prediction` | 0, 1 | Ground vehicles drive on a grid of roads that far apart (m; 0 = between random points), and the tracker holds tracks on their roads |
| `skill`, `skill_args` | none | A plug-in skill flies the mission instead of the survey |
| `battery_drain_wing` | built-in estimate | %/s in wing flight for a VTOL (cruise and return costs then use it) |
| `ambient_temp` | 20 °C | Air temperature, and the battery pack's at take-off |
| `thrust_to_weight`, `motor_tau` | 2, 0.04 s | Most rotor thrust as a multiple of the unloaded weight (must lift any payload), and the motors' spin-up time constant |
| `target_walk` | 0 | People on land wander at this speed (m/s, up to 3), turning every 20 s and keeping inside the survey area and out of buildings. Tracks grow less certain while a person is out of sight |
| `target_drift` | 0 0 | People in the water drift with the current (m/s north, east) |
| `rotor_model`, `rotors` | 1, 4 | Six-degree-of-freedom rotor model, quad X or hex X (multirotor airframe only). 0: a point mass with two lags and `drag_k` = 0.35, as every multirotor flew before |
| `rotor_aero` | 1 | [Rotor aerodynamics](#rotor-aerodynamics) with the rotor model. 0: each rotor gives the thrust it is told to, whatever the air does. 2: RotorPy's rotor equations |
| `rotor_climb_k`, `rotor_glide_k` | 0, 0 | With `rotor_aero = 2`: thrust lost per m/s of climb (1/s) and gained per squared speed across the rotors (1/m), per kilogram |
| `rotor_ct`, `rotor_lift` | 0.0125, 0.53 | Static thrust coefficient of a rotor, and its blade solidity times lift slope |
| `body_cda`, `rotor_height_m` | by arm length | The airframe's drag areas along the nose, sideways and down (m²; 0.012 0.012 0.04 at 0.25 m arms), and the rotors' height above the centre of mass (0.03 m there) |
| `rotor_merit` | 0 | The propellers' figure of merit in a hover, 0.6 to 0.7 for small ones. Above 0, the rotors' power drains the battery in place of `battery_drain_speed2` |
| `motor_failures`, `motor_fail_efficiency` | none, 0 | Rotor failures like `1@150` (single multirotor with `rotor_model`); the share of thrust a failed rotor keeps |
| `slung_mass`, `cable_length`, `swing_damping` | 0, 3, 0.5 | A load of that many kg on that many metres of cable under a `rotor_model` multirotor, and the damping ratio the controller adds to its swing (0 = none) |
| `motor_fdi` | 0 | No ESC telemetry: a failed rotor is unreported until the IMU-residual detector isolates it, then treated as dead (needs `rotor_model`) |
| `wind_model` | `gm` | `dryden`: MIL-F-8785C turbulence and wind profile; `wind_speed` is then the wind at 6 m |
| `ground_effect`, `rotor_wakes` | with the rotor model | Extra thrust near the ground; downwash from rotorcraft above (swarms) |
| `wing_aero` | 0 | Aerodynamic wing flight with stall and rotor lift assist (vtol or tailsitter) |
| `waypoints`, `mission_end` | none, `rtl` | A flight plan `north east height, ...` (height above the pad) flown instead of the survey; after the last point `rtl` flies home and lands, `land` lands there, `hold` hovers until a command or a contingency (single vehicle from a pad) |
| `trajectory` | `flythrough` for a single multirotor's survey, else `waypoints` | `minsnap`: fly the survey as one minimum-snap trajectory (multirotor; falls back to legs with no-fly zones, GPS jammers or buildings). `flythrough`: follow the line of each leg and keep the speed its corner can be turned at (a single multirotor; falls back to legs with no-fly zones, GPS jammers or buildings) |
| `airspeed`, `airspeed_sigma`, `airspeed_faults`, `airspeed_fault_scale` | 0, 0.5 m/s, none, 0.3 | Pitot airspeed, fused in wing flight; in the fault windows it ices and reads that share of the truth |
| `optical_flow`, `flow_sigma`, `flow_min_range`, `flow_max_range` | 0, 0.03 rad/s, 0.5 m, 30 m | Downward optical flow and its rangefinder (noise `range_sigma`); no flow outside the range window |
| `radar_velocity`, `radar_rate`, `radar_range`, `radar_sigma`, `radar_angle_sigma`, `radar_mount_error` | 0, 10 Hz, 60 m, 0.1 m/s, 2°, 0.5° | [Doppler radar](#radar-velocity-in-the-dark): the noise of a point's speed and of its direction, and how well the radar's own direction in the airframe is known (1σ per axis); not with `ship` |
| `lidar_odometry`, `lidar_mount_error` | 0, 0.2° | 1 finds the velocity from a spinning lidar, out to `lidar_range` ([Lidar odometry](#lidar-odometry)); the second is how well its direction in the airframe is known (1σ per axis); not with `ship` |
| `lidar_rings`, `lidar_columns` | 13, 0 | Beams of that lidar, spread from 30° below the level to 30° above, and how often it fires in a turn; 0 columns: 180 for `lidar_odometry`, 60 for `onboard_map` alone |
| `terrain_map_error`, `terrain_map_length`, `terrain_map_cell`, `terrain_map_shift` | 0, 150 m, 0, 0 | How wrong the drone's elevation map is ([Terrain maps that are wrong](#terrain-maps-that-are-wrong)); a cell needs an error |
| `scene_boxes` | none | Obstacles the drone is not told about, up to 512: least north, east and down, then greatest north, east and down of each |
| `onboard_map` | 0 | 1 maps what the survey lacks with a spinning lidar, out to `lidar_range`, and plans round it ([Mapping what the survey lacks](#mapping-what-the-survey-lacks)); multirotors only, not with `ship` |
| `lidar`, `lidar_beams`, `lidar_range`, `lidar_sigma` | 0, 8, 120 m, 0.1 m | Lidar fan from straight down to 15° below the nose, one beam every 25 ms; not with `ship` |
| `landing_target`, `target_fov`, `target_range`, `target_noise`, `target_detect`, `target_rate`, `target_latency` | off, 60°, 30 m, 0.3°, 0.9, 20 Hz, 0.05 s | Precision landing: `irlock` (bearing, scaled by the altimeter) or `apriltag` (bearing and distance) on the pad or deck, seen by a downward camera in that cone and range; guidance steers onto it while tracked |

Expectations (`expect_*`) do not change a flight. `kestrel_sim --check` and `kestrel_swarm --check` print each one as passed or failed and write the metrics to `score.json`; the exit status is 3 when a check fails. They cover outcome, accuracy (`rmse_max`, `max_error_max`, `denied_error_max`, `vertical_error_max`, `yaw_error_max_deg`, `wind_error_max`), decisions and timing (`rth_after_link_loss_max`, `spoof_detected_within`, `imu_fault_within`), safety (`fence_respected`, `min_battery`, `landing_within_3sigma`), ship recovery (`landed_on_deck`, `touchdown_speed_max`, `touchdown_tilt_max_deg`), required `events`, and the ensemble check `anees_in_bounds_min`. The full list is in [`src/simulation/scoring.cpp`](../src/simulation/scoring.cpp). An unknown `expect_` key is refused before the flight. `anees_in_bounds_min` needs several seeds, so it is only checked with `--seeds`.

When you reuse an output folder, the simulator clears obsolete scores and optional logs. A single flight's `summary.json` says whether it was scored. Its `score.json` carries the configuration fingerprint and seed in `run_id`. The Python reader ignores scores for unchecked flights and rejects mismatches. A batch with `--check` also writes `ensemble.json`. Use `runner.run_many(..., scores_only=True)` for comparisons that need only the summaries, scores and ensemble statistics.

See [flight experiments](FLIGHT_LAB.md) for the optional camera, physical profiles and atmosphere. The limitations below describe the original modes.

## Limitations and next steps

- **A generic airframe by default.** Multirotors fly a rotor model whose airframe is no particular drone: 1.5 kg, 0.25 m arms, illustrative inertia, and textbook propeller figures. Its rotor drag is what two recorded flights of that size showed. Thrust follows its command through one first-order lag, with no motor or speed-controller model. The [aerodynamics](#rotor-aerodynamics) use the climb solution of momentum theory everywhere, so a fast vertical descent lacks the buffeting of a vortex ring; blade flapping and the drag of air drawn through the rotors are one linear coefficient; and rotors do not disturb one another. The controller has generic gains, and its accelerometer feedback uses the true acceleration, smoothed over 0.1 s. The quad-plane and tail-sitter still hover as a point mass with kinematic attitude, a thrust limit and two first-order lags. By default the tree learns of a motor failure as ESC telemetry would report it, instantly. The opt-in IMU detector (`motor_fdi`) is checked against this simulator only, which has no propeller damage or structural vibration, and its thresholds are not tuned on flight logs. It latches on the first rotor it isolates (a second failure goes unreported), treats that rotor as dead even after a partial loss, and is disarmed below 2 m, so a failure at take-off or landing goes unreported. The spinning quad's controller is a reduced-attitude loop with a phase lead, not the published LQR designs, and was checked only in these scenarios. The battery is a lumped, illustrative pack: linear open-circuit voltage, one internal resistance, one temperature, no ageing, and the % drain rates stand in for real power and current.
- **Slung payload.** The load is a point on a massless cable hung from the centre of mass, so it puts no moment on the airframe and cannot spin or tumble; its drag uses the wind at the airframe, a cable length above it, and an illustrative drag area (0.02 m²). It does not bounce or slide on the ground. The controller is told the cable tension (a load cell) and the load's offset and relative velocity (a cable-angle sensor), both modelled as the truth plus white noise rather than estimated. Swing damping is a single velocity-feedback term on the cable angle, not input shaping or a model-based anti-swing controller, so the load still swings out to about 27 degrees when the quad accelerates at 4 m/s². The delivery drops from 10 m, because the safety monitor's 8 m terrain floor stops it lower; there is no winch to lower the load, and the drop's fall through the wind is part of the miss distance. Rotor-drag aiding is switched off while a load hangs, because the cable's sideways pull would read as wind.
- **Matched noise models.** In simulation the filter is tuned with the same noise parameters the simulator uses, including the wind-gust spectrum. The real-data replay shows what happens without that luxury: datasheet IMU noise makes the filter overconfident, and an 8× inflation fixes it.
- **Aided replay calibration varies by flight.** The 8× factor was chosen on `V1_02_medium`. On `V1_01_easy` the filter needs 16–32× to be consistent with aiding. Position, height and heading aiding come from motion capture. Real stereo VO uses a noise level set on the reference flight (0.15 m/s). EuRoC replay uses frame-to-frame VO. The separate [stereo SLAM experiment](SLAM.md) maintains keyframes in simulated flight. The [separate IMU benchmark](RECORDINGS.md) has no such aids and measures short-term drift only.
- **Autopilot logs are scored against the autopilot, not truth.** The reference is the autopilot's own EKF, which has its own errors (a metre or so with GPS). Two logs only: one real PX4 flight and one ArduPilot SITL flight (simulated sensors; the newest autotest log, so it changes between runs). The IMU noise factor is per log (64× and 4×), chosen by hand on the log it is reported on, like EuRoC's 8×. The decoders read only instance 0 of each sensor, ignore ULog appended data, and project GPS flat-earth about the EKF origin. Baro height and magnetic declination are aligned to the autopilot at the first sample, and the magnetometer gets no hard-iron or motor-current compensation beyond the autopilot's own calibration. Without GPS, Kestrel's covariance on these IMUs is badly overconfident.
- **Embedded and HIL.** The single-precision consistency check simulates a GPS outage within a few hundred metres of home, with a barometer and magnetometer. Float positions lose resolution at greater distances. CI runs the double-precision device build on the host for the HIL protocol test.
- **ROS 2 and PX4.** The ROS 2 test closes the loop around Kestrel's own simulator. The PX4 test flies PX4's SIH simulator (no Gazebo, no camera): Kestrel's VO and compass there are made from SIH's truth with Kestrel's own sensor model, one seeded draw of camera error and no VO latency, so the GPS-denied flight tests the filter, the bridge and PX4's use of the estimate, not a vision front end. It is one short survey (about 180 m and two minutes without GPS), not a long mission.
- **MAVLink HIL in CI.** PX4 v1.15.4 SITL (`none_iris`) passed the arm, takeoff, hover and landing sequence. This test covers a quad X with linear thrust commands. The rotor model uses Kestrel's generic 1.5 kg airframe, whose inertia differs by about 2× from the Iris used for PX4 tuning. GPS noise is white (0.3 m) to stay within PX4's preflight checks. Kestrel's default is 1.5 m. The magnetometer field is fixed for the chosen origin. The HIL link reads unsigned MAVLink v2 frames. Signing applies to the ground-station link.
- **DIS is Entity State only.** No Fire, Detonation, Collision, Transmitter or simulation-management PDUs (a SAM platform's engagements stay inside Kestrel), no HLA RTI or FOM, no multicast group join (unicast or broadcast), and no dead-reckoning thresholds: PDUs go out at a fixed rate, not when the extrapolation drifts. Only the federate aircraft nearest a drone comes in (in the intruder's place, beside the scenario's own aircraft platforms), and it is treated as level between steps. Ground vehicles placed by a federate still drive one step toward their simulated goal before the next placement (centimetres). Altitudes are taken as heights above the WGS-84 ellipsoid (no geoid), and the NED frame is placed by flat-earth latitude and longitude, fine over the few kilometres of a swarm area. Tested against its own decoder, an independent Python one and `opendis`; VBS4, VR-Forces and AFSIM themselves have not been connected.
- **The MAVLink ground-station endpoint is checked with pymavlink, not QGroundControl.** `kestrel_mavlink --autopilot` follows the mission and command protocols as specified, and a scripted ground station flies a plan through it, but QGroundControl itself has not been connected. QGroundControl's generic-autopilot support may not offer every guided action (take-off, RTL, land buttons) for a vehicle that reports MAV_AUTOPILOT_GENERIC; the plan view, upload, arm and start are the protocol paths tested. There are no parameters (PARAM_REQUEST_LIST goes unanswered), no flight modes (SET_MODE, DO_SET_MODE), no MISSION_CURRENT or MISSION_ITEM_REACHED progress, no COMMAND_INT, no MISSION_SET_CURRENT, no loiter, speed or delay items, and no retry timer on the vehicle's side of an upload. One flight per run: after landing it refuses to arm again. Losing the ground station's heartbeat does not trigger Kestrel's lost-link return; the scenario's own link model still does. Signing is opt-in (`--signing-key`); without it anyone who reaches the port commands the vehicle, so it binds loopback by default.
- **MAVLink signing authenticates; it does not encrypt.** Telemetry, missions and commands still cross the link in the clear, so anyone listening sees them, and nothing stops a jammer from cutting the link. Key distribution is out of scope: one 32-byte key in a file, the same at both ends, given at launch, with no SETUP_SIGNING exchange, rotation or per-ground-station keys. The vehicle keeps no timestamps across restarts, so for a minute after one, a frame captured in the minute before it would be accepted again (the spec's new-stream rule; a vehicle that saves its timestamp closes that gap). Unsigned RADIO_STATUS, which the spec allows, is not read by this codec at all.
- **The invariant EKF is the imperfect kind.** With IMU biases in the state, the bias columns of its transition still depend on the estimate, so its guarantees hold for the attitude, velocity and position block only. On the two hardest scenarios its consistency and accuracy match the ESKF's (20 seeds: ANEES 3.11 and 2.77 against the ESKF's 3.11 and 2.80). The scenarios are not where an ESKF goes inconsistent; long hovers with poor yaw would show the difference more.
- **Terrain tracking is local.** After the particle filter's one hand-off fix, laser heights are fused against the terrain plane under the estimate. That is only right while the position uncertainty is small next to the hills' wavelength (90–420 m here). Past 20 m (1σ), or after five heights in a row fail their gate, the filter goes back to the particle filter to find the vehicle again. The map is the simulator's own terrain unless [`terrain_map_error`](#terrain-maps-that-are-wrong) makes it a worse one. The figures here are for the exact map, and a real one makes the same flight two to three times less accurate. When this landed, it raised the share of time the 20-seed ensemble NEES is inside its bounds from 87 % (the old inflated fixes) to 95 %, and cut RMSE from 4.5 to 3.2 m and the worst error from 41 to 31 m. With the later motor lag and thrust limits the same scenario measures 92 %, RMSE 3.9 m and worst 43 m.
- **Spoofing.** The CUSUM test and the comparison of causes behind it find a 0.5 m/s walk 29 to 35 s after it starts. Slower walks take longer, and anything inside the GPS-free reference's own uncertainty can't be told apart from honest GPS. That uncertainty grows fast without VO: a spoof during a camera outage goes unseen ([found by `combos`](#combinations-of-faults)). The vehicle knows when it is unprotected, though. From the reference's covariance follows how far a false position could walk without ever raising the alarm; once that passes 3 × `nav_sigma_max` (75 m), it logs `gps_unchecked` and the ground station shows *GPS unchecked*. So it does while the test cannot run at all: with `spoof_monitor = 0`, with `gnss_tight`, which makes no position fix to compare, and while the heading is unknown or in doubt. With VO running this takes about eight minutes, without it about one. In 120 flights with a spoof and a camera outage, 106 ended up more than 75 m off. In every one the vehicle had found the spoof or reported that its GPS was unchecked. It is a report only. The vehicle flies on, because an honest GPS is still the best it has. RAIM does not help here: a spoofer that moves the whole solution keeps every range consistent with the others (a unit test shows it passing).
- **The GNSS model is simple.** By default satellites sit at fixed directions for the whole flight (the far-satellite approximation, so ranges are linear in position) with white range noise. `gnss_orbits` moves them along circular orbits of GPS's radius and period, but about a spherical Earth with its rotation ignored, and the far-satellite linearisation is kept; there is no ionosphere, troposphere, satellite clock or ephemeris error, and no carrier phase. `gnss_multipath` is one Gauss-Markov process per satellite with a 1/sin(elevation) sigma, not a reflection model. Loosely coupled RAIM is snapshot RAIM, one epoch at a time: a fault that grows slowly leaks into the fix until it is big enough to see (about 15 s for 0.5 m/s), which the protection level bounds but the filter's NEES shows; with multipath the snapshot solver weights every satellite by the mean variance.
- **Tightly coupled GNSS (`gnss_tight`) is a first version.** The clock bias and drift states and their cross-covariance live in the `NavFilter` base class beside each variant's 21 error states: every variant propagates and corrects its own state as before, but the clock's cross-covariance follows the ESKF error transition and the ranges and rates are fused with the same linear update in all four (they are linear in position, velocity and clock), so the UKF and IEKF are not unscented or invariant for these updates. Multipath is not a state; its variance is widened by the AR(1) correlation factor (1+φ)/(1−φ) so the filter does not average it away, which keeps the canyon scenario consistent but makes clean open-sky ranges count for less than they could. RAIM tests one epoch's innovations against the prediction and excludes at most one satellite per epoch; it has no protection level. Spoofing and glitches move the ranges but not the rates, and the GPS spoofing CUSUM does not run in this mode. The receiver clock model is fixed (TCXO-like) and shared by simulator and filter. Satellites are not tracked through cycle slips or acquisition; a satellite in view is measured.
- **VTOL models are kinematic in hover and transition.** The quad-plane and tail-sitter follow commanded attitudes with rate limits. `wing_aero` gives wing flight lift, drag and stall from coefficients for one illustrative small quad-plane (wing loading 106 N/m², aspect ratio 8), as a point mass: no pitching moment, control surfaces or sideslip, and a tail-sitter's propeller is assumed to make up lift exactly as the quad-plane's rotors do. The transition itself stays kinematic (wing flight begins once the vehicle reaches 85 % of the switch speed in hover flight), and that is where real tail-sitters are hardest to fly. In wing flight the safety monitor's backup is a level loiter circle at the bank limit with a fixed 0.3 s roll lag; it ignores wind drift during the circle and assumes the zone geometry holds still for the whole turn.
- **Perception** uses synthetic detections. The WebGL camera and thermal-style views illustrate the scenario. The detector draws misses, noise and false alarms from the simulation geometry.
- **Wind and wakes are textbook models.** Dryden turbulence uses the MIL-F-8785C low-altitude formulas with its intensity tied to the 6 m wind (light turbulence) and frozen-turbulence advection; below 3 m the 3 m values hold, and the profile assumes open ground everywhere, hills included. Vertical air (gusts, wakes) acts on a rotorcraft only through a fixed 0.5 /s axial term, and the rotor wake is a momentum-theory jet with an assumed 6° spread, not CFD. In `swarm_dense` the drones never fly over one another, so the wakes change nothing there; they are checked only in unit tests.
- **Fly-through is for one multirotor on a route without obstacles.** `trajectory = flythrough` flies plain legs when there are no-fly zones, GPS jammers or buildings, stops at a waypoint that is at another height, and is refused for swarms and VTOLs. The flight home still uses plain legs.
- **Minimum-snap is slower on a lawnmower.** It stops at each 90° corner and ramps smoothly at up to 3.3 m/s², where straight legs cut the corner at up to 4 m/s², so the survey takes about 40 % longer. It is planned once for the whole survey from where the vehicle is; it is not re-planned around no-fly zones or GPS jammers (those scenarios fall back to straight legs), not used by swarms or VTOLs, and the vehicle is not guaranteed to stay within a corridor between waypoints.
- **Sensors that judge each other need a majority.** With one IMU, a camera and GPS, two agreeing sensors outvote the third. When two fail at once in ways that agree, the healthy one loses. A camera or heading that drifts slower than the IMU's own bias can wander is not seen until the route has bent, noise and spikes too small to stand out still cost accuracy, and 4 of 240 spoofed flights blamed the camera. The thresholds come from this simulator's healthy flights; a real camera whose noise is understated would be doubted without cause.
- **Formations fly open ground.** There is no route planning round zones or buildings, no change of shape on the way, and only collision avoidance keeps drones apart while they close up. Everyone must hear everyone: the messages are not relayed.
- **Battery swaps are instant logistics.** Packs never run out, a swap always takes the same time, and the pad knows from the simulator, not by radio, whether there is work left.
- **Swarm radio** uses probabilistic drop, range, optional latency and a message budget.
- **The link budget is one number per link.** Antennas are omnidirectional with one gain, ground reflections are folded into one path-loss exponent, interference from teammates (one channel, no collisions) is ignored, and a jammer is a circle turned into a power. Cooperative ranging still uses `coop_range` and the jammers' circles. The C2 link is judged on its mean SNR, without fading, and a drone that loses it turns home even inside a swarm. Data rates beyond the video threshold do not change how many messages a drone may send (`comm_bandwidth`).
- **Terrain masking is all or nothing** without `link_budget`, which adds a single knife-edge loss instead. `radio_terrain` checks line of sight and Fresnel clearance at 2.4 GHz every 10 m along the path: no diffraction over a ridge, no path loss with distance, no vegetation, no reflections off buildings, and without `antennas` the C2 antenna is a 2 m mast at home (on a ship scenario, at the ship's starting point). The relay planner does not know about it: it still predicts splits from range alone, so with hills it may hold where a hill hides it. Drones flying at one altitude rarely lose each other behind hills; the C2 link to the ground is where it bites.
- **Cooperative localization is conservative.** The filter avoids counting an anchor's error twice. It also gives up the benefit of averaging independent range noise, so uncertainty along each line of sight stays at the level of a single range. A joint filter that tracks the cross-correlation would get both.
- **Collision avoidance predicts straight paths.** In hover, drones steer around each other in 3-D from estimates shared by radio, and around a non-cooperative intruder from a sensor track. Every path is predicted straight, so a neighbour that turns hard is caught only by the margins. With `avoid_predict` the straight path points at the neighbour's guidance target instead of along its velocity, which helps when the target jumps but not along a curved route, and the steering lag is taken as an instant offset rather than spread over the first second. Wings in cruise do not avoid; they use separate planned altitudes. The default intruder sensor is simple: constant 3 m noise, an all-round view to 1 km, an intruder assumed to fly level. The radar is a geometric model, not a signal one: no clutter, multipath, false tracks or second target, its antenna is stabilised in pitch and roll, and its error figures and detection range are illustrative, not one product's. Well clear is kept with one 60 s lookahead, not DAIDALUS's alert levels and guidance bands, and a manoeuvre is chosen from the same velocity samples as collision avoidance, so no alerting time or resolution is graded against DO-365. These measures do not guarantee separation during all manoeuvres.
- **Vehicle tracking associates one frame at a time.** Detections carry no identity and no appearance. Global nearest neighbour pairs them with tracks; the opt-in JPDA weighs the joint assignments of one frame but keeps no hypotheses across frames (no MHT), and its clutter density and 30 % pruning were tuned on `track_vehicles` alone. Neither beat the other on custody over 20 seeds, and both are below known identities (65 % against 68 %). The opt-in road grid is regular and every road is two-way and drivable; road-constrained prediction holds a track on one road and does not branch at junctions (no multiple-model or per-road hypotheses), and it lowered mean custody by about 3 points. The tasking is greedy, one second at a time.
- **The learned pilot is small.** A linear policy over six features, trained on one distribution of scenarios. It shows that the decision can be learned and fenced in; it is not a general learned flight controller.
- **The mass simulation is physics only.** `kestrel_tools.mass_flight` runs billions of rotor steps a second on a graphics card, without sensors, navigation, buildings or other drones ([Learning on the graphics card](FLIGHT_LAB.md#learning-on-the-graphics-card)).
- **The batched environment batches whole seconds of flight.** Each step is one second of simulated flight per slot, so the speed-up comes from running flights side by side, not from vectorising the physics; the slowest flight in a batch sets the pace of each step. The committed policies were trained with the in-mission trainer (decisions every control tick), not through the vector env, which decides once a second. The randomization ranges are stated, not fitted to any real airframe, and the filter is told the randomized sensor noise, so they test robustness to the vehicle and weather, not to a mistuned filter.
- **Atlas imagery.** With `map_source = atlas:<site>` the camera defaults to the reference photo. Use [an independent observation raster](SLAM.md#independent-atlas-observations) to test another season, sun angle or sensor. Both rasters are flat and omit parallax and lens effects. Mission Bay is the one site with a scenario. NAIP is resampled to about 5 m per pixel, and its registration error is modelled as the procedural map's (about a metre, slowly varying); NAIP's own specification allows several metres. The procedural map remains the default and is flat unless an elevation grid is given. The registration error model and the 2.2× de-weighting were chosen together. Below about 12 m it cannot match, so landings are inertial.
- **Precision landing sees a perfect marker.** There is no false detection, no lens distortion or camera calibration error, no camera offset from the centre of mass, no glare, and the marker stays visible down to touchdown range unless it leaves the cone. The tag's range error grows with distance, not with its square over the tag's size. Nothing searches for a marker that is not in view: guidance falls back to the estimate. Touchdown error is measured at the centre of mass at first contact, with no gear or contact physics, so the centimetre figures are guidance and sensing error only. A real system's error is usually decimetres, set mostly by what is not modelled here.
- **Ships are kinematic.** The deck moves as a sum of waves; there is no air wake, no ship manoeuvring, and the vehicle stays level on the deck. The wave-off logic never had to fire in the scenarios, because the predictor was right often enough.
- **Aircraft models** are unarmed visual approximations. Kestrel uses generic rotor, VTOL and tail-sitter dynamics. Optional survey presets use illustrative energy curves. No aircraft-specific flight performance has been validated.
- **Relays plan one link at a time.** Predictions follow each drone's broadcast route at its lane speed, so a re-auction or a detour makes them wrong until the next claims arrive. One relay bridges one link; a fleet stretched over more than about 1.6 × range needs a chain, which nothing plans. Only multirotors relay, since a wing cannot hover. The auction does not know about the relay: it plans routes that split the swarm, and the relay pays for them by leaving its own lanes.
- **The optional sensors are simple.** The pitot reads the air-relative velocity along the nose plus white noise: no pressure model, no position error, no sideslip, and icing is a fixed scale factor. Optical flow is the line-of-sight rate of the one ground point on the camera axis, with white noise and no texture or lighting dependence, so it never loses track over water or snow; its scale comes only from the rangefinder. At 10 m/s the flow filter runs overconfident: over 40 seeds the horizontal NEES averages 2.5–2.9 against an ideal 2 (20 seeds: 90 % inside the bounds, seeds 1–5 alone 78 %), so `flow_survey` flies at 7 m/s, where it is consistent (95 %). Feeding the filter truth body velocity with the same noise in place of flow shows about half of that, so most of it comes from aiding with horizontal body velocity alone, not from the flow model; the rest is not explained. The lidar raycasts the terrain only (no ship deck, sea or vegetation), sweeps one beam at a time in the body x-z plane, and its look-ahead feeds the safety monitor's flat-ground prediction with the lowest ground any beam sees, so a face steeper than the shallowest beam is not caught. Lidar terrain heights are fused only once the terrain lock is held, not during particle-filter acquisition, and successive beams' plane misfits are treated as independent.
- **The Doppler radar sits at the centre of mass** and its measurements are never late. Everything reflects alike at any angle, water included, where a real radar hears little of a smooth sea. Nothing else in the scene moves, so the one point in ten that is false is random and not a whole passing lorry. The error of its mounting stays the same all flight and is stated, not estimated. No recorded radar data has been through it.
- **Lidar odometry has flown only among boxes.** The walls, floors and roofs of these scenarios are perfectly flat, and nothing in them moves. No recorded lidar data has been through it. Its [limits](#lidar-odometry) are listed with it.
- **UTM is strategic first, and simple.** A plan's timing assumes 90 % of cruise speed and a fixed climb rate, with ±30 s of slack checked in 5 s steps, so a flight much later than planned (strong headwind, a long hold) is not covered, and nothing re-plans a flight once it is airborne (no conformance monitoring). Traffic is deconflicted strategically from its recorded track, as if every manned flight's route were known ahead, which real UTM does not get. Resolution is first come, first served, one flight at a time, by delay and then height only, never a lateral re-route, and with no priority for emergency or manned operations. The flights do not hear each other, and only the replayed traffic reaches the drones' ADS-B In, with independent message drops and no multipath, garbling or line-of-sight masking. Remote ID is written as fields, not encoded into Bluetooth or Wi-Fi frames, and its time stamp is the scenario clock. Each flight's scenario events (outages, wind changes) run on its own clock from take-off. The traffic sample is synthetic.
- **Sensitivity and failure estimates are about the model, over stated ranges.** Sobol indices depend on the ranges chosen (uniform, independent inputs); with n = 256 the first-order intervals are wide (±0.3), the total ones tight, and an input's index says nothing outside its range. The cross-entropy proposal is one Gaussian, so a failure region in two separate places is covered by one blob; its 95 % interval is a normal approximation that came out at about 93 % coverage on the test problem, and it is unreliable when the final stage sees only a few failures. Importance sampling steers only the stated inputs, not the noise of each run, so when a failure needs unlucky noise (as in `gps_denied_survey`) it is no cheaper than plain Monte Carlo. Every number is the simulator's, with its matched noise models, not a real vehicle's failure rate.
- **Simulated VO is a velocity model.** Inside the simulator, VO is delayed, scaled body-frame velocity with white noise plus a slowly varying bias; the Python flight API can replace this default with live stereo tracking.

## License

Code is distributed under the [MIT License](../LICENSE). The filter follows the published error-state formulation by Joan Solà; any mistakes in the implementation are mine.
