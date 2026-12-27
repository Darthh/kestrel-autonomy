# Flight experiments

The new models are opt-in. Use the native simulator for matched seeds and the Python module for live camera experiments. Run from the repository root after building with `-DKESTREL_PYTHON=ON` and installing requirements. Set `PYTHONPATH=tools` (PowerShell uses `$env:PYTHONPATH='tools'`).

## Ground texture and stereo odometry

```sh
./build/kestrel_sim scenarios/flow_survey.cfg --out runs/texture --seeds 1-20 --set scene_vision=1 --set "map_featureless=0 0 2000"
python -m kestrel_tools.camera scenarios/flow_survey.cfg --seconds 10 --output runs/stereo
```

The fast model samples local ground contrast and attenuates it with illumination, visibility and rain. It withholds flow and visual odometry below a normalized contrast of 0.35. Inspect `texture_lost` and `texture_restored` in the events. This heuristic does not simulate the optics of water.

The Python camera replaces the velocity generator inside a running flight. It renders two downward views of a synthetic textured plane at launch elevation. It uses the native scene contrast, with a separately seeded high-resolution texture. OpenCV rectifies the images, triangulates corners, tracks motion and solves for the camera pose change. Only image-derived velocity enters the usual delayed measurement queue. The output directory is optional. It contains calibration and one compressed stereo pair per capture with depth, NED position, quaternion and time. Select a fresh directory per recording. Mount is a rotation vector in radians, focal length is in pixels, baseline in metres and blur is the previous frame fraction. External camera callbacks cannot be checkpointed. Test in flat, low-altitude scenes. The analytic default is much faster.

### Path-traced stereo

Build the Python extension as above. Install the optional renderer in the same environment. The default camera and dependency list are unchanged.

```sh
python -m pip install mitsuba==3.7.1
python -m kestrel_tools.render experiments/yard.cfg --light noon --output runs/noon
python -m kestrel_tools.render experiments/yard.cfg --light sunset --output runs/sunset
python -m kestrel_tools.render experiments/yard.cfg --light night --output runs/night
python -m kestrel_tools.render experiments/yard.cfg --water
python -m kestrel_tools.render experiments/yard.cfg --light sunset --shutter-ms 30 --exposure 2
python -m pytest -q tools/tests/test_render.py tools/tests/test_vio.py
```

Each run starts with the same seed, cuts GPS at 3 s in this example, and advances for 6 s by default. The CPU path tracer renders two pinhole views per capture. The tracker takes grayscale stereo and an inertial prediction. Its image-derived velocity enters the delayed flight filter. The JSON reports the number of estimates and their vector RMSE against interval displacement in the previous body frame. Dropouts count against availability and are excluded from RMSE. An unlit night may yield no estimates. The closed-loop flight paths can diverge.

The rendered runner uses `Flight.set_vio(camera)`. It runs a separate loosely coupled error-state Kalman filter starting level and at rest in a local frame. Each IMU sample propagates position, velocity, attitude and bias estimates. These poses predict the projection of stereo landmarks at the next capture. Optical flow, a reverse tracking check and RANSAC PnP estimate motion from the images. The VIO filter fuses accepted velocities at the middle of each exposure interval and replays the subsequent IMU samples. Tracking loss leaves it inertial. The primary flight filter receives the original image measurement and its usual aids, avoiding double fusion of the VIO estimate.

`vio.csv` records the predicted trajectory at camera times with simulator truth alongside for scoring. `vio_relative_rmse_m` compares 3D displacements from the first frame, including frames with visual dropouts. `vio_updates` counts visual measurements accepted after latency and innovation gating. GPS, heading, terrain, range and truth never enter this independent estimator. This is Kestrel's own VIO implementation. It assumes a calibrated camera and IMU and does not estimate time offset.

The optional shutter integrates five poses over the last 0–50 ms. Exposure scales radiance before saturation. High values can wash out features on reflective surfaces. The water option replaces pavement with a smooth refractive surface. The tracker can fail from the images alone. These effects and the renderer's sampling noise are illustrative.

Use a fresh output folder for each recording. Alongside the usual NPZ stereo and depth files, PNGs show the left view in color. Depth is approximate at silhouettes where pixel samples cover several surfaces. The default render is 160×120 at 8 samples per pixel. Increase `--spp` to reduce noise. This is slower than real time.

The built-in yard places physical materials and roof ribs on `scene_boxes` above a flat, textured apron. Roof ribs are cosmetic. Lighting uses fixed exposure, directional sun and ambient sky. These are illustrative settings without sensor calibration. For detailed mesh scenes, pass `--scene local.xml` in place of `--light` with a trusted Mitsuba scene containing its own lights, in NED metres. The renderer supplies cameras and integrator. Keep the simulation's collision boxes aligned with the scene yourself. XML geometry affects the images only.

