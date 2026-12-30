# Kestrel design notes

This page has the math and the decisions behind it. The [README](../README.md) covers what the project does and how to run it.

## Frames and conventions

- World frame: NED (north, east, down), origin at the home pad. Gravity is $g = [0, 0, 9.80665]^\top$.
- Body frame: FRD (forward, right, down). The unit quaternion $q$ (rotation matrix $R$) rotates body vectors into the world.
- Attitude error is **local**: $R_\text{true} = R\,\mathrm{Exp}(\delta\theta)$, where $\mathrm{Exp}$ maps a rotation vector to a rotation.
- Yaw is the ZYX yaw of $R$: $\psi = \operatorname{atan2}(R_{10}, R_{00})$.

## Filter state

Nominal state, propagated nonlinearly:

$$x = (p,\; v,\; q,\; b_a,\; b_g,\; b_{vo},\; s,\; w)$$

Error state, 21-dimensional, which carries the covariance $P$:

$$\delta x = (\delta p,\; \delta v,\; \delta\theta,\; \delta b_a,\; \delta b_g,\; \delta b_{vo},\; \delta s,\; \delta w_{N},\; \delta w_{E})$$

$s$ is the visual-odometry scale factor and $w$ the horizontal wind. Both are random walks; the wind's rate, $\sigma_{gust}\sqrt{2/\tau_{gust}}$, is matched to the simulator's gust model.

$b_{vo}$ is a body-frame bias on the visual-odometry velocity. It is modelled as first-order Gauss-Markov with steady-state standard deviation $\sigma_{vo}$ and correlation time $\tau$: $b_{k+1} = \phi\, b_k + w_k$, with $\phi = e^{-\Delta t/\tau}$ and $\operatorname{Var}(w_k) = \sigma_{vo}^2 (1 - \phi^2)$.

## Propagation

With accelerometer sample $a_m$, gyro sample $\omega_m$ and step $\Delta t$:

$$a = a_m - b_a, \qquad \omega = \omega_m - b_g, \qquad a_w = R\,a + g$$

$$p \leftarrow p + v\,\Delta t + \tfrac12 a_w \Delta t^2, \qquad v \leftarrow v + a_w \Delta t, \qquad q \leftarrow q \otimes \mathrm{Exp}(\omega\,\Delta t), \qquad b_{vo} \leftarrow \phi\, b_{vo}$$

Error-state transition (identity except for the blocks shown):

| Block | Value |
| --- | --- |
| $\partial\delta p / \partial\delta v$ | $I\,\Delta t$ |
| $\partial\delta v / \partial\delta\theta$ | $-R\,[a]_\times \Delta t$ |
| $\partial\delta v / \partial\delta b_a$ | $-R\,\Delta t$ |
| $\partial\delta\theta / \partial\delta\theta$ | $\mathrm{Exp}(\omega\,\Delta t)^\top$ |
| $\partial\delta\theta / \partial\delta b_g$ | $-I\,\Delta t$ |
| $\partial\delta b_{vo} / \partial\delta b_{vo}$ | $\phi\, I$ |

Process noise is added on the diagonal: $(\sigma_a \Delta t)^2$ on $\delta v$, $(\sigma_g \Delta t)^2$ on $\delta\theta$, $\sigma_{ba}^2 \Delta t$ and $\sigma_{bg}^2 \Delta t$ on the IMU biases, and $\sigma_{vo}^2 (1-\phi^2)$ on $\delta b_{vo}$. Accelerometer noise is isotropic, so rotating it into the world frame leaves it diagonal.

$$P \leftarrow F P F^\top + Q$$

## Measurements

