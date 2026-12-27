# Kestrel against other simulators

The same drone, the same flights and the same scorer in four open source simulators: Kestrel, [PX4](https://github.com/PX4/PX4-Autopilot) with [Gazebo](https://gazebosim.org), [RotorPy](https://github.com/spencerfolk/rotorpy) and [Project AirSim](https://github.com/iamaisim/ProjectAirSim). A [workflow](../.github/workflows/benchmarks.yml) flies them every Monday and on demand. The tables here are from one run, all on one machine except the flights that lose GPS:

<!-- benchmark:machine -->
<!-- /benchmark:machine -->

@@FINDINGS@@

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
| Thrust at a given rotor speed | Falls when climbing, rises when moving forward (blade-element theory) | Constant | Constant. Has a term for climbing, but no figure for this drone | Constant |
| Drag | At each rotor, with rotor speed | At each rotor, with rotor speed | At each rotor, with rotor speed | On the body's sides, with the square of airspeed. Sized here to match at 5 m/s |
| Motor lag | On thrust | On rotor speed. In PX4's own flights the x500 keeps its 0.0125 s up and 0.025 s down | On rotor speed | On thrust |
| Its autopilot flies on | Its own estimate from simulated sensors | EKF2's estimate from simulated sensors | The true state | The true state |

## Flight physics

No simulator's autopilot flies here. The hover and the climb and descent get fixed motor commands. In the others one small [controller](../benchmarks/flights.py), the same code everywhere, reads the true state 250 times a second and sets the four motor speeds. The yardstick is the textbook: a rigid body, thrust with the square of rotor speed, a first-order motor and drag at each rotor, integrated finely.

<!-- benchmark:physics -->
<!-- /benchmark:physics -->

@@PHYSICS@@

**The textbook is not a real propeller.** A rotor that climbs meets air coming down through it and loses thrust, so it has to turn faster. The [UIUC wind tunnel](https://m-selig.ae.illinois.edu/props/volume-1/propDB-volume-1.html) measured by how much for an APC Slow Flyer 11x4.7, a propeller of this size:

<!-- benchmark:climb -->
<!-- /benchmark:climb -->

@@CLIMB@@

## A survey with each simulator's own autopilot

Four lanes of 120 m, 30 m apart, at 20 m height and 5 m/s, in a steady 3 m/s wind from the west. Each simulator flies it as it comes, with the cruise speed set. Scoring runs from the first corner to the last, on the true position. A corner counts as reached within 4 m, which is Kestrel's own setting; PX4 is told the same.

<!-- benchmark:survey -->
<!-- /benchmark:survey -->

@@SURVEY@@

## Losing GPS part way

The same survey, ten flights each. At the end of the first lane the GPS receiver loses its fix for good, with 450 m to go. Only two of the four can do this: RotorPy and Project AirSim's own controller fly on the true state and have no GPS to lose.

Both drones carry a camera that measures velocity over the ground 20 times a second, 80 ms late, with 0.1 m/s of noise, a slowly wandering error of about 0.15 m/s and a 2 % scale error. Kestrel simulates one. PX4 gets the same through its external vision interface, made from Gazebo's true velocity with the same errors. Kestrel is given the noise of PX4's simulated IMU, barometer and GPS.

<!-- benchmark:gps_loss -->
<!-- /benchmark:gps_loss -->

@@GPS@@

## Speed

One drone on one machine, one simulator at a time, each in 4 ms steps. "Physics alone" is the simulator stepping itself near a hover. The second column is the survey from take-off, flat out.

<!-- benchmark:speed -->
<!-- /benchmark:speed -->

@@SPEED@@

## Installing

The shortest way found on Ubuntu 24.04 with no screen, graphics card or account, as [`benchmarks/install.sh`](../benchmarks/install.sh) does it.

<!-- benchmark:install -->
<!-- /benchmark:install -->

@@INSTALL@@

## Run it yourself

On GitHub, start **Simulator benchmarks** from the Actions tab. It takes about @@MINUTES@@ minutes, prints these tables in its summary, and keeps every trajectory and PX4 log as artifacts. To publish a run:

```sh
gh run download RUN -n simulator-results -D docs/results
python benchmarks/score.py
```

The second command scores the trajectories in [`simulators.json`](results/simulators.json) again and rewrites the tables here and in the README. A [test](../tools/tests/test_simulator_benchmarks.py) fails if the file, the scorer and the pages disagree.

To add a simulator, write a class with `step(speeds)` that returns its state, as [`rotorpy_plant.py`](../benchmarks/rotorpy_plant.py) does in 70 lines.