### Pictures of the real city

`kestrel_tools.city` photographs 8 × 8 km of the surveyed county round a launch point (`san-diego`, `mission-bay`, `la-jolla`, `miramar` or `oceanside`) from any pose. Each picture has color, depth, a class (ground, water, building, boat, bridge, tree, car, person or drone) and an object number for every pixel. It is drawn by a C++ software renderer in `kestrel_py`, so it needs no graphics card or browser and gives the same pictures for the same seed.

```sh
python -m kestrel_tools.city san-diego --count 200 --out runs/city              # random views, with people and cars
python -m kestrel_tools.city san-diego --telemetry runs/flight.csv --out runs/city   # along a recorded flight
python -m kestrel_tools.city mission-bay --fly scenarios/nominal.cfg --seconds 25    # stereo odometry over the city
```

```python
from kestrel_tools.city import City, person
city = City("san-diego")
shot = city.shot((0, 0, -60), yaw=45, pitch=-30, hour=17, things=[person(40, 40)])   # north, east, down in m
shot.rgb, shot.depth, shot.label, shot.object
shot = city.shot((0, 0, -60), yaw=45, pitch=-30, things=[city.street(12.0)])         # with the traffic 12 s in
config = city.scenario((100, -300, 700, 300))   # the same ground and buildings as scenario lines
config += city.vehicles((-900, -900, 900, 900), 3)   # and three cars on real streets, for a track mission
```

Thousands of cars and people, some 8,500 and 2,700 round downtown San Diego, move along each city's real streets and footpaths. They keep to the right, obey one-way streets and speed limits, and slow for corners. `city.movers(t, walking=False)` gives everyone's position and heading at a time, always in the same order, and each keeps its object number from picture to picture. KestrelBeam, the station's 3D map and the drones' cameras show the same traffic at the same second.

A dataset folder holds `rgb/`, `label/` and 16-bit `depth/` PNGs (centimetres, 0 for sky), `object/` arrays, `poses.csv`, and `annotations.json` with boxes and masks in COCO's format. `poses.csv` gives the camera's right, down and forward axes in north, east, down.

With the scenario lines loaded, the Python `World` collides with the buildings, and its lidar and depth rays measure them. On the walls and flat ground they share, the drawn depth and those rays agree within a millimetre. In the example above, an image-only velocity estimate over the drawn Mission Bay had an error of 0.30 m/s RMS over 25 s.

A 640 × 480 picture takes about 50 ms on a 24-thread desktop, and up to 250 ms when the view moves to a place whose shadows are not drawn yet. Keep in mind:

- The aerial photo contains boats and parked cars that have no label. Only the modeled ones do.
- The traffic is made up. Nobody stops at lights, gives way or avoids a collision, and the simulated flight does not collide with cars or people.
- `boat` also covers docks, piers and moored ships.
- Windows, wall colors and tree shapes are generated. Tall buildings' roofs are plain.
- The camera is a perfect pinhole, with no lens distortion, blur or sensor noise. The stereo camera's `blur` and contrast still apply.

## Learning on the graphics card