| Sensor | $h(x)$ | Nonzero Jacobian blocks |
| --- | --- | --- |
| GPS | $p$ | $H_p = I$ |
| Barometer | $-p_z$ | $H_{p_z} = -1$ |
| Magnetometer | $\psi(R)$ | $H_{\delta\theta}$ by central differences on $R\,\mathrm{Exp}(\pm\epsilon e_i)$; residual wrapped to $[-\pi, \pi]$ |
| Visual odometry | $s\,R^\top v + b_{vo}$ | $H_v = s R^\top$, $H_{\delta\theta} = s[R^\top v]_\times$, $H_{b_{vo}} = I$, $H_s = R^\top v$ |
| Rotor drag | $b_{a,xy} - k\,(R^\top(v - w))_{xy}$ | $H_v = -k R^\top_{xy}$, $H_{\delta\theta} = -k[R^\top(v-w)]_{\times,xy}$, $H_{b_a} = [I_2\;0]$, $H_w = k R^\top_{xy,NE}$ |
| Terrain fix | $p_{xy}$ | $H_{p_{xy}} = I_2$ |
| Terrain height | $-p_z - (c + g_n p_n + g_e p_e)$ | $H_p = [-g_n,\ -g_e,\ -1]$ |
| Airspeed (pitot) | $(R^\top(v - w))_x$ | $H_v = R^\top_{x}$, $H_{\delta\theta} = [R^\top(v-w)]_{\times,x}$, $H_w = -R^\top_{x,NE}$ |
| Optical flow | $(R^\top v)_{xy} - d\,(b_{g,y},\, -b_{g,x})$ | $H_v = R^\top_{xy}$, $H_{\delta\theta} = [R^\top v]_{\times,xy}$, $H_{b_g} = d \begin{bmatrix} 0 & -1 & 0 \\ 1 & 0 & 0 \end{bmatrix}$ |
| Lidar beam | $s = -(p_z + c + g_n p_n + g_e p_e) / (\gamma^\top R a)$, $\gamma = (g_n, g_e, 1)$ | $H_p = -\gamma^\top / (\gamma^\top R a)$, $H_{\delta\theta} = s\,\gamma^\top R [a]_\times / (\gamma^\top R a)$ |

The VO attitude block follows from $R_\text{true}^\top v = (I - [\delta\theta]_\times) R^\top v = R^\top v + [R^\top v]_\times \delta\theta$. A unit test checks every column of $H$ against finite differences of $h(x \boxplus \delta x)$.

Optical flow is the line-of-sight rate of the ground point on the camera axis (body $z$) at range $d$: $-v_{xy}/d - (\omega_y, -\omega_x)$. The simulator de-rotates it with the raw gyro sample and multiplies by the measured range, $z = -d\,(f + (\omega_{m,y}, -\omega_{m,x}))$, which leaves the body velocity less $d$ times the gyro bias; the range rides along with the measurement. The lidar beam $a$ (body frame) is modelled as the distance to the terrain plane fitted where it hit, so an attitude error that tips every beam is one state error, not independent noise on each. Fusing $d_z$, the drop to the hit point, with the tilt error added to its noise instead was 1.5× overconfident in position (ensemble NEES 8.2 against 3).

The yaw Jacobian is numerical on purpose. The analytic ZYX form is easy to get wrong by a sign, it only runs at 10 Hz, and differencing costs six `atan2` calls.

## Rotor drag and wind

A multirotor's rotors produce a drag force roughly proportional to the air-relative velocity in the rotor plane, $D = -k\,R\,E\,R^\top (v - w)$ with $E = \mathrm{diag}(1, 1, 0)$. Thrust acts along body $-z$, so the accelerometer's horizontal components measure exactly that drag: $f_{xy} = -k\,(R^\top(v - w))_{xy} + b_{a,xy}$. Averaged over 50 ms, this makes air-relative velocity, and with any velocity source the wind, observable. The rotor model adds two refinements the filter shares: $k$ scales with rotor speed over its hover value (known from the commands), and the airframe adds $k_2\,\|v - w\|$ to it. With GPS and VO both gone it slows drift, and it is what turned the v1 inertial-only overconfidence into a consistent filter.

## Delayed measurements

