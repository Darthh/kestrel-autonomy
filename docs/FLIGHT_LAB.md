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

## Weather

```sh
./build/kestrel_sim scenarios/vtol_aero_wind.cfg --profile models/coastal_weather.cfg --out runs/coastal
python -m kestrel_tools.profiles weather.csv --output runs/imported.cfg
```

The optional lower-atmosphere model applies a 6.5 K/km lapse rate, hydrostatic pressure and the ideal gas law. Set `site_elevation` in metres, `sea_pressure` in Pa and `ambient_temp` in °C at the site. Density affects wing forces, rotor thrust headroom, drag and hover demand. A wind zone uses north, east, radius, and three additional NED velocity components. It fades smoothly to zero at its edge. A negative last component models an updraft. Ridge lift uses the local slope and mean wind. These are simplified wind fields.

The weather importer takes a time-ordered CSV with columns `t_s,wind_mps,from_deg,temp_c,pressure_pa,visibility_m,rain_mm_h`. It holds the first row's atmospheric conditions and translates subsequent winds into timed changes. Use sea-level pressure. Precipitation and visibility affect camera contrast.
