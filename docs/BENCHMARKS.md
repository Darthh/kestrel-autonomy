# Kestrel against other simulators

The same drone, the same flights and the same scorer in four open source simulators: Kestrel, [PX4](https://github.com/PX4/PX4-Autopilot) with [Gazebo](https://gazebosim.org), [RotorPy](https://github.com/spencerfolk/rotorpy) and [Project AirSim](https://github.com/iamaisim/ProjectAirSim). A [workflow](../.github/workflows/benchmarks.yml) flies them every Monday and on demand. The tables here are from one run, all on one machine except PX4's flights that lose GPS:

<!-- benchmark:machine -->
GitHub's ubuntu-24.04 runner, AMD EPYC 7763 64-Core Processor, 4 threads, 2026-12-28, [run 52397910792](https://github.com/Darthh/kestrel-autonomy/actions/runs/52397910792).
<!-- /benchmark:machine -->

**Two rows for Kestrel.** RotorPy and Gazebo treat a rotor's thrust as a matter of its speed alone. Kestrel's rotors also feel the air they fly through, as real ones do, so by default it flies differently from them. `rotor_aero = 2` gives it [RotorPy's rotor equations](../THIRD_PARTY_NOTICES.md) instead. That row compares the simulators on the same physics, and the other shows Kestrel as it comes.

**Where Kestrel loses**

- **Matching the textbook, as it comes.** RotorPy and Gazebo stay within 4 mm of the textbook equations on every flight here, because those are their equations. Kestrel's own rotors do not follow them.
- **Survey time.** RotorPy is 5 s faster round the survey. It takes the corners at 3.9 m/s, twice as fast as Kestrel.
- **Track record.** PX4 flies real drones. Kestrel has flown only simulated ones, and no table here shows that difference.

**Where Kestrel wins**

- **Following a path.** Kestrel's survey path error was 0.06 m RMS and 0.48 m at worst, corners included. PX4 recorded 0.27 m RMS and RotorPy 0.40 m RMS. Both peaked at 1.17 m.
- **Flying on without GPS.** The median distance from the last corner across ten flights was 2.21 m for Kestrel and 7.09 m for PX4. [The camera model](#losing-gps-part-way) uses the errors Kestrel's filter expects.
- **Climbing like a real propeller**, as it comes. Within 1.4 points of the wind tunnel at every speed. The others need next to no extra rotor speed, unless RotorPy is lent another drone's figure.
- **Speed.** Kestrel ran the physics at 804 times real time and the full survey at 316 times real time. Project AirSim reached 621 and 176 respectively. [The speed table](#speed) details the workloads.

**A correction.** Until this version the survey was scored from the moment a drone came within 4 m of the first corner. It was then still on its way there, so the worst distance of all four simulators, 3 to 4 m, was only that first moment, and this page called Kestrel's 3.8 m a bad corner. Scoring now starts where each one passes the first corner. The rule is the same for all four, and all four score better for it.

## The drone and the flights

[`benchmarks/mission.json`](../benchmarks/mission.json) defines both, and every adapter reads it. The drone is PX4's own x500, as its Gazebo model describes it:

| | |
| --- | --- |
| Mass | 2.064 kg |
| Moments of inertia | 0.0239, 0.0239 and 0.0439 kg m² |
| Rotors | Four at ±0.174 m, 0.058 m above the centre of mass, 11 inches across |
| Thrust | 8.55 × 10⁻⁶ N per (rad/s)², up to 1000 rad/s: 1.7 times the weight |
| Rotor drag | 8.06 × 10⁻⁵ N per rad/s of rotor speed and m/s of air across it: 0.12 /s in a hover |
| Motor | 0.02 s time constant |
| Body drag | None |

They do not all model the same things, and no setting makes them:

| | Kestrel | PX4 with Gazebo | RotorPy | Project AirSim |
| --- | --- | --- | --- | --- |
| Thrust at a given rotor speed | Falls when climbing, rises when moving forward (blade-element theory). With RotorPy's rotors: constant | Constant | Constant. Has a term for climbing, but no figure for this drone | Constant |
| Drag | At each rotor, with rotor speed | At each rotor, with rotor speed | At each rotor, with rotor speed | On the body's sides, with the square of airspeed. Sized here to match at 5 m/s |
| Motor lag | On thrust. With RotorPy's rotors: on rotor speed | On rotor speed. In PX4's own flights the x500 keeps its 0.0125 s up and 0.025 s down | On rotor speed | On thrust |
| Its autopilot flies on | Its own estimate from simulated sensors | EKF2's estimate from simulated sensors | The true state | The true state |

## Flight physics

No simulator's autopilot flies here. The hover and the climb and descent get fixed motor commands. In the others one small [controller](../benchmarks/flights.py), the same code everywhere, reads the true state 250 times a second and sets the four motor speeds. The yardstick is the textbook: a rigid body, thrust with the square of rotor speed, a first-order motor and drag at each rotor, integrated finely.

<!-- benchmark:physics -->
| RMS distance from the textbook flight (m) | Kestrel | Kestrel, RotorPy's rotors | Kestrel, simple rotors | RotorPy | RotorPy, with inflow | Gazebo | Project AirSim |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Hover, 10 s | 0.006 | 0.000 | 0.000 | 0.000 | 0.002 | 0.000 | 0.136 |
| Climb and descent, 10 s | 8.732 | 0.003 | 0.002 | 0.000 | 6.126 | 0.000 | 0.244 |
| Step to 5 m/s, 12 s | 0.663 | 0.002 | 0.400 | 0.000 | 0.087 | 0.004 | 0.388 |
| Figure eight, 60 s | 0.561 | 0.000 | 0.326 | 0.000 | 0.078 | 0.004 | 0.350 |
| Holding still as a 5 m/s wind starts, 15 s | 0.693 | 0.000 | 0.407 | 0.000 | 0.065 | 0.001 | 0.415 |
<!-- /benchmark:physics -->

The next comparison pairs Kestrel with each independent plant over the time they both flew. Positions in each recording are relative to its own starting point. The table measures disagreement between models. The results file also includes peak separation.

<!-- benchmark:paired -->
| RMS distance from Kestrel (m) | RotorPy | RotorPy, with inflow | Gazebo | Project AirSim |
| --- | ---: | ---: | ---: | ---: |
| Hover, 10 s | 0.006 | 0.004 | 0.006 | 0.140 |
| Climb and descent, 10 s | 8.732 | 2.661 | 8.732 | 8.493 |
| Step to 5 m/s, 12 s | 0.663 | 0.731 | 0.663 | 0.776 |
| Figure eight, 60 s | 0.561 | 0.612 | 0.561 | 0.667 |
| Holding still as a 5 m/s wind starts, 15 s | 0.693 | 0.757 | 0.693 | 0.805 |
<!-- /benchmark:paired -->

With RotorPy's rotors Kestrel is as close to the textbook as Gazebo is: within 4 mm on every flight. Lend it the inflow figure that "RotorPy, with inflow" has, and it needs the same 4.9 % more rotor speed to climb at 4 m/s. A [test](../tools/tests/test_simulator_benchmarks.py) flies both. So Kestrel solves the equations it is given as well as the others do, and what is left in its own column is its rotors.

Three things explain nearly all of that column and the others:

- **Air through the rotors** is the whole of Kestrel's 8.7 m in the climb. The motors are told to give 10 % more thrust than the weight. In the textbook the drone speeds up for as long as that lasts. In Kestrel, and in RotorPy with inflow, the rotors lose thrust as it rises and the climb levels off. At 5 m/s forward, Kestrel also needs 4 % less rotor speed than in a hover. Nothing here checks that figure against a measurement.
- **Where drag acts** is the 0.4 m that Kestrel's simple rotors and Project AirSim share in the last three flights. Both put drag at the centre of mass, so it does not tip the drone. Moving the textbook's drag there gives the same 0.4 m.
- **Gravity** is Project AirSim's drift in the hover: it uses 9.80665 m/s², the mission 9.81.

"Kestrel, simple rotors" is the setting `rotor_aero = 0`. "RotorPy, with inflow" borrows the missing figure from the Hummingbird that comes with RotorPy, in proportion to its rotor drag.

**The textbook is not a real propeller.** A rotor that climbs meets air coming down through it and loses thrust, so it has to turn faster. The [UIUC wind tunnel](https://m-selig.ae.illinois.edu/props/volume-1/propDB-volume-1.html) measured by how much for an APC Slow Flyer 11x4.7, a propeller of this size:

<!-- benchmark:climb -->
| Extra rotor speed to climb at | Wind tunnel | Kestrel | Kestrel, RotorPy's rotors | Kestrel, simple rotors | RotorPy | RotorPy, with inflow | Gazebo | Project AirSim |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 m/s | 5.3 % | 5.6 % | 0.0 % | 0.0 % | 0.0 % | 2.4 % | 0.0 % | 0.1 % |
| 4 m/s | 11.8 % | 12.3 % | 0.0 % | 0.0 % | 0.0 % | 4.9 % | 0.0 % | 0.2 % |
| 6 m/s | 18.7 % | 20.1 % | 0.0 % | 0.0 % | 0.0 % | 7.4 % | 0.0 % | 0.3 % |
<!-- /benchmark:climb -->

Kestrel's propeller has the textbook figures it always has; nothing was fitted to this tunnel. But blade-element theory is made for this case, and the x500's own propeller has not been measured, so read the tunnel as typical of the size and not as the truth about this drone.

## A survey with each simulator's own autopilot

Four lanes of 120 m, 30 m apart, at 20 m height and 5 m/s, in a steady 3 m/s wind from the west. Each simulator flies it as it comes, with the cruise speed set. Scoring runs from where the drone passes the first corner until it reaches the last, on the true position. A corner counts as reached within 4 m, which is Kestrel's own setting; PX4 is told the same.

<!-- benchmark:survey -->
| Survey of 570 m at 5 m/s | Off the path, RMS (m) | Off the path, worst (m) | Time (s) | Top speed (m/s) | Energy (Wh) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Kestrel | 0.06 | 0.48 | 118 | 5.0 | 7.2 |
| Kestrel, RotorPy's rotors | 0.06 | 0.43 | 118 | 5.0 | 8.3 |
| RotorPy | 0.40 | 1.17 | 113 | 6.1 | 8.0 |
| PX4 with Gazebo | 0.27 | 1.17 | 123 | 5.1 | 8.5 |
| Project AirSim | 0.77 | 2.31 | 128 | 5.0 | – |
<!-- /benchmark:survey -->

- **Kestrel** follows the line of each lane and slows to under 2 m/s for the corner, where PX4 keeps 2.5 m/s and RotorPy 3.9.
- **RotorPy** has no missions. It flies a minimum-snap trajectory through the corners, starts at height and at speed, and overshoots the speed limit by a fifth in the turns. Its planner needs a point every 10 m: over 120 m legs it loses precision and the plan is useless.
- **Project AirSim** flies its `move_on_path_async` with its default look-ahead and gains.
- **Energy** is what it takes to turn the rotors. For PX4, RotorPy and Kestrel with RotorPy's rotors it goes with the cube of rotor speed, and they agree within 7 %. Kestrel's own rotors need less in forward flight than in a hover (`rotor_merit`), as [makers' data sheets](FLIGHT_LAB.md#aircraft-from-a-data-sheet) say real drones do. All have the same power in a hover. PX4's simulated battery is a timer. Project AirSim has battery models, which were not set up here.

## Losing GPS part way

The same survey, ten flights each. At the end of the first lane the GPS receiver loses its fix for good, with 450 m to go. Only two of the four can do this: RotorPy and Project AirSim's own controller fly on the true state and have no GPS to lose.

Both drones carry a camera that measures velocity over the ground 20 times a second, 80 ms late, with 0.1 m/s of noise, a slowly wandering error of about 0.15 m/s and a 2 % scale error. Kestrel simulates one. PX4 gets the same through its external vision interface, made from Gazebo's true velocity with the same errors. Kestrel is given the noise of PX4's simulated IMU, barometer and GPS.

<!-- benchmark:gps_loss -->
| GPS lost after the first lane | Finished | Off the path, RMS (m) | Off the path, worst (m) | Off the last corner (m) |
| --- | ---: | ---: | ---: | ---: |
| Kestrel | 10 of 10 | 0.70 (worst flight 1.00) | 1.90 (worst flight 2.17) | 2.21 (worst flight 3.10) |
| Kestrel, RotorPy's rotors | 10 of 10 | 0.71 (worst flight 1.11) | 1.85 (worst flight 2.55) | 1.92 (worst flight 3.16) |
| PX4 with Gazebo | 10 of 10 | 4.09 (worst flight 5.89) | 9.14 (worst flight 12.24) | 7.09 (worst flight 10.97) |
<!-- /benchmark:gps_loss -->

**Why PX4 drifts more.** Its EKF2 takes the camera's velocity as it comes. Kestrel's filter also estimates the camera's steady error, learns it while GPS still works, and subtracts it afterwards.

**What to hold against this result.** The sizes of the camera's errors are Kestrel's own defaults, and its filter is told them. A camera that fails in other ways would close the gap. PX4 has its default tuning, with the camera switched on and its delay and noise set. Someone who tuned it for this camera could do better.

The rest is close but not identical. Kestrel's GPS gives 5 positions a second and PX4's 30, and their compasses differ. Kestrel's flights repeat exactly from their seeds. PX4's do not, because it starts Gazebo without a fixed seed.

## Speed

One drone on one machine, one simulator at a time, each in 4 ms steps. "Physics alone" is the simulator stepping itself near a hover. The second column is the survey from take-off, flat out.

<!-- benchmark:speed -->
| Times real time | Physics alone | A whole survey with its autopilot |
| --- | ---: | ---: |
| Kestrel | 804 | 316 |
| Kestrel, RotorPy's rotors | 1,191 | 439 |
| Kestrel, simple rotors | 1,552 | – |
| RotorPy | 3.7 | 1.7 |
| Gazebo | 27.8 | – |
| PX4 with Gazebo | – | 8.4 |
| Project AirSim | 621 | 176 |
<!-- /benchmark:speed -->

They do not do the same work. Gazebo solves five jointed bodies with a general physics engine that can also handle contact, and PX4 runs its whole flight software beside it. Kestrel moves one rigid body, though its figure includes a navigation filter. RotorPy is Python around an adaptive integrator; for many drones at once it has a batched mode, which this does not measure. PX4 and Project AirSim fly their scored surveys at real time, and a second one for this table.

### Replay and report speed

Local Windows measurements on 2026-12-28 with an Intel Core Ultra 9 285. These measure the dashboard and saved-file reader separately from the simulator speeds above.

| Task | Baseline | Updated |
| --- | ---: | ---: |
| Open Monte Carlo directly, parent page requests | 150 | 56 |
| Parent page response bodies | 19.31 MB | 0.96 MB |
| Read ten flights and their ensemble for a score comparison | 378.1 ms | 2.27 ms |

For the first two rows, three fresh Chromium sessions per version opened `/live/#monte-carlo/gps_denied_survey/1` on a local server. The baseline used [the previous station](https://github.com/Darthh/kestrel-autonomy/blob/202bb95b8c1c0fbf05fa849955ac67c18378a7d9/dashboard/live/station.ts) with the same data and assets. Four seconds after the replay selector appeared, the parent page's resource timings were identical across repeats. These totals exclude the replay frame. The hidden station previously ran 48 simulated seconds and now stays idle until opened.

The last row compares `load_run` with and without `scores_only=True` for `gps_denied_survey` seeds 1–10, including reading `ensemble.json`. Seven alternating warm reads gave the medians above. Scores, checks and summaries matched. This excludes flying the scenarios and writing their files. The replay explorer still reads full telemetry.

## Installing

The shortest way found on Ubuntu 24.04 with no screen, graphics card or account, as [`benchmarks/install.sh`](../benchmarks/install.sh) does it.

<!-- benchmark:install -->
| Installing on Ubuntu 24.04 | Version | Minutes | On disk (MB) |
| --- | ---: | ---: | ---: |
| Kestrel | 237ef1bd63f5 | 2.3 | 208 |
| RotorPy | 3.0.0 | 0.2 | 459 |
| PX4 with Gazebo | PX4 v1.18.0, Gazebo 8.15.0 | 0.6 | 2,156 |
| Project AirSim | main at c229568e71 | 8.6 | 3,946 |
<!-- /benchmark:install -->

- **Kestrel** and **Project AirSim** are compiled from source. Kestrel's [releases](https://github.com/Darthh/kestrel-autonomy/releases) also have ready-made packages for Python, 4 to 8 MB. Project AirSim has downloads too, but with the Unreal Engine and of 0.8 GB or more; its small runtime has to be compiled, and most of the 4 GB is the build folder.
- **PX4 with Gazebo** is one Docker image, made by the PX4 project.
- **Pictures.** Without Unreal, Project AirSim has no cameras. Its camera and lidar simulation is a large part of what it is for, and this comparison leaves it out.

## Run it yourself

On GitHub, start **Simulator benchmarks** from the Actions tab. It takes about 15 minutes, 25 if Project AirSim has to be compiled again, prints these tables in its summary, and keeps every trajectory and PX4 log as artifacts. To publish a run:

```sh
gh run download RUN -n simulator-results -D docs/results
python benchmarks/score.py
```

The second command scores the trajectories in [`simulators.json`](results/simulators.json) again and rewrites the tables here and in the README. A [test](../tools/tests/test_simulator_benchmarks.py) fails if the file, the scorer and the pages disagree.

To add a simulator, write a class with `step(speeds)` that returns its state, as [`rotorpy_plant.py`](../benchmarks/rotorpy_plant.py) does in 50 lines.