`NavFilter` keeps a ring of the last 64 IMU steps: state, covariance, IMU sample and the undelayed measurements applied after each step. A measurement taken $d$ steps ago restores step $k-d$, is applied there, and the filter re-propagates the stored IMU samples, re-applying the stored measurements. The ring is allocated once; `predict()` and `update()` never allocate. A test checks that a 10-step-late update equals an on-time one to 1e-9.

## Update, gating, injection

For residual $r$, Jacobian $H$ and measurement noise $R_m$:

$$S = H P H^\top + R_m, \qquad \text{NIS} = r^\top S^{-1} r$$

If NIS exceeds the 99.9 % chi-square quantile for the measurement dimension (10.83 for 1-D, 16.27 for 3-D), the update is rejected and nothing changes. Otherwise:

$$K = P H^\top S^{-1}, \qquad \delta x = K r, \qquad P \leftarrow (I - KH) P (I - KH)^\top + K R_m K^\top$$

The Joseph form is evaluated expanded, $P - K(PH^\top)^\top - (PH^\top)K^\top + KSK^\top$. With $A = PH^\top - \tfrac12 KS$ that is $P - (KA^\top + AK^\top)$: one product of $21 \times m$ by $m \times 21$, whose result is exactly symmetric. The iterated variant re-linearises $h$ at each new estimate (Gauss-Newton): $\delta x_{i+1} = K_i\,[\,r(z, h(x_i)) + H_i (x_i \boxminus \hat x)\,]$.

The UKF draws $2n$ sigma points $\hat x \boxplus \pm\sqrt{n}\,L_i$ (with $\lambda = 0$ every weight is $1/2n$), propagates them through the same strapdown model, and recovers the mean and covariance in the error space relative to the propagated centre point.

The invariant EKF (right-invariant, Barrau and Bonnabel 2017) defines the attitude, velocity and position error in the world frame on $SE_2(3)$: $R = \mathrm{Exp}(\xi_\theta)\hat R$, $v = \mathrm{Exp}(\xi_\theta)\hat v + J_l(\xi_\theta)\,\xi_v$, and likewise $p$. To first order $\xi_\theta = \hat R\,\delta\theta$, $\xi_v = \delta v + [\hat v]_\times \xi_\theta$, $\xi_p = \delta p + [\hat p]_\times \xi_\theta$. In these coordinates the transition of the navigation block is $\begin{bmatrix} I & 0 & 0 \\ [g]_\times dt & I & 0 \\ \tfrac12 [g]_\times dt^2 & I\,dt & I \end{bmatrix}$ (rows $\theta, v, p$), independent of the estimate and the IMU sample; only the bias columns ($-\hat R\,dt$ and its $[\hat v]_\times$, $[\hat p]_\times$ images) depend on the estimate, which makes it the "imperfect" IEKF. The covariance is stored in the ESKF layout and mapped with $T(\hat x)$ around each step, $P \leftarrow T(\hat x^+)\,\Phi\,T(\hat x)^{-1} P (\cdot)^\top + Q$, which is lossless because both maps are evaluated where the estimate is. Gain and gating are coordinate-free, so the update matches the ESKF's until the correction, which is applied with the $SE_2(3)$ exponential and followed by re-expressing $P$ at the corrected estimate.

The Joseph form keeps $P$ symmetric and positive definite under rounding; a unit test checks both after 4,000 mixed steps. The correction is injected ($p \mathrel{+}= \delta p$, $q \leftarrow q \otimes \mathrm{Exp}(\delta\theta)$, and so on). The reset Jacobian $G = I - [\tfrac12 \delta\theta]_\times$ is approximated by $I$; the difference is second order in the small corrections this filter makes.

## Integrity monitoring

