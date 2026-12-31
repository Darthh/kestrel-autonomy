# Navigation scoreboard

How well do other people's navigation programs find their way on Kestrel's flights without GPS? Each gets the same raw samples of the same flights, through the [feed](REFERENCE.md#your-own-navigation-program) that is open to any program, and one scorer measures them all.

A [workflow](../.github/workflows/estimators.yml) runs them on GitHub on demand. The tables are from [run 52893547216](https://github.com/Darthh/kestrel-autonomy/actions/runs/52893547216) of 2026-12-30, and the paths behind them are in [estimators.json](results/estimators.json).

## Lidar, in an unlit hall

[`lidar_hall`](../scenarios/lidar_hall.cfg): three aisles between eight machines, 80 by 40 m under a 10 m roof, at 4 m/s. The lidar has 32 beams 1.9° apart and 512 columns, 5 turns a second, 0.1 m of range noise, and the drone moves while it turns.

<!-- scoreboard:lidar_hall -->
| Program | Finds its way by | Off the true path, median of flights (m) | Worst flight (m) | At the end, median (m) | Had a position |
| --- | --- | ---: | ---: | ---: | ---: |
| Kestrel | lidar, IMU, barometer, compass | 0.24 | 0.34 | 0.25 | 100 % |
| [GenZ-ICP](https://github.com/cocel-postech/genz-icp) 0.3.2 | lidar | 0.78 | 3.18 | 1.18 | 100 % |
| [RKO-LIO](https://github.com/PRBonn/rko_lio) 0.4.3 | lidar, IMU | 1.90 | 2.51 | 0.60 | 99 % |
| [KISS-ICP](https://github.com/PRBonn/kiss-icp) 1.3.0 | lidar | 4.84 | 6.54 | 1.42 | 100 % |

5 flights of 289 m.
<!-- /scoreboard:lidar_hall -->

GenZ-ICP does not give the same answer twice: in four runs on the same recordings its worst flight was 3 to 12 m off. The first three were scored 0.1 s late, which cost it about 0.3 m in the median: it gives its place for the middle of a turn, and was taken to give it for the end.

## Camera, over hills

[`camera_flight`](../scenarios/camera_flight.cfg) over the bluffs and canyons of Torrey Pines: one camera looking down, 320 × 240 pixels, 10 pictures a second [made from a real aerial photo](SLAM.md#flying-on-camera-frames), 120 m up. Kestrel's map matching is off, so nobody has a photo to compare with.

<!-- scoreboard:camera_hills -->
| Program | Finds its way by | Off the true path, median of flights (m) | Worst flight (m) | At the end, median (m) | Had a position |
| --- | --- | ---: | ---: | ---: | ---: |
| Kestrel | camera, IMU, barometer, compass | 4.28 | 5.89 | 6.19 | 100 % |
| [OpenVINS](https://github.com/rpng/open_vins) 2.7, told its speed at the start | camera, IMU | 25.03 | 37.23 | 37.09 | 100 % |
| OpenVINS 2.7, starting by itself | camera, IMU | 332.72 | 200212.15 | 349.39 | 100 % |

5 flights of 3898 m.
<!-- /scoreboard:camera_hills -->

One camera and an IMU cannot measure how far away the ground is, only guess it from how the drone speeds up. Kestrel looks that up: it has a barometer and an elevation map, and OpenVINS has neither. How much of its lead comes from that has not been measured.

Left to find its speed by itself, OpenVINS came through one flight as well as when it was told (17 m off), and through two worse (77 and 333 m). In the other two it began in the slow climb after take-off, got its speed wrong and never recovered.

## The rules

- **What a program gets:** the folder `sensors/`, with the calibration that the drone has been told. The true path is not in it.
- **Settings:** each program runs with its own defaults, as it comes. Nobody tuned them for these flights, and somebody who knows a program may well do better. OpenVINS needed three changes to work here at all: by default it ignores everything further away than 60 m, waits for a drone that stands still, and takes the size of the EuRoC camera's picture for granted.
- **The start:** each path is laid on the true one at the start of the scoring, in place and heading. A program without an IMU is also told which way is down. Kestrel is given its place only, because it has its north from a compass. In one of its two rows OpenVINS is also told its speed, as a drone that takes off with it running would know it.
- **The score:** the distance from the true position, up and down included, once a second. The table shows its root mean square over a flight, the median of the flights and the worst of them. "Had a position" is the share of those seconds in which a program knew where it was at all, and "at the end" is the last of them. A flight in which it had none for more than half of the time, or gave no path at all, counts as lost: worse than any number, and shown as –.
- **Nobody steers but Kestrel.** The others watch a flight that Kestrel flies by its own estimate.

## What it does not show

- **Kestrel does not know its start this well in flight.** Its own idea of where it takes off is off by about a metre, as with a GPS fix, and nothing in an unlit hall ever corrects that. The table leaves it out, as it does for everyone. Counted in, Kestrel's row for the hall would say 0.94 m instead of 0.24 m. The first runs of this board did count it, for Kestrel alone.
- **Kestrel plays at home.** Its filter knows the noise of the simulator's sensors, it also has a barometer and a compass, and over the hills an elevation map. The rows of the others say what they use. A program that does worse here is not a worse program.
- **It is a simulation.** Walls are flat, nothing moves but the drone, and the lidar has no intensity. Over the hills houses and trees are flat, and the camera's shutter rolls, which OpenVINS does not model.
- **The place matters more than the program.** In a [bare garage](../scenarios/dark_garage.cfg), four pillars between a flat floor and a flat roof, KISS-ICP lost its way at once: the rings that a lidar draws on a floor travel with the drone, and look as if it stood still. That garage says nothing about how it does elsewhere, so it is not on the board.

## Add yours

1. Fly and record: `python benchmarks/estimators.py fly runs`.
2. Have your program read `runs/<flight>/<seed>/sensors` and write `runs/<flight>/<seed>/<name>.tum`, one line `t x y z qx qy qz qw` for each pose: the airframe (forward, right, down) in any frame of its own whose z points down.
3. Name it in `PROGRAMS` in [`estimators.py`](../benchmarks/estimators.py), and `python benchmarks/estimators.py score runs` puts it in the table.

To have it on this page, add how to install it to [`estimators.sh`](../benchmarks/estimators.sh) and how to run it to `estimators.py`, and open a pull request.
