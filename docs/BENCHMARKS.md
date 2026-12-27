# Kestrel against other simulators

The same drone, the same flights and the same scorer in four open source simulators: Kestrel, [PX4](https://github.com/PX4/PX4-Autopilot) with [Gazebo](https://gazebosim.org), [RotorPy](https://github.com/spencerfolk/rotorpy) and [Project AirSim](https://github.com/iamaisim/ProjectAirSim). A [workflow](../.github/workflows/benchmarks.yml) flies them on one GitHub runner every week and on demand. Every number below comes from one of its runs:

<!-- benchmark:machine -->
<!-- /benchmark:machine -->

WHERE_KESTREL_LOSES

## The drone and the flights

[`benchmarks/mission.json`](../benchmarks/mission.json) defines both, and every adapter reads it. The drone is PX4's own x500, so the simulator it comes from flies it unchanged.

AIRFRAME_TABLE

## Flight physics

Here no simulator's autopilot is flying. Hover, climb and descent get fixed motor commands. In the other flights one small [controller](../benchmarks/flights.py), the same code everywhere, reads the true state 250 times a second and sets the four motor speeds. The reference is the textbook: a rigid body, thrust with the square of rotor speed, a first-order motor and drag in proportion to rotor speed and airspeed, integrated finely by [`Textbook`](../benchmarks/flights.py).

<!-- benchmark:physics -->
<!-- /benchmark:physics -->

PHYSICS_NOTES

<!-- benchmark:climb -->
<!-- /benchmark:climb -->

CLIMB_NOTES

## A survey with each simulator's own autopilot

SURVEY_INTRO

<!-- benchmark:survey -->
<!-- /benchmark:survey -->

SURVEY_NOTES

## Losing GPS part way

GPS_INTRO

<!-- benchmark:gps_loss -->
<!-- /benchmark:gps_loss -->

GPS_NOTES

## Speed

<!-- benchmark:speed -->
<!-- /benchmark:speed -->

SPEED_NOTES

## Installing

<!-- benchmark:install -->
<!-- /benchmark:install -->

INSTALL_NOTES

## Run it yourself

RUN_NOTES