- **Sensor health.** Every GPS, barometer and magnetometer update records whether it passed its gate. 12 failures in the last 20 isolate the sensor; while isolated its innovations are still tested (without being applied), and 20 clean tests in a row re-admit it.
- **Stuck IMU.** A real MEMS axis always shows noise. An axis that repeats a bit-identical reading 100 times (0.5 s) is declared stuck: its rate is treated as unknown (0 with $\sigma$ = 0.3 rad/s of process noise), attitude uncertainty is widened, the aiding sensors are given a fresh hearing, and the mission lands in place.
- **Spoofing.** A second ESKF that never sees GPS runs alongside. For each GPS fix that passes the main gate, $q = d^\top (2P_{ref} + R_{gps})^{-1} d$ with $d$ the horizontal difference. A one-sided CUSUM $S \leftarrow \max(0, S + q - 10)$ alarms at $S > 40$. The allowance (about the 99th percentile of $\chi^2_2$) and the 2× margin on $P_{ref}$ are there because the reference error drifts slowly, so successive $q$ are correlated. On alarm, GPS is distrusted for the rest of the flight and the main filter is replaced by the reference solution.

## Terrain-aided navigation

The map is a sum of eight plane waves (90–420 m wavelengths), 0 at home. 400 particles over horizontal position move with the filter's velocity, with spread proportional to distance flown, and are weighted by $\exp(-\tfrac12 (h(p_i) - (\hat a - r))^2/\sigma^2)$, where $\hat a$ is estimated altitude and $r$ the laser range. Systematic resampling runs when the effective sample size drops below half. Updates only happen above 10 m and faster than 3 m/s: a single height fits a whole contour line, so a hovering vehicle learns nothing. Once the cloud is tighter than 12 m, its mean is fused once with covariance $3\Sigma + 4\,I$ (inflated because the particles moved with the filter's velocity) and the particle filter stops.

From then on the filter tracks the terrain itself (tightly coupled, SITAN-style). At 5 Hz, while moving, it fits a plane $c + g_n n + g_e e$ to the map by central differences over $\pm\max(2, \sigma_h)$ around the estimate, where $\sigma_h$ is the horizontal 1σ. The laser height is then an ordinary scalar update with noise $\sigma_r^2 + m^2$, where $m$ is the RMS curvature of the terrain over that half-width. Each reading enters once, so unlike the particle filter's fixes nothing is counted twice. If $\sigma_h$ exceeds 20 m, or five heights in a row fail the gate, the plane may be on the wrong hill: the particle filter restarts around the estimate (`terrain_track_lost`).

On a map with an error (`terrain_map_error`) one more state $e$ stands beside the 21, with its variance and its cross-covariance to all of them, for every filter variant: how much too high the map is under the vehicle. Along a way of $\Delta s$ it goes on as $e \leftarrow \phi e$, $\phi = e^{-\Delta s / L}$, with process noise $(1 - \phi^2)\,2\sigma^2$; the 2 is there because the map is set right at home, where it has an error of its own. The laser height then measures $-p_z - h_{map}(p) + e$, fused linearly in the base class as tightly coupled GNSS is. In acquisition every particle runs the same scalar filter for its own $e$, with one gain for all. The leftovers repeat along the way too: the shift times the slope, 0.3 of the map's bend over half a cell, and $\sqrt 2 \sigma \sqrt{1 - e^{-2 d^2 / L^2}}$ for a point $d$ from where $e$ applies, the vehicle's own horizontal uncertainty counted in. Each is stated times $\sqrt{(1 + \phi) / (1 - \phi)}$ for the step between two readings, so that $n$ readings of one mistake say as much as one.

## Path planning and runtime assurance

No-fly zones are circles that can appear at a set time. Each leg the mission flies is checked against the zones active now, with a margin of 10 m + 3σ of horizontal position uncertainty. A blocked leg is planned with A* on an 8-connected 10 m grid around the zones, and the grid path is shortened by line-of-sight shortcutting. The route is re-planned whenever the number of active zones changes; survey waypoints inside a zone are skipped.

The safety monitor is deliberately ignorant of the mission. Each control step it simulates following the command for 0.5 s and then braking at 4 m/s² to a stop. If any point of that path comes within 3σ + 2 m of the fence, 3σ + 5 m of a zone (counting zones that will be active by then), or below 8 m above the ground outside of take-off and landing, it substitutes the braking command. Its margins are tighter than the mission's (fence buffer 15 m, zone margin 10 m), so the tree acts first and the monitor only catches what the tree missed. If it has held the vehicle for 15 s, the tree returns home with reason `safety_blocked`.