`kestrel_tools.mass_flight` flies many drones at once with [NVIDIA Warp](https://github.com/NVIDIA/warp), so that learning what would take one simulated drone years takes seconds.

```sh
pip install warp-lang torch                                      # or kestrel-autonomy[gpu]; see pytorch.org for a CUDA build
python -m kestrel_tools.mass_flight bench
python -m kestrel_tools.mass_flight train --out pilot.pt         # add --aircraft crazyflie_21_brushless, or your own profile
python -m kestrel_tools.mass_flight check pilot.pt               # the same policy in the full simulator
```

It has Kestrel's rotor physics: motor lag, torques, gyroscopic coupling, rotor drag, steady wind and the ground, at 200 Hz with four substeps. Given the same motor commands for 2 s, it stays within 2 mm of the simulator's rotors in still air (`rotor_aero = 0`) on three aircraft. It does not have the [per-rotor aerodynamics](REFERENCE.md#rotor-aerodynamics).

| | RTX 5070 Ti, 1,048,576 drones | Processor, one core, 16,384 drones |
| --- | --- | --- |
| Physics steps a second | 7.8 billion | 3.4 million |
| Learning decisions a second (4 steps, view, reward, restart) | 690 million | 0.8 million |

`train` teaches a small network to fly to a place using the four motors directly, with no controller underneath. Every drone's mass, inertia, thrust, motor lag and drag differ by up to 10 %, and each has a wind of up to 3 m/s. After 52 million decisions, about 45 s on that card:

| Aircraft | On new drones, after 8 s | In the full simulator, by the drone's own estimate | In truth |
| --- | --- | --- | --- |
| Kestrel's default quad | 0.07 m from the place, none crashed | 0.39 m, 0 of 60 legs crashed | 0.76 m |
| Crazyflie 2.1 Brushless | 0.08 m, none crashed | 0.42 m, 0 of 60 legs crashed | 0.64 m |

The full simulator adds what the policy never saw: gusts, noisy sensors, and a navigation filter's estimate in place of the truth. Distances are medians.

For your own task, start from `MassFlight` (physics only) or `Goals` (with a task). Their arrays stay on the card, and `warp.to_torch` shares them without a copy.

- There are no sensors, navigation, battery, gusts, buildings or other drones here. Always finish with `check` or a scenario.
- The learner is a short proximal policy optimization. Its settings were tuned on the default quad only.
- `Goals` flies quads. The physics flies hexes too.

## Vehicle profiles and independent evaluation

```sh
./build/kestrel_sim scenarios/nominal.cfg --profile models/survey_quad.cfg --out runs/quad
./build/kestrel_sim scenarios/nominal.cfg --profile models/survey_hex.cfg --out runs/hex
python -m kestrel_tools.profiles training.csv --holdout evaluation.csv --output runs/fitted.cfg
```

A profile overlays the scenario and explicit `--set` assignments take precedence. The example quad and hex are illustrative. The gear geometry uses metres, principal inertia uses kg m², and the loaded horizontal centre of gravity is relative to the hub. Hover power is mechanical watts. Pack watt-hours and conversion efficiency set the percentage drain at hover. Wing profiles accept `wing_area_per_mass`, `wing_cd0` and `wing_cl_max`. The run summary records the profile ID, declared status, source and schema. Profiles use `profile_schema = 1` by default. The FNV-1a fingerprint covers the parsed profile assignments, sorted by key with comments removed. A separate fingerprint covers the resulting scenario assignments including overrides. Record the seed and simulator revision too.

Supply aligned, independently recorded SI measurements with columns `t_s,command_n,thrust_n,speed_mps,drag_mps2`. Use signed in-plane airspeed and the corresponding isolated drag acceleration. The first-order fit steps the motor exactly over each time interval, with the command held, to estimate its lag, and fits the drag. The companion metrics file compares both coefficients against the generic profile on the second recording and records both SHA-256 digests. Two different files are necessary but cannot establish independence. A calibrated profile is a fit. Reserve `independently_validated` for external evidence after separate review. No supplied aircraft has that designation.

### Measured aircraft, and your own

| Profile | Where the numbers come from |
| --- | --- |
| `models/crazyflie_2x.cfg`, `models/crazyflie_21_brushless.cfg` | [Crazyflow](https://github.com/learnsyslab/crazyflow)'s parameters identified from the real aircraft: mass, thrust, motor response, drag and torque. Its Crazyflie 2.x inertia is provisional. Hover power is from the maker's flight times of 7 and 10 minutes |
| `models/crazyflie_21_benchmark.cfg`, `models/crazyflie_21_nanobench.cfg` | Fitted here to recorded flights and [scored on others](#how-well-it-predicts-real-flights) |
| `models/dji_mavic_3_classic.cfg`, `models/dji_mini_4_pro.cfg`, `models/dji_air_3.cfg` | Hover power and drag from [the maker's data sheet](#aircraft-from-a-data-sheet) |
| `models/px4_log_quad.cfg` | Fitted here to a quadcopter's public PX4 flight log |
| `models/euroc_drag.cfg` | Drag only, fitted to recorded flights (below) |

Fly the Crazyflies small and slow, for example `survey = 5 -5 25 5`, `altitude = 12`, `cruise_speed = 2` and little wind.

To match your own aircraft, give `fitlog` a PX4 log (`.ulg`) of an ordinary flight:

```sh
python -m kestrel_tools.fitlog my_flight.ulg --output my_drone.cfg --mass 1.4 --arm 0.23
./build/kestrel_sim scenarios/nominal.cfg --profile my_drone.cfg
```

It fits full thrust over weight, motor lag, sideways drag with the wind beside it, hover power and pack energy. The first 60% of the time in the air is fitted, and the rest scores the result against the generic numbers. A value that predicts no better than the generic one is left out, and the profile says why.

On the public log's unseen part, the fitted drag of 0.162 /s predicts sideways force to 0.43 m/s², against 0.48 with the generic 0.35. That log records thrust commands 20 times a second, too seldom to show motor lag, so the lag was left out. Full thrust is estimated from the hover command as if thrust grew in proportion to it, which understates most propellers. Mass, inertia and arm length do not show in a log.

### A fit on two recorded flights

The [EuRoC MAV dataset](https://projects.asl.ethz.ch/datasets/euroc-mav/) from Burri et al. includes IMU samples and a motion reference. Download the CSVs separately using the existing EuRoC tool. From the repository root, run

```sh
python -m kestrel_tools.euroc V1_01_easy
python -m kestrel_tools.euroc V1_02_medium
python -m kestrel_tools.profiles data/euroc/V1_01_easy --euroc-drag --holdout data/euroc/V1_02_medium --output runs/calibration/euroc.cfg
./build/kestrel_sim scenarios/nominal.cfg --profile models/euroc_drag.cfg --out runs/drag
```

The estimator aligns each reference sample to the nearest IMU timestamp within 2.5 ms, removes the recorded accelerometer bias, rotates reference velocity into the IMU frame and averages over 100 ms. It estimates a fixed thrust axis from the training recording and fits lateral specific force against lateral velocity in the perpendicular plane. The assumptions are still indoor air and roughly level flight on average. Both sequences were inspected during development. Only V1_01_easy sets the coefficient and axis.

The example uses 1,435 training windows and 835 evaluation windows. The fitted coefficient is 0.159/s. On V1_02_medium the RMS magnitude of the horizontal acceleration residual was 0.477 m/s², compared with 0.485 m/s² for the generic 0.35/s coefficient. The small improvement is specific to these recordings. Tilt, motion of the sensor relative to the hub, timing and bias errors can affect this comparison. Motor lag, inertia, mass and energy parameters remain generic. The local metrics file includes SHA-256 hashes of all four inputs.

### How well it predicts real flights

`kestrel_tools.predict` starts Kestrel's rotor model at every moment of a recorded flight and lets it fly half a second on the rotor speeds the aircraft recorded, never corrected. The score is how far it ends up from the recorded motion. Aircraft numbers are fitted on some flights and scored on others.

The first test is the [nano-drone benchmark](https://github.com/idsia-robotics/nanodrone-sysid-benchmark) of Busetto et al. ([paper](https://arxiv.org/abs/2512.14450)): a 45 g Crazyflie 2.1 Brushless in motion capture, with its rotor speeds measured. As its protocol says, the fit used the Square, Random and Chirp flights and the score comes from the three Melon flights. The model was committed before it was scored on them. Mean errors after half a second, and added up over its 50 steps:

| Model | Position, m | Velocity, m/s | Attitude, rad | Body rates, rad/s |
| --- | ---: | ---: | ---: | ---: |
| Nothing changes | 0.680 / 17.8 | 1.475 / 38.9 | 0.304 / 8.21 | 0.884 / 29.1 |
| Physics (published) | 0.127 / 2.32 | 0.578 / 10.6 | 0.254 / 5.10 | 0.884 / 29.1 |
| Neural residual (published) | 0.171 / 4.05 | 0.572 / 12.6 | **0.227** / 6.06 | 0.901 / 35.6 |
| Physics and neural residual (published) | **0.112** / 2.36 | 0.556 / 10.4 | 0.231 / 6.15 | **0.598** / 29.0 |
| LSTM (published) | 0.257 / 5.97 | 0.741 / 16.7 | 0.233 / 5.65 | 1.241 / 35.8 |
| **Kestrel, fitted** | 0.114 / **2.10** | **0.519** / **9.93** | 0.240 / **5.06** | 0.777 / **28.0** |
| Kestrel, as it flies in the simulator | 0.256 / 3.75 | 1.414 / 26.5 | 0.581 / 16.4 | 3.794 / 96.8 |

Over the whole half second Kestrel has the lowest total error in all four. At its end the hybrid model is better on position and much better on body rates, and all three learned models are better on attitude. After a single step the published physics model is slightly better on velocity (0.0080 against 0.0082). Kestrel's rows are added up the way the benchmark's own script does it, which reproduces the published "nothing changes" row to every digit.

**The last two rows are the same aircraft.** A flight controller keeps the real net moment on an airframe close to zero, so most of the net moment a model works out is the model's own error. The fitted row therefore believes only 16 % of it about the level axes and 25 % about the vertical one, and cancels part of what it sees at the start. Those four shares belong to reading a recording, not to the aircraft. The simulator does not use them. Without them the rotor speeds alone do not say how a small drone turns: attitude and rates come out worse than assuming that nothing changes.

What the training flights showed:

- **Thrust.** With one lift slope (0.30) the blade-element propeller misses the accelerometer by 0.21 m/s², against 0.31 for thrust that only follows rotor speed squared.
- **Drag** grows in proportion to airspeed, 0.38 /s. A part with speed squared did not show below 3 m/s.
- **A moment tips the airframe back as it flies**, far stronger than rotor drag at the rotors' real height gives. The fit puts them 61 mm above the centre of mass, more than the arms are long. That is an effective number. It fits the wake of a moving drone leaning back over its rear rotors, but a model of that wake predicted no better, so it was left out.
- **The recordings have a floor.** Rotor speeds explain 92 to 98 % of what the accelerometer felt, but only 57 to 87 % of what the recorded velocity implies. No model can score below that noise.

The generic airframe was left as it is. A 45 g drone says little about a 1.5 kg one.

The second aircraft is the Crazyflie 2.1 of [NanoBench](https://github.com/syediu/nanobench) ([paper](https://arxiv.org/abs/2603.09908)), 41 g with brushed motors, which recorded motor commands and battery voltage instead of rotor speeds. Fitted on five kinds of trajectory (36 flights) and scored on six others, after half a second:

| Model | Position, m | Velocity, m/s | Attitude, rad | Body rates, rad/s |
| --- | ---: | ---: | ---: | ---: |
| Nothing changes | 0.309 | 0.366 | **0.075** | **0.392** |
| **Kestrel, fitted** | **0.075** | **0.344** | 0.125 | 0.486 |
| Kestrel, as it flies in the simulator | 0.436 | 2.242 | 0.620 | 9.654 |

From commands Kestrel knows where the drone is going, and not how it turns. Fitted only on the two excitation flights, as the paper splits them, it does worse than "nothing changes" on velocity, attitude and rates (0.255 m, 1.54 m/s, 0.61 rad, 2.12 rad/s): how far to believe the moments depends on how the aircraft is flown. The published table cannot be compared, because the repository holds 107 of the 172 flights it was made from, 20 of them copies. In 42 files a few samples were lost, and no prediction here runs across such a hole. Two things did carry over. Thrust falls with the square of battery voltage, as Kestrel has it (a median miss of 0.11 m/s² over 36 flights, 0.32 without the voltage), and the motors lag by 0.09 s.

All scores are in [prediction.json](results/prediction.json). The recordings are not part of Kestrel: the first set states no licence. With its CSV files in `data/nanodrone`:

```sh
python -m kestrel_tools.predict fit data/nanodrone/{square,random,chirp}*.csv --profile models/crazyflie_21_brushless.cfg --set mass_kg=0.045 thrust_to_weight=1.813 --hold inertia yaw_moment --shares --output runs/mine.cfg
python -m kestrel_tools.predict score data/nanodrone/melon*.csv --profile runs/mine.cfg --joined
```

This gives the scores above to within half a percent; the profile that was scored is [`crazyflie_21_benchmark.cfg`](../models/crazyflie_21_benchmark.cfg). `--plain` scores the aircraft as the simulator flies it, and without `--joined` each flight is scored on its own.

### Aircraft from a data sheet

`python -m kestrel_tools.datasheet` builds an aircraft from some of its maker's published numbers and flies it against the rest. Hover time and pack energy give the hover's power. The range at its stated speed gives the drag. Nothing else is fitted.

| Published number | Maker | Kestrel | Off by |
| --- | ---: | ---: | ---: |
| Mavic 3 Classic, minutes at 32.4 km/h | 46 | 52.4 | +14 % |
| Mavic 3 Enterprise, minutes hovering | 38 | 38.6 | +2 % |
| Mavic 3 Enterprise, minutes at 32.4 km/h | 45 | 50.7 | +13 % |
| The same with the EU battery and quiet propellers, minutes hovering | 30 | 33.6 | +12 % |
| ... and at 32.4 km/h | 36 | 44.0 | +22 % |
| Mini 4 Pro, minutes at 21.6 km/h | 34 | 34.5 | +1 % |
| Mini 4 Pro with the Plus battery, minutes hovering | 39 | 35.3 | -9 % |
| ... minutes at 21.6 km/h | 45 | 40.1 | -11 % |
| ... km at 44.3 km/h | 25 | 22.3 | -11 % |
| Air 3, minutes at 28.8 km/h | 46 | 53.4 | +16 % |

These ten set nothing. The average miss is 11 %. The hover times, and the ranges of the Mavic 3 Classic (30 km) and Mini 4 Pro (18 km), were used, so that they come out right says nothing. The Air 3's page gives no speed for its range, so it flies on the generic drag, and that is too much: it would lean 40° at its top speed, past the maker's limit of 35°. The other two lean 32° and 30°. Kestrel leaves out what cameras and computers draw, which flatters the slow flights. Inertia, thrust to weight and the propellers' figure of merit are not published and stay assumed. The numbers and their sources are in [datasheets.json](../models/datasheets.json), the comparison in [datasheet.json](results/datasheet.json).

Every one of these drones lasts longer flying slowly than hovering. Kestrel's battery could not do that, because its drain only grows with speed. `rotor_merit` works the drain out from the rotors instead (see [Rotor aerodynamics](REFERENCE.md#rotor-aerodynamics)).

## Trainer, runway and flight envelope

Build the optional Python module. Run `python -m kestrel_tools.envelope --out runs/trainer` to produce a speed, altitude and payload sweep, a trim linearization, an elevator response, a lift-transfer trace, runway scores and a lift-slope sensitivity sweep. Add `--plot` with Matplotlib installed to draw the envelope. The maneuver output starts the level, 15° bank and power-off glide cases from the same trim at 20 m/s and 100 m. It reports pitch and roll, descent rate, altitude, airspeed, lift-rotor thrust and the sum of translational kinetic and potential energy. A failed solver reports its residual and leaves performance fields empty. It does not establish a physical limit.

```python
from kestrel_tools.envelope import trainer, trim, linearize

plane = trainer(altitude=100)
x, u = trim(plane, speed=20, altitude=100)
A, B = linearize(plane, x, u)
plane.advance(u, 1.0)
print(plane.state(), plane.loads(u))
```

The native `kestrel::Trainer` is an independent flight experiment alongside the mission simulator. Use NED metres, NED velocity, roll/pitch/yaw in radians and body angular rates in rad/s. Inputs in order are throttle, aileron, elevator, rudder, flaps, wheel brake and lift rotors. Primary surfaces accept −1 to 1 and the other inputs accept 0 to 1. Only `hybrid=True` permits lift rotors. The trainer integrates body moments and forces on a rotation matrix, with a smooth post-stall approximation. The hybrid example continuously transfers load between the rotors and wing. Existing waypoint VTOL missions retain their original transition logic.

Three independent spring-damper contacts model a straight northbound runway. Friction, grade and sinusoidal surface roughness are configurable. The example compares two friction coefficients. The hard-landing flag uses the trainer's illustrative 2.5 m/s threshold. Results report first contact, sink rate, peak load, lateral deviation, bounce count, takeoff distance and stopping distance. A distance of −1 means that event has not occurred.

The trim solver assumes still air. It outputs continuous A and B matrices in state order with four input columns (throttle and the three main surfaces). Poles include neutral position modes. The endurance estimate uses a 200 Wh battery, 70% propulsion efficiency and 8 W avionics. These coefficients are illustrative, with no aircraft certification or measured performance claim.

## Training and 3D geometry

```python
from kestrel_tools.flight_env import FlightEnv, vector_env
from kestrel_tools.geometry import depth_camera, point_cloud

env = FlightEnv(task="survey", agents=2, config="scene_boxes=10 8 -9 11 9 0")
obs, info = env.reset(seed=42)
obs, reward, terminated, truncated, info = env.step([[0, 0, -1], [0, 0, -1]])
points, ids = point_cloud(env.world)
depth, labels = depth_camera(env.world)
```

The Gymnasium tasks are `hover`, `altitude`, `waypoint`, `landing`, `energy`, `wind` and `survey`. Each agent has a row of observations with a NED goal offset, estimated velocity, estimated quaternion (wxyz), measured body rates, charge fraction, ground switch and route progress. Velocity actions in [-1,1] scale to 5/5/2 m/s in NED. Use `controls="motors"` for four individual thrust fractions in [0,1]. Control runs at 10 Hz over 200 Hz physics. The team shares its reward. Progress pays by distance and settled waypoints, energy mode charges for battery use, and ground contact above 2.5 m/s, impact or exhaustion ends the episode. Scoring uses truth. For independent parallel trials, create `vector_env(4, task="hover")` under a Python main guard and call `close()` when done. See the feedback baseline in `tools/tests/test_flight_world.py`.

The native `World` API takes a scenario string, seed, list of launch pads and rate in Hz. It runs the multirotor physics and a separate GPS, barometer, compass and inertial filter per quad. It supports terrain, timed wind changes, rotor wakes, GPS outages and battery settings. It bypasses the mission executive. Supply all vehicles' actions together. The shared clock advances only after input validation. A collision stops the world. Call `sample()` to access truth for analysis. `time_s` is the world timestamp. `saturated` tracks the 5 m/s² velocity-loop limit or a direct rotor command reaching either endpoint during the most recent step.

Set `scene_boxes` to groups of six metres (minimum north/east/down, maximum north/east/down). The GeoJSON helper `geometry.buildings(collection, (lat, lon))` converts local Polygon footprints into axis-aligned bounding boxes. Heights are relative to the launch datum. Rotated or concave buildings will occupy extra space. The native survey and shared world test swept contacts against the boxes. A forward depth camera and a multi-channel lidar share the same ray queries, independent of the downward stereo experiment. Both return building IDs in input order starting at 1, 0 for terrain and -1 for a miss. The cloud uses body coordinates and takes a simultaneous scan. Misses are NaN. Save arrays with `numpy.savez_compressed`.

### LiDAR mapping and replanning

```sh
python -m kestrel_tools.voxel experiments/voxel.cfg --goal 18 0 -3 --output runs/voxels.npz
```

The GPS-denied example takes off from a clear pad, climbs over a wall, then descends under a suspended obstruction. Change the scene boxes to try other layouts. The planner receives only estimated poses and simulated ranges. Every 200 ms it clears cells along rays, inflates hits by one cell, and searches six connected directions through observed free space. When the goal is unseen it flies toward a reachable boundary of known space. The NPZ contains estimated NED path samples and occupied and traversable cell centres in metres. The final truth error is used only for scoring. Success requires estimated arrival and at most 1 m of actual error.

The Python World option `visual_odometry=True` adds delayed simulated body velocity, including configured VO outages. It defaults off. The example assumes low VO bias, stationary obstacles, a level pad and ideal ranges. The map keeps hits for the whole flight, so drift can leave false obstacles. One-metre cells, finite beams and controller lag can miss thin obstacles or cut corners. Goals are limited to ±24 m north/east and 2–12 m altitude. The search stops on contact, a blocked route, estimated arrival or a 40 s timeout. Frontier selection is greedy and can revisit a dead end.

## Local autopilot comparison

Run on Linux with the native Python extension, the repository requirements and local SITL builds. Tested with PX4-Autopilot v1.15.4 (`make px4_sitl_default`) and the ArduCopter 4.7.3 Linux SITL executable. These commands launch simulation processes in separate working directories. Use an isolated machine or container with the simulation ports free. No external vehicles or ground stations are needed.

```sh
python -m kestrel_tools.sitl --px4 /px4 --ardupilot /ap/arducopter --output runs/comparison
python -m kestrel_tools.sitl --px4 /px4 --ardupilot /ap/arducopter --fleet px4 ardupilot --output runs/team
```

The first command runs a Kestrel velocity-feedback reference, PX4 and ArduPilot separately. Omitting a path skips that simulator. The second uses two separate flight stacks, sensor streams and telemetry links in a shared world. Repeat a name for multiple instances. The limit is ten participants because PX4 assigns ten distinct local telemetry ports. Launch pads are 14 m apart. The simulator advances only when the motor commands due for that tick arrive. ArduPilot exchanges JSON and PWM at 1 kHz with a 250 Hz scheduler. PX4 exchanges MAVLink HIL frames at 250 Hz. A mixed run holds each PX4 command for four physics ticks. Each simulator boots on level ground. A process exit, missing response after startup, stale navigation or a collision stops the experiment.

Use a fresh output folder. `experiment.json` records the seed, conditions, NED path, executable digests and available build labels. For PX4 the generated version header must match the compiled binary. The ArduPilot build label comes from the executable. `comparison.csv` and `comparison.json` summarize each vehicle. The trace and event files are in separate instance folders. A nonzero exit indicates an incomplete experiment. Inspect the local logs before retrying.

Each pilot uses its own navigation estimate to reach five local waypoints at 6 m above the pad, then lands. The reference uses the native rotor controller and the Python survey follower. The external stacks supply individual motor commands. Time starts at the first armed sample and ends at disarm on the ground. Route error is the distance from truth to the current 3D leg. Minimum separation is measured between vehicle centers at every physics step. The report compares the latest reported local position with truth at 10 Hz, including telemetry delay and local origin offsets. Touchdown speed is the largest recorded downward contact speed. Battery use comes from the same illustrative pack model. PX4 receives noisy GPS positions and ideal velocities. ArduPilot synthesizes navigation observations internally from the JSON state. The stacks have different estimators, sensor timing and landing logic. A single run cannot rank them.

For example, a seed 3 run of the first command gave these results. Startup timing can change the numbers.

| Controller | Waypoints | Elapsed (s) | Position RMS (m) | Landing error (m) | Charge used (%) |
|---|---:|---:|---:|---:|---:|
| Kestrel | 5/5 | 27.6 | 0.22 | 0.14 | 2.83 |
| PX4 | 5/5 | 32.0 | 1.30 | 0.03 | 2.80 |
| ArduPilot | 5/5 | 37.0 | 0.13 | 0.28 | 3.20 |

## Flying a real autopilot

`kestrel_pilot` puts Kestrel's mission logic, 3-D routes and safety monitor in charge of an aircraft that PX4 or ArduCopter flies. It runs on a computer aboard, reads the autopilot's position over MAVLink, and sends velocities back.

**It has flown simulated aircraft only.** It is one C++ program with nothing else to install. CI flies it on PX4 v1.15.4 over Kestrel's physics. ArduCopter has not been tried. No real aircraft has flown it.

```sh
./build/kestrel_pilot --connect /dev/ttyUSB0 --plan survey.cfg --check   # checks and plan, nothing else
./build/kestrel_pilot --connect /dev/ttyUSB0 --plan survey.cfg
./build/kestrel_pilot --connect udpin:127.0.0.1:14540 --plan survey.cfg --simulator --takeoff   # PX4 SITL, flown from the ground
```

An installed copy runs it as `kestrel pilot`. `--connect` takes a serial port (`--baud`, 921600 by default), `udpin:`, `udpout:` or `tcp:` with a host and port. The link must speak MAVLink 2.

The plan is a scenario file with a survey or waypoints, height, speed, fence and no-fly zones. For a flight among buildings, add the lines from `City.scenario()`. The plan's origin is the launch point, below where you hand over control, so a plan with a `home` of its own is refused.

1. Arm, take off and hover over the launch point yourself.
2. Select Offboard (PX4) or Guided (ArduCopter). The mission starts. After PX4's own take-off, wait until PX4 is in Hold: it goes there when the take-off ends, even if you selected Offboard at that instant.
3. Select any other mode to take over. Kestrel stops at once and does not switch back. Select Offboard or Guided again to carry on: it flies on to the next waypoint from wherever you left the aircraft, or back to the landing point if it was already landing.
4. At the end, or on a low battery or another return, it flies back over the launch point and orders the autopilot to land, again every 2 seconds until the autopilot does.

It never arms the aircraft or changes its mode. It goes quiet when the position is half a second old, or when the heartbeat, battery level or position accuracy is missing. The autopilot's own failsafe for lost offboard control then takes over, so set and test that first. It refuses to start on anything but a rotorcraft, or without a 3D fix, 5 m accuracy, half a battery and a plan inside the fence.

Before a real flight, try the plan in PX4's or ArduPilot's simulator, then on the aircraft with the propellers off, then over open ground with a second person watching. Follow your local rules. Kestrel's estimator is not used here: the autopilot's own is. Yaw is left to the autopilot, and other aircraft are not avoided.

Anything that can reach the MAVLink link can command the aircraft. A network address other than the computer's own needs `--signing-key` with the autopilot's key, or `--allow-unsigned`.

## Paired validation runs

```sh
python -m kestrel_tools.flight_checks --out runs/validation/paired --seeds 5 --plot
```

The two visual runs use the same seed and differ by one featureless patch. The report samples the third strip from 150 through 190 seconds and checks recovery. The weather runs compare three temperatures at two launch elevations with the same VTOL and route. The CSVs include outcomes for every seed. Plotting requires Matplotlib. The charts average the seed results at each condition.

When scene vision or the atmosphere is enabled, the native simulator writes an additional 10 Hz `environment.csv` file. It includes density, pressure, true airspeed, dynamic pressure, required lift and rotor assistance per unit mass during aerodynamic wing flight, remaining charge, texture quality and rejection. Unused force fields are zero. Texture quality defaults to one with scene vision off. The original telemetry column layout stays unchanged.

## Weather

```sh
./build/kestrel_sim scenarios/vtol_aero_wind.cfg --profile models/coastal_weather.cfg --out runs/coastal
python -m kestrel_tools.profiles weather.csv --output runs/imported.cfg
```

The optional lower-atmosphere model applies a 6.5 K/km lapse rate, hydrostatic pressure and the ideal gas law. Set `site_elevation` in metres, `sea_pressure` in Pa and `ambient_temp` in °C at the site. Density affects wing forces, rotor thrust headroom, drag and hover demand. A wind zone uses north, east, radius, and three additional NED velocity components. It fades smoothly to zero at its edge. A negative last component models an updraft. Ridge lift uses the local slope and mean wind. These are simplified wind fields.

The weather importer takes a time-ordered CSV with columns `t_s,wind_mps,from_deg,temp_c,pressure_pa,visibility_m,rain_mm_h`. It holds the first row's atmospheric conditions and translates subsequent winds into timed changes. Use sea-level pressure. Precipitation and visibility affect camera contrast.
