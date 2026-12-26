# Paired flight experiments

Use an installed wheel or follow the [source build](FLIGHT_LAB.md). Run each benchmark in a fresh directory. The [starter notebook](../examples/flight_benchmark.ipynb) runs a small experiment without keeping its flight logs.

```sh
python -m kestrel_tools.flight_benchmark --seeds 20 --out runs/paired
python -m kestrel_tools.flight_benchmark --scenarios gps_denied_survey --seeds 5 --filters eskf ieskf iekf ukf --timing --out runs/clocks
```

The default set covers nominal flight, GPS loss, simultaneous GPS and VO loss, and a team search. Each case flies the same seeds with the simple and rotor models. The timing sweep changes one setting at a time. It multiplies the number of flights by five.

Read `report.json` alongside the raw logs. It includes the checkout when available, executable and configuration hashes, profile, overrides, seed list, and changes against the first case of each scenario. A mission can pass by executing its expected fallback far from home. Check the outcome and landing error together. Non-landings are listed separately and excluded from landing percentiles. Wilson intervals cover individual pass rates before the ensemble check. Treat p95 and p99 cautiously on small samples.

Single and swarm results now carry `noise_model=2`. The same seed can give a different trajectory compared with older builds. Weather, navigation initialization and sensor families have separate streams. With identical fixed commands, suppressing GPS leaves gusts and IMU samples unchanged. A closed-loop controller can change its commands after a missed fix.

## Camera time

Native missions and `World(..., visual_odometry=True)` distinguish exposure, reported time and arrival. All added settings default to zero. See [fault support by mode](REFERENCE.md#faults-by-simulation-mode) for the scheduling rules.

| Setting | Meaning |
| --- | --- |
| `vo_delay` | Base latency, 0 to 0.3 s |
| `vo_clock_offset` | Signed timestamp offset, up to 0.3 s in either direction |
| `vo_clock_drift_ppm` | Clock rate error from -1000 to 1000 ppm |
| `vo_timestamp_jitter` | Uniform reported time error, half-width 0 to 0.3 s |
| `vo_delivery_jitter` | Uniform delivery error, half-width 0 to 0.3 s. Latency is clamped at zero |
| `vo_drop_probability` | Independent loss probability per frame from 0 to 1 |

The queue processes arrivals in delivery order. A timestamp before startup, in the future or outside the retained history produces `invalid_time`. With timing faults enabled, inspect `world.vo_frames` for up to 512 recent records per vehicle or the mission's `vo_delivered`, `vo_dropped` and `vo_invalid_time` events.

For synchronized recorded poses, `kestrel_tools.euroc.evaluate` includes continuous results per seed. `metrics.trajectory(run)` reports raw 3D position RMSE, absolute trajectory RMSE after rigid alignment without rescaling, and relative translation and rotation RMSE on 5, 10, 20 and 50 m segments. Inspect the segment counts. Replay with generated aiding measurements remains a synthetic sensor experiment.

## Python World and multiple policies

`world.step_array(actions, ticks=1, motors=False)` takes one row per quad with three velocity commands or four normalized thrusts in motor mode. Its 19 columns are estimated NED position (3), velocity (3), quaternion (w, x, y, z), gyro (3), accelerometer (3), battery percent, ground flag and saturation flag. `world.scan_array(index, directions)` takes N by 3 body-frame rays and returns range and object ID arrays. The existing dictionary and list calls remain available. Native work releases the GIL. Use separate worlds for concurrent calls.

Install the `multiagent` extra for PettingZoo.

```python
from kestrel_tools.parallel_env import parallel_env

env = parallel_env(task="hover", agents=2, separation_m=12, reserve_pct=15)
obs, info = env.reset(seed=2)
actions = {agent: env.action_space(agent).sample() for agent in env.agents}
obs, rewards, terminated, truncated, info = env.step(actions)
diagnostics = env.evaluation()
env.close()
```

Each policy receives its own observation and reward. Keep evaluator truth away from policies. Diagnostics include separation, energy and reserve margins and sampled time in violation. For hover and wind tasks every drone must hold station simultaneously for 50 consecutive control ticks.

## Fitting a motor

Record separate training and holdout CSVs for one motor and propeller. Use columns `t_s,command_rpm,rpm,thrust_n,torque_nm` with strictly increasing seconds and nonnegative speed and load magnitudes. Include rising and falling commands and steady hover points in both runs. Cover the full command range in training.

```sh
python -m kestrel_tools.profiles train.csv --motor --holdout independent.csv --output motor.cfg
./build/kestrel_sim scenarios/nominal.cfg --profile motor.cfg --seed 1 --out runs/motor --check
```

The fit estimates separate rise and fall constants, quadratic thrust and reaction torque, and a ceiling from the highest training command. Compare the independent RPM, thrust and torque errors before using the result. Different file hashes alone cannot establish that two flights are independent. Flight-log calibration also splits the recording before smoothing and fitting. Supply a separate recording to `fitlog.fit(path, holdout=...)` for independent scoring.

The CPU RPM model requires `rotor_model=1` on a multirotor. It replaces `motor_tau`, `thrust_to_weight` and `yaw_moment`. C++ `Rotorcraft::stepRpm` accepts shaft speed commands. Standard motor calls retain normalized thrust units. Optionally set a fixed `motor_voltage_v` and at least two measured voltage/RPM pairs in `motor_rpm_limits` in increasing voltage order. Interpolation stays within the measured range. The model does not infer voltage from battery charge. Profiles without RPM measurements keep their original response. Warp rejects RPM profiles.

## Fixed-wing checks

```python
from kestrel_tools import envelope

plane = envelope.trainer(profile="skywalker_x8")
state, controls = envelope.trim(plane, 18., 100.)
glide, power_off = envelope.glide_trim(plane, 18., 100.)
transfer = list(envelope.transition(profile="skywalker_x8"))
```

The optional clean X8 uses the published mass properties, aerodynamic fits and propulsion model. Tests compare the 18 m/s trim point with the reported pitch, propeller speed, thrust and power. [Løw-Hansen et al., Tables 1, 3, 4 and 11–14](https://doi.org/10.1017/aer.2026.10234)

The implementation bounds angle of attack to -8 through 12 degrees and sideslip to ±10 degrees for coefficient evaluation. Inspect `table_limited` in the loads. The power-off glide checks force and energy balance. The assisted transition is illustrative. Independent glide and transition measurements are still needed before applying this profile to mission VTOL flight.

## Autopilot recovery

The [Linux workflow](../.github/workflows/px4.yml) runs two surveys per pinned stack. Select `surveys_only` on manual dispatch to run just these checks. The local equivalent uses built SITL binaries and loopback connections.

```sh
python -m kestrel_tools.sitl --px4 /px4 --regression --output runs/px4
python -m kestrel_tools.sitl --ardupilot /ap/build/sitl/bin/arducopter --regression --output runs/ardu
```

Both flights must complete five waypoints and land within 3 m of home. The outage run requests GPS loss from 38 to 41 s and requires a measured gap of at least 2 s and recovery within 10 s. Inspect the traces and `comparison.csv`. PX4 receives HIL GPS and ideal velocity. ArduCopter receives JSON state and uses its internal simulated GPS. Compare nominal and outage runs within each stack.