## VTOL

The quad-plane hovers like the multirotor and flies legs longer than 150 m as a wing. It transitions by accelerating to 85 % of wing speed. In wing flight the truth model points the nose along the velocity, keeps the specific force in the body x-z plane (a coordinated turn) and limits lateral acceleration to 35° of bank and speed to above stall. Guidance is L1-style: $a_{lat} = 2V^2\sin\eta / L_1$, with the hardest turn when the target is behind. It back-transitions 160 m from the landing point. Wing flight draws about a third of hover power. Rotor-drag aiding is switched off in wing flight because the drag model does not apply.

## Multi-drone search (CBBA)

Lanes are survey rows. An agent's score for a path is $\sum_k R\,\lambda^{t_k}$, with $t_k$ the absolute time lane $k$ would be finished ($R = 1000$, $\lambda = 0.995$/s). It repeatedly adds the lane and insertion point with the largest marginal score, provided that score beats the current holder's bid by 5 %. Each round it first re-scores the lanes it already holds from its current path, so a claim always says when the lane will really be done. Messages carry each agent's own claims only. On receipt, a higher bid wins, and a claim the sender no longer makes is cleared. If an agent loses a lane in its bundle, it releases that lane and everything after it. An agent silent for 10 s has its unfinished lanes cleared.

## Search-and-rescue perception

Detections come from the true geometry (cone check, detection probability, bearing noise, false alarms) and are geolocated by intersecting the ray $R_{est}\,b$ from the estimated position with flat ground. Covariance: $P_{xy} + s s^\top P_{zz} + r^2(\bar\sigma^2_\theta + \sigma^2_b)\,I$, with $s$ the ray slope and $r$ the range. The tracker gates at $\chi^2_2$ 99 % and assigns greedily by Mahalanobis distance. Tracks drift at 0.05 m²/s since the previous frame, and a track's covariance never falls below the navigation part of the latest detection's covariance, which all nearby detections share. Tracks closer than the gate merge, unless they were ever updated in the same frame.

## Consistency

For a consistent filter, the position NEES $e^\top P_{pp}^{-1} e$ is chi-square with 3 degrees of freedom. One run's NEES samples are strongly correlated in time, so checking the fraction of a single run inside a bound is a weak test, and it fails for good filters. Kestrel uses the ensemble form: average NEES over $N$ seeds at each timestep. Then $N \cdot \overline{\text{NEES}}$ is chi-square with $3N$ degrees of freedom, and the two-sided 95 % bounds come from the Wilson-Hilferty approximation. A scenario passes when the average stays inside those bounds for at least 85 % of the run.

## Real IMU data

`kestrel_replay` maps EuRoC's z-up world frame to Kestrel's gravity-along-$+z$ frame with a 180° turn about $x$, $C = \mathrm{diag}(1, -1, -1)$: positions and velocities become $C p$, and attitudes $C R_{wb}$ (the body frame is the IMU frame in EuRoC, so the IMU samples are used unchanged). Ground truth is interpolated linearly in position and velocity and by slerp in attitude.

The ADIS16448 datasheet densities (gyro $1.70 \times 10^{-4}\ \mathrm{rad/s/\sqrt{Hz}}$, accelerometer $2.0 \times 10^{-3}\ \mathrm{m/s^2/\sqrt{Hz}}$) become per-sample sigmas through $\sigma_d = \sigma_c \sqrt{f}$ at $f$ = 200 Hz. With those values, the ensemble NEES over 10 seeds averages 4.9 when fully aided and 58 in free-inertial flight: the filter is overconfident. Real MEMS errors (scale factor, axis misalignment, g-sensitivity, vibration) are not white noise plus a bias random walk. A single factor $k$ on all four IMU terms is the simplest model of that, and the NEES falls with it:

