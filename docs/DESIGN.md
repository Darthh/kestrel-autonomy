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

The VO attitude block follows from $R_\text{true}^\top v = (I - [\delta\theta]_\times) R^\top v = R^\top v + [R^\top v]_\times \delta\theta$. A unit test checks every column of $H$ against finite differences of $h(x \boxplus \delta x)$.

The yaw Jacobian is numerical on purpose. The analytic ZYX form is easy to get wrong by a sign, it only runs at 10 Hz, and differencing costs six `atan2` calls.

## Rotor drag and wind

A multirotor's rotors produce a drag force roughly proportional to the air-relative velocity in the rotor plane, $D = -k\,R\,E\,R^\top (v - w)$ with $E = \mathrm{diag}(1, 1, 0)$. Thrust acts along body $-z$, so the accelerometer's horizontal components measure exactly that drag: $f_{xy} = -k\,(R^\top(v - w))_{xy} + b_{a,xy}$. Averaged over 50 ms, this makes air-relative velocity, and with any velocity source the wind, observable. With GPS and VO both gone it slows drift, and it is what turned the v1 inertial-only overconfidence into a consistent filter.

## Delayed measurements

`NavFilter` keeps a ring of the last 64 IMU steps: state, covariance, IMU sample and the undelayed measurements applied after each step. A measurement taken $d$ steps ago restores step $k-d$, is applied there, and the filter re-propagates the stored IMU samples, re-applying the stored measurements. The ring is allocated once; `predict()` and `update()` never allocate. A test checks that a 10-step-late update equals an on-time one to 1e-9.

## Update, gating, injection

For residual $r$, Jacobian $H$ and measurement noise $R_m$:

$$S = H P H^\top + R_m, \qquad \text{NIS} = r^\top S^{-1} r$$

If NIS exceeds the 99.9 % chi-square quantile for the measurement dimension (10.83 for 1-D, 16.27 for 3-D), the update is rejected and nothing changes. Otherwise:

$$K = P H^\top S^{-1}, \qquad \delta x = K r, \qquad P \leftarrow (I - KH) P (I - KH)^\top + K R_m K^\top$$

The Joseph form is evaluated expanded, $P - K(PH^\top)^\top - (PH^\top)K^\top + KSK^\top$, so every product is $21 \times m$ instead of $21 \times 21$. The iterated variant re-linearises $h$ at each new estimate (Gauss-Newton): $\delta x_{i+1} = K_i\,[\,r(z, h(x_i)) + H_i (x_i \boxminus \hat x)\,]$.

The UKF draws $2n$ sigma points $\hat x \boxplus \pm\sqrt{n}\,L_i$ (with $\lambda = 0$ every weight is $1/2n$), propagates them through the same strapdown model, and recovers the mean and covariance in the error space relative to the propagated centre point.

The Joseph form keeps $P$ symmetric and positive definite under rounding; a unit test checks both after 4,000 mixed steps. The correction is injected ($p \mathrel{+}= \delta p$, $q \leftarrow q \otimes \mathrm{Exp}(\delta\theta)$, and so on). The reset Jacobian $G = I - [\tfrac12 \delta\theta]_\times$ is approximated by $I$; the difference is second order in the small corrections this filter makes.

## Integrity monitoring

- **Sensor health.** Every GPS, barometer and magnetometer update records whether it passed its gate. 12 failures in the last 20 isolate the sensor; while isolated its innovations are still tested (without being applied), and 20 clean tests in a row re-admit it.
- **Stuck IMU.** A real MEMS axis always shows noise. An axis that repeats a bit-identical reading 100 times (0.5 s) is declared stuck: its rate is treated as unknown (0 with $\sigma$ = 0.3 rad/s of process noise), attitude uncertainty is widened, the aiding sensors are given a fresh hearing, and the mission lands in place.
- **Spoofing.** A second ESKF that never sees GPS runs alongside. For each GPS fix that passes the main gate, $q = d^\top (2P_{ref} + R_{gps})^{-1} d$ with $d$ the horizontal difference. A one-sided CUSUM $S \leftarrow \max(0, S + q - 10)$ alarms at $S > 40$. The allowance (about the 99th percentile of $\chi^2_2$) and the 2× margin on $P_{ref}$ are there because the reference error drifts slowly, so successive $q$ are correlated. On alarm, GPS is distrusted for the rest of the flight and the main filter is replaced by the reference solution.

## Terrain-aided navigation

The map is a sum of eight plane waves (90–420 m wavelengths), 0 at home. 400 particles over horizontal position move with the filter's velocity, with spread proportional to distance flown, and are weighted by $\exp(-\tfrac12 (h(p_i) - (\hat a - r))^2/\sigma^2)$, where $\hat a$ is estimated altitude and $r$ the laser range. Systematic resampling runs when the effective sample size drops below half. Updates only happen above 10 m and faster than 3 m/s: a single height fits a whole contour line, so a hovering vehicle learns nothing. Once the cloud is tighter than 12 m, its mean is fused at 1 Hz with covariance $3\Sigma + 4\,I$.

## Consistency

For a consistent filter, the position NEES $e^\top P_{pp}^{-1} e$ is chi-square with 3 degrees of freedom. One run's NEES samples are strongly correlated in time, so checking the fraction of a single run inside a bound is a weak test, and it fails for good filters. Kestrel uses the ensemble form: average NEES over $N$ seeds at each timestep. Then $N \cdot \overline{\text{NEES}}$ is chi-square with $3N$ degrees of freedom, and the two-sided 95 % bounds come from the Wilson-Hilferty approximation. A scenario passes when the average stays inside those bounds for at least 85 % of the run.

## Mission decisions

| Check | Condition |
| --- | --- |
| Geofence | $\lVert \hat p_{h} \rVert + 3\sigma_h + \frac{\lVert \hat v_h \rVert^2}{2 a_\text{max}} + 5\,\text{m} \ge r_\text{fence}$, with $\sigma_h = \sqrt{P_{xx} + P_{yy}}$ |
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
