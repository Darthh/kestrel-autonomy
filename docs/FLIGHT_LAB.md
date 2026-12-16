# Flight experiments

The new models are opt-in. Use the native simulator for matched seeds and the Python module for live camera experiments. Run from the repository root after building with `-DKESTREL_PYTHON=ON` and installing requirements. Set `PYTHONPATH=tools` (PowerShell uses `$env:PYTHONPATH='tools'`).

## Ground texture and stereo odometry

```sh
./build/kestrel_sim scenarios/flow_survey.cfg --out runs/texture --seeds 1-20 --set scene_vision=1 --set "map_featureless=0 0 2000"
python -m kestrel_tools.camera scenarios/flow_survey.cfg --seconds 10 --output runs/stereo
```

The fast model samples local ground contrast and attenuates it with illumination, visibility and rain. It withholds flow and visual odometry below a normalized contrast of 0.35. Inspect `texture_lost` and `texture_restored` in the events. This heuristic does not simulate the optics of water.

The Python camera replaces the velocity generator inside a running flight. It renders two downward views of a synthetic textured plane at launch elevation. It uses the native scene contrast, with a separately seeded high-resolution texture. OpenCV rectifies the images, triangulates corners, tracks motion and solves for the camera pose change. Only image-derived velocity enters the usual delayed measurement queue. The output directory is optional. It contains calibration and one compressed stereo pair per capture with depth, NED position, quaternion and time. Select a fresh directory per recording. Mount is a rotation vector in radians, focal length is in pixels, baseline in metres and blur is the previous frame fraction. External camera callbacks cannot be checkpointed. Test in flat, low-altitude scenes. The analytic default is much faster.

## Vehicle profiles and independent evaluation

```sh
./build/kestrel_sim scenarios/nominal.cfg --profile models/survey_quad.cfg --out runs/quad
./build/kestrel_sim scenarios/nominal.cfg --profile models/survey_hex.cfg --out runs/hex
python -m kestrel_tools.profiles training.csv --holdout evaluation.csv --output runs/fitted.cfg
```

A profile overlays the scenario and explicit `--set` assignments take precedence. The example quad and hex are illustrative. The gear geometry uses metres, principal inertia uses kg m², and the loaded horizontal centre of gravity is relative to the hub. Hover power is mechanical watts. Pack watt-hours and conversion efficiency set the percentage drain at hover. Wing profiles accept `wing_area_per_mass`, `wing_cd0` and `wing_cl_max`. The run summary records the profile ID, declared status and source.

Supply aligned, independently recorded SI measurements with columns `t_s,command_n,thrust_n,speed_mps,drag_mps2`. Use signed in-plane airspeed and the corresponding isolated drag acceleration. The first-order fit uses each time interval to estimate motor lag and drag. The companion metrics file compares both coefficients against the generic profile on the second recording and records both SHA-256 digests. Two different files are necessary but cannot establish independence. A calibrated profile is a fit. Reserve `independently_validated` for external evidence after separate review. No supplied aircraft has that designation.

## Trainer, runway and flight envelope

Build the optional Python module. Run `python -m kestrel_tools.envelope --out runs/trainer` to produce a speed, altitude and payload sweep, a trim linearization, an elevator response, a lift-transfer trace, runway scores and a lift-slope sensitivity sweep. Add `--plot` with Matplotlib installed to draw the envelope. A failed solver reports its residual and leaves performance fields empty. It does not establish a physical limit.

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

## Weather

```sh
./build/kestrel_sim scenarios/vtol_aero_wind.cfg --profile models/coastal_weather.cfg --out runs/coastal
python -m kestrel_tools.profiles weather.csv --output runs/imported.cfg
```

The optional lower-atmosphere model applies a 6.5 K/km lapse rate, hydrostatic pressure and the ideal gas law. Set `site_elevation` in metres, `sea_pressure` in Pa and `ambient_temp` in °C at the site. Density affects wing forces, rotor thrust headroom, drag and hover demand. A wind zone uses north, east, radius, and three additional NED velocity components. It fades smoothly to zero at its edge. A negative last component models an updraft. Ridge lift uses the local slope and mean wind. These are simplified wind fields.

The weather importer takes a time-ordered CSV with columns `t_s,wind_mps,from_deg,temp_c,pressure_pa,visibility_m,rain_mm_h`. It holds the first row's atmospheric conditions and translates subsequent winds into timed changes. Use sea-level pressure. Precipitation and visibility affect camera contrast.