| $k$ | Aided | Fixes stop at 15 s | Free-inertial |
| --- | --- | --- | --- |
| 1 | 4.93 | 7.45 | 57.8 |
| 2 | 3.91 | 5.70 | 20.7 |
| 3 | 3.61 | 4.80 | 10.4 |
| 5 | 3.35 | 3.97 | 4.56 |
| 8 | 3.20 | 3.47 | 2.67 |

$k = 8$ puts both aided modes inside the band most of the time, and brings free-inertial flight near 3; there the ten seeds share one IMU log and drift the same way, which cannot test the band. It lowers the error too (free-inertial RMSE 41 m → 28 m). The extra process noise lets the aiding correct attitude and bias errors that a too-confident prediction would wave away.

## ROS 2 timing

The ROS 2 navigation node never assumes messages arrive in order. Each measurement carries its capture time in its header stamp; the node converts the gap to the latest IMU sample into a whole number of IMU steps and passes it as the measurement's delay. The filter's replay buffer then applies it at the right point in its history, exactly as for the simulator's late VO. A measurement older than the buffer (64 IMU steps, 0.32 s, by default) is refused rather than fused at the wrong time.

## Cooperative localization

A drone without GPS fuses ranges to neighbours that have it. The measurement model is

$$h(x) = \lVert p - a \rVert, \qquad H = \left[\, u^\top \;\; 0 \cdots 0 \,\right], \quad u = \frac{p - a}{\lVert p - a \rVert},$$

with the anchor $a$ the neighbour's *estimated* position. Its uncertainty along the line of sight joins the ranging noise: $R = \sigma_r^2 + u^\top P_a u$. Only GPS-aided neighbours act as anchors, and only when their position covariance is less than half the receiver's (trace). A neighbour that had itself been helped by the receiver would hand the receiver's own information back as if it were new: the classic double-counting that makes naive cooperative filters overconfident. A first version without the GPS condition diverged by over a kilometre. Repeated ranges to the same anchor are still treated as independent; covariance intersection would remove that last approximation.

## 3-axis magnetometer

Nose-up, $\psi = \operatorname{atan2}(R_{21}, R_{11})$ is undefined, so the tail-sitter fuses the unit field vector in the body frame, $h(x) = R^\top m$ with $m$ the local field in NED (60° inclination). With the error defined by $R_\text{true} = R\,\operatorname{Exp}(\delta\theta)$, $\partial (R^\top m) / \partial \delta\theta = [R^\top m]_\times$, the same form as the visual-odometry Jacobian, and checked against finite differences.

## Jammers in the planner

Known GPS jammers are a cost layer for A*: a grid step whose midpoint lies inside one costs $(1 + w)$ times its length ($w$ = `jam_cost`, 3 by default). Line-of-sight shortcutting may replace a stretch of the grid path only if the shortcut spends no more metres inside jammers than the stretch did, within half a cell, so shortcutting cannot cut back through a jammer the search went around. Only transit legs (to the survey, between rows, home) are weighed; survey rows are flown as planned.

## Reciprocal velocity obstacles

For a candidate velocity $u$, the relative velocity to neighbour $j$ is taken as $w = 2u - v - v_j$, the reciprocal form (each vehicle takes half of the avoidance). The time to conflict solves $\lVert d + w t \rVert = r$ for the smallest $t \in [0, T]$, with $d$ the relative position, $T$ = 6 s, and $r = 12\,\text{m} + 3(\sigma_i + \sigma_j)$, so navigation uncertainty widens the separation. Candidates are sampled (9 speeds × 32 headings) and scored by distance from the preferred velocity, plus a large penalty if they conflict that grows as the conflict nears. Ties go to the right of the preferred direction. Already inside $r$, a velocity counts as safe only if it opens the gap at 1 m/s or more.

## Tracking moving vehicles

Each vehicle has a 4-state Kalman filter (north, east, and their rates) with white-noise acceleration $q$ and a velocity that decays over $\tau$ = 30 s:

$$F(\Delta t) = \begin{bmatrix} I & \tau(1 - e^{-\Delta t/\tau}) I \\ 0 & e^{-\Delta t/\tau} I \end{bmatrix}.$$

The expected information of a look at a track whose position covariance (grown over the flight time $t_f$) is $P$ is $\tfrac{1}{2} \ln (\det P / \det P^+)$ with $P^+ = (P^{-1} + R^{-1})^{-1}$. A drone is scored for each vehicle by

$$\frac{p_\text{find}(P)\; \tfrac12 \ln(\det P / \det P^+)}{t_f + t_\text{look}}, \qquad p_\text{find} = \min\!\left(1, \frac{\pi r_c^2 + 2 r_c v t_\text{look}}{4\pi \cdot \tfrac12 \operatorname{tr} P}\right),$$

the camera's swept area ($r_c$ the footprint radius) against the track's 2-sigma area. Pairs are assigned greedily, each vehicle once before any gets a second drone, with a 30 % bonus for keeping a current task.

## Learned contingency

The policy sees six features, refreshed once a second: a bias; the battery margin over the cost of getting home, per 20 %; $\sigma_h$ over its limit; the growth of $\sigma_h$ over 10 s, per 5 m; the share of survey left; and the battery margin to finish the survey and then get home, per 20 %. It turns home when $w^\top f > 0$. The weights are fitted by the cross-entropy method: 24 candidates a round, each flown on the same 16 random flights, the best quarter refitted as a Gaussian, for 15 rounds. In `shielded` mode the hand-written battery rule is evaluated first, as a hard floor.

## Live sessions

A command takes effect from time $t_c = (k + \tfrac12)\Delta t$, where step $k$ is the next to run. Step $k-1$ takes its measurements at $k\Delta t$, the end of its interval, so a command stamped at exactly $k\Delta t$ would fall inside a window the previous step had already used. A replay that knows the command from the start would then treat that one measurement differently. Half a step later, every check (measurement times $(k+1)\Delta t$, step times $k\Delta t$) sees the command identically in the live run and the replay. The exported file then reproduces the session bit for bit.

## Mission decisions

| Check | Condition |
| --- | --- |
| Geofence | $\lVert \hat p_{h} \rVert + 3\sigma_h + \frac{\lVert \hat v_h \rVert^2}{2 a_\text{max}} + 15\,\text{m} \ge r_\text{fence}$, with $\sigma_h = \sqrt{P_{xx} + P_{yy}}$ |
| Navigation degraded | $\sigma_h > $ `nav_sigma_max` |
| Lost link | time since last heartbeat $>$ `link_timeout` |
| Low battery | battery $<$ reserve $+$ (distance home / cruise speed $+$ altitude / 1 m/s $+$ 15 s) $\times$ cruise drain rate |
| Critical battery | battery $<$ `battery_critical`: land in place |

All of these use the estimate, never the truth, because a real vehicle only has the estimate. The geofence check uses 3-sigma and braking distance so that the true position, not just the estimate, stays inside the fence.

## Truth model

- Acceleration follows the controller's command through a first-order lag ($\tau$ = 0.25 s).
- The body tilts so that thrust (along $-z_b$) produces that acceleration: $z_b = -(a - g)/\lVert a - g \rVert$. Yaw turns toward the direction of travel at up to 45°/s.
- The gyro reads $\mathrm{Log}(R_k^\top R_{k+1})/\Delta t$ and the accelerometer reads the specific force $R_k^\top (a - g)$, so a noise-free filter reproduces the truth exactly. Noise and biases are then added.
- At ground contact, position and velocity are clamped, and the IMU sees the resulting shock.

## Determinism

`std::normal_distribution` is implementation-defined, so MSVC and libstdc++ would draw different numbers from the same seed. Kestrel uses Box-Muller on top of `std::mt19937_64`, whose output the standard fixes. The same scenario, seed and build replay bit for bit, and a unit test compares two runs' telemetry byte by byte. Across compilers, `libm` rounding can still make long runs diverge in the last digits.
