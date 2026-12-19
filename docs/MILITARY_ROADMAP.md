# Military simulation roadmap

How Kestrel grows from a drone simulator into a multi-domain military simulation in the manner of
AFSIM, with VBS-class virtual simulators joining over DIS. Written 2026-12-18, when phase 1 landed.
Each phase below is one pull request: small enough to review, opt-in, tested, with a scenario that
measures something.

## Contents

- [The approach](#the-approach)
- [Rules every phase follows](#rules-every-phase-follows)
- [Order and dependencies](#order-and-dependencies)
- [Phase 1: battlefield platforms (done)](#phase-1-battlefield-platforms-done)
- [Phase 2: platform types in the scenario](#phase-2-platform-types-in-the-scenario)
- [Phase 3: threat-aware drones and stand-off sensing](#phase-3-threat-aware-drones-and-stand-off-sensing)
- [Phase 4: platforms in the live ground station](#phase-4-platforms-in-the-live-ground-station)
- [Phase 5: red sensors, emission control and blue ESM](#phase-5-red-sensors-emission-control-and-blue-esm)
- [Phase 6: the kill chain (blue strike, damage, BDA)](#phase-6-the-kill-chain-blue-strike-damage-bda)
- [Phase 7: red behaviour](#phase-7-red-behaviour)
- [Phase 8: the air domain](#phase-8-the-air-domain)
- [Phase 9: ground mobility, units and formations](#phase-9-ground-mobility-units-and-formations)
- [Phase 10: interoperability in depth](#phase-10-interoperability-in-depth)
- [Phase 11: analysis (experiments and measures of effectiveness)](#phase-11-analysis-experiments-and-measures-of-effectiveness)
- [Phase 12: scale and performance](#phase-12-scale-and-performance)
- [Phase 13: scenario authoring](#phase-13-scenario-authoring)
- [Phase 14: command, control and communications](#phase-14-command-control-and-communications)
- [What we are not building](#what-we-are-not-building)
- [Coordination with other work](#coordination-with-other-work)

## The approach

AFSIM and VBS are different kinds of simulation:

- **AFSIM is constructive.** Computer-controlled platforms (a mover, sensors, weapons, radios and
  decision logic, on a side) fight an engagement or a mission in code, faster than real time, over
  many runs, and the output is analysis: who saw whom, who shot whom, what it cost.
- **VBS is virtual.** People drive the vehicles and fly the aircraft in a 3-D game engine.

Kestrel is already constructive: a deterministic C++ core, seeded Monte Carlo on a thread pool,
scenario files that state their own pass/fail checks, a regression report on every pull request,
and DIS. So Kestrel becomes an AFSIM-style constructive simulation, and VBS4, VR-Forces or AFSIM
join it over DIS (later HLA) for the virtual side. We do not build a first-person game engine.

Fidelity goes where Kestrel's value is. Kestrel's own drones keep their full stack (navigation
filter, integrity monitoring, behaviour tree, flight models), because the autonomy is what is under
test. Everything else on the battlefield is a platform with simpler models: kinematic movers,
probabilistic sensors and engagement-level weapons (probability of kill, not warhead physics), as
AFSIM does at the engagement level.

## Rules every phase follows

1. **Opt-in, bit for bit.** A scenario that does not use the new feature replays byte for byte
   (`swarm.json`, telemetry). New randomness gets its own seeded stream so existing streams do not
   shift. The pull request's regression report (SW-12) proves it.
2. **One phase, one pull request**, on a branch named for what it does (`claude/platform-types`),
   merged once tests pass and review finds nothing serious. At most five work branches open on
   origin at once.
3. **Every phase ships**: C++ unit tests for the new logic, at least one scenario with `expect_`
   lines that passes on every CI seed, a requirement row in `docs/REQUIREMENTS.md` (the trace check
   fails without one), a section in `docs/REFERENCE.md`, the README table row, and a line struck
   through on this page.
4. **Notional data only.** The repository is public under MIT. No real system's performance (radar
   ranges, kill probabilities, signatures) from anything but open sources, nothing classified or
   export-controlled (ITAR, EAR). Figures are picked to suit a swarm's few-kilometre world and are
   labelled notional. Red platforms carry DIS country 0 (other), never a real country.
5. **Engagement level, not weapon engineering.** Weapons are probabilities, ranges, flight times and
   damage states, as in AFSIM's engagement-level models.
6. **Performance budget.** Scenarios without platforms must not get slower (`kestrel_bench`).

## Order and dependencies

| Phase | Needs | Size | Why this order |
|---|---|---|---|
| 1 Platforms | none | done | Sides, movers, SAMs, DIS types |
| 2 Platform types | 1 | S | Unlocks every later scenario and sensitivity sweeps over threat figures |
| 3 Threat-aware drones | 1, 2 | L | Phase 1's finding: the escort costs drones; this is the autonomy answer |
| 4 Live station | 1 | M | Makes it visible on the public site |
| 5 Red sensors, EMCON, ESM | 1, 3 | L | SAMs stop being omniscient; drones find SAMs by their emissions |
| 6 Kill chain | 1, 2 | L | Find, fix, track, target, engage, assess |
| 7 Red behaviour | 1, 5 | M | A thinking opponent: halt, disperse, hide, shoot and scoot |
| 8 Air domain | 1 | L | Many aircraft, real turns, patrols |
| 9 Ground mobility | 1 | L | Real roads, off-road, formations |
| 10 Interop depth | 5, 6, 8 | M | Fire, Detonation, Emission PDUs; inbound types; HLA |
| 11 Analysis | 2, 6 | M | AFSIM's main use: experiments and measures of effectiveness |
| 12 Scale | 1 | M | Hundreds of platforms |
| 13 Authoring | 2, 9 | M | Orders of battle in files and in the station |
| 14 C2 and comms | 6, 7 | L | Orders, reports, approval, jamming red C2 |

S is a day's work, M two to three, L a week. Phases 2, 4, 8, 9 and 12 touch separate files and can
run in parallel sessions; 3, 5, 6 and 7 all touch `swarm.cpp` and go one at a time.

## Phase 1: battlefield platforms (done)

Landed with this page. `include/kestrel/platform.hpp`, `src/platform.cpp`, scenario key
`platforms`, `scenarios/armor_column.cfg`, requirement SW-18.

- Kinds `tank`, `apc`, `sam` (ground) and `jet`, `helo` (air), each with notional top speed, DIS
  domain and category, and for the SAM a magazine, reach, missile speed, kill probability and reload.
- Sides blue, red and neutral. Routes driven or flown at a speed, held at the end. Ground platforms
  keep to the terrain and slow on slopes.
- Non-blue ground platforms are a track mission's vehicles; the aircraft nearest a drone is the
  intruder; red SAMs fire at drones in range and line of sight.
- DIS: every platform goes out with its own type, force and marking; friendly land entities coming
  in are not targets.
- Finding: with the SAM, custody 78 to 86 % and 1.2 drones lost per run; without it 82 to 86 % and
  none. One surviving drone covers a compact column, so the escort costs drones, not custody.

Shortcuts left in the code (`shortcut:` comments): aircraft turn instantly at route points
(phase 8); a missile's flight time is fixed at launch (phase 6 adds fly-out).

## Phase 2: platform types in the scenario

**Goal.** A scenario defines its own platform types from the built-in kinds, as AFSIM's
`platform_type` does, so threats can be tuned per scenario and swept in sensitivity studies.

**Design.**
- Key `platform_types`, comma separated: `name base field value ...`, for example
  `shorad sam missiles 4 reach 1500 pk 0.7 reload 6, t90 tank speed 16 dis 1.1.0.1.2.0.0`.
  Fields: `speed` (top speed), `missiles`, `reach`, `missile_speed`, `pk`, `reload`, and `dis`
  (a full seven-field entity type, so a federate can show a specific model).
- A type name works anywhere a kind does in `platforms`. Unknown fields, out-of-range values and a
  type shadowing a built-in kind are refused.
- `Platform` holds its own copy of its `PlatformKind` (set at parse) instead of a pointer into the
  static table; `spec()` returns it. `kestrel_dis` uses the type's `dis` when given.
- Sensitivity: `kestrel_tools.sensitivity` gains parameters that address one field of a type
  (`platform_types:shorad.pk`), rewriting the key per sample, so Sobol indices over kill
  probability, reach and magazine come for free.

**Tests.** Parsing and refusals; a type's fields reach the engagement (a 4-missile SAM fires 4);
DIS sends the type's enumeration; a sensitivity run over `pk` on `armor_column` gives a first-order
index for drones lost.

**Scenario.** `armor_column_shorad`: a longer-reach, larger-magazine SAM type; expect more losses.

**Done when** both column scenarios pass every seed and the sensitivity doc shows pk's index.

## Phase 3: threat-aware drones and stand-off sensing

**Goal.** Drones that know where the SAMs are keep custody while losing fewer aircraft. This
answers phase 1's finding.

**Why it needs a sensor change.** At 100 m with an 80° downward cone a drone sees 84 m around it,
while the SAM reaches 600 m, so no downward camera can track the column from outside the envelope.
Real ISR drones stand off with a gimballed, zoomed EO/IR camera.

**Design.**
- **Stand-off camera** (`camera = gimbal`): the camera points at the tasked track, not straight
  down. Detection probability falls with slant range (a notional curve: `detect_prob` out to
  `camera_range`/3, half at `camera_range`, nothing beyond), and geolocation error grows with range
  and with the drone's own attitude and position uncertainty, so stand-off costs track quality.
  It reuses `SarCamera`'s detection and geolocation path with a pointing direction.
- **Threat picture**, per drone, shared over the swarm radio like the claims: SAM positions and
  reaches. Knowledge comes from `threats = briefed` (positions known at the start, as an intel
  brief), `threats = revealed` (a SAM is revealed when it fires: the launch point goes on the radio),
  or `threats = none` (today's behaviour, the default).
- **Tasking** (`assignTracks`): each drone's goal is the best observation point for its track:
  within camera range, outside every known envelope plus its own 3σ and a margin. When no such
  point exists the drone weighs the track's information gain against exposure (time inside the
  envelope times the SAM's kill probability per launch window) and only one drone at a time accepts
  exposure on the same column (`max_exposed = 1`).
- **Path planning**: known envelopes become moving keep-out circles for the A* planner, which
  already handles time-varying zones with a 3σ margin; transit routes go around them.

**Tests.** Observation-point geometry (outside the envelope, inside camera range); briefed threats
keep drones out; a revealed SAM becomes known to drones that heard the radio, not to the others;
stand-off detection probability and error grow with range.

**Scenarios.** `armor_column_aware` (briefed, gimbal camera): expect at most one drone lost and
custody at least 0.6. `armor_column_revealed`: the first launch reveals the SAM; expect fewer
losses than `armor_column`. Report the trade in REFERENCE: custody against drones lost for none,
revealed and briefed.

**Done when** the three-way comparison is in the reference and all pass every seed.

## Phase 4: platforms in the live ground station

**Goal.** Platforms visible and controllable on the public site.

**Design.**
- `kestrel_live_wasm.cpp` exports each platform's kind, side, position, heading and missiles left
  per frame; `live.cpp` records instructor-placed platforms as scenario items, as zones are today.
- Symbols: NATO joint military symbology (MIL-STD-2525D / APP-6) from `milsymbol` (MIT licence,
  vendored under `dashboard/live/assets/vendor/` with its licence), frame by side (blue friend, red
  hostile, green neutral), icon by kind. SAM reach rings, a line from launcher to target while a
  missile flies, a burst on `shot_down` or `missile_missed`.
- The missile banner uses each launch's own flight time (parsed from the event, today it assumes
  6 s), and says "missed" on `missile_missed`.
- Instructor tools: drop a tank, APC, SAM or aircraft, draw its route by clicking, set its side.
- `armor_column` joins `LIVE_PRESETS` in `kestrel_tools/dashboard.py`.
- Optional: platforms in the 3-D terrain view as simple CC0 glTF models.

**Tests.** `tools/tests/*.test.mjs` for the symbol mapping and the banner; `test_live.cpp` for
recorded platform items replaying bit for bit; a headless screenshot at `#demo@110` for the docs.

## Phase 5: red sensors, emission control and blue ESM

**Goal.** SAMs see drones through a radar that can miss them, can stay silent, and give themselves
away when they emit. Drones find SAMs by their emissions (the start of SEAD).

**Design.**
- **Red search radar** on air-defence types: scan period, detection probability from a notional
  radar equation in signal-to-noise terms (range⁴, drone radar cross-section `rcs` per airframe,
  notional 0.01 to 0.1 m²), terrain masking (as now) and ground clutter at low elevation angles.
  A SAM engages only a drone it holds in track (`m` of `n` scans) instead of knowing every drone.
- **Emission control**: `emcon` per type: `always`, `on_cue` (radiate only after a cue, such as a
  drone heard or seen nearby), or a schedule of windows. A silent SAM cannot engage.
- **Blue ESM**: drones carry an RF receiver (`esm = 1`) that hears radiating radars within a range
  and measures a bearing with notional error. Bearings from several drones, shared over the radio,
  are triangulated into a SAM position with covariance (a small least-squares fix, Kalman-updated
  as bearings arrive), which feeds phase 3's threat picture as `threats = detected`.
- **Blue jamming of red radar**: a drone with a jammer raises the radar's noise floor along its
  bearing; burn-through range reuses `link_budget`'s jammer arithmetic.
- New events: `radar_on`, `radar_off`, `track_held`, `emitter_located`.

**Tests.** Radar detection probability against range and RCS; m-of-n track initiation; EMCON
windows stop engagements; triangulation error shrinks with bearing spread and count; burn-through
range matches the link-budget formula.

**Scenarios.** `sam_hunt`: four drones locate an EMCON SAM in a valley by its emissions; expect
the located position within 50 m on every seed. `armor_column_detected`: phase 3 with detected
threats.

## Phase 6: the kill chain (blue strike, damage, BDA)

**Goal.** The full chain: find, fix, track, target, engage, assess, with sensor-to-shooter time as
the headline measure.

**Design.**
- **Blue shooters** as platform kinds: `howitzer` (indirect fire: rounds in a mission, time of
  flight from range, impact error as a notional CEP), `lm` (a loitering munition launched toward a
  track, flying the track's prediction at its speed and diving when its seeker sees the target),
  and weapons on `helo`.
- **Target nomination**: a track becomes a target when its position sigma is under a threshold
  for a hold time and it is hostile; the swarm sends a fire mission over the radio to the nearest
  shooter in range with rounds left. `strike_approval` adds a timed human-on-the-loop step
  (phase 14 makes it a real C2 exchange).
- **Damage**: notional damage states per target kind (none, mobility kill, firepower kill,
  catastrophic) drawn from a lethal radius per weapon against a vulnerability per kind. A mobility
  kill stops the platform; a catastrophic one removes it; a firepower kill stops a SAM firing.
- **Assessment (BDA)**: a drone re-observes the impact point; its camera reports destroyed or not
  with a notional confusion rate; unassessed targets are re-nominated.
- **Missile fly-out**: SAM missiles and loitering munitions fly a kinematic path (proportional
  navigation at constant speed), so a drone can outrun or out-turn one at the edge of reach,
  replacing phase 1's fixed flight time.
- **Fratricide check**: blue platforms are never nominated; a test asserts it.
- DIS Fire and Detonation PDUs for every shot (phase 10 finishes the interop side).

**Tests.** Nomination thresholds; CEP sampling statistics; damage-state probabilities; BDA
confusion; proportional navigation hits a constant-velocity target and misses one that turns hard
enough; no blue nomination ever.

**Scenario.** `armor_column_strike`: three drones and a howitzer battery against the column; expect
sensor-to-shooter time, targets killed and rounds used within bounds; no fratricide.

**Metrics** added to `swarm.json` and the rules: `targets_killed`, `rounds_fired`,
`sensor_to_shooter_mean`, `bda_correct`, `fratricide`.

## Phase 7: red behaviour

**Goal.** An opponent that reacts, as AFSIM's scripted processors do.

**Design.**
- Red platforms (or units, after phase 9) run a small behaviour tree, reusing `bt.hpp`, over red's
  own picture (phase 5's radar, plus visual detection of drones within a notional range).
- Behaviours: halt and disperse off the road on detecting drones or after a strike; move into
  `cover` zones (new scenario zones that block cameras: woods, buildings); SAM shoot-and-scoot
  (relocate after firing, silent while moving); decoys (`decoy` kind: looks like a tank to the
  camera, worthless to a strike, revealed by BDA).
- Route planning on the road network toward an objective, re-planned when blocked.

**Tests.** Each behaviour fires on its trigger; dispersal points are off the road and inside cover
where possible; decoys are tracked and struck like tanks but count as no kill.

**Scenarios.** `armor_column_reactive`: the column disperses when engaged; report custody and
kills against the non-reactive column.

## Phase 8: the air domain

**Goal.** Many aircraft with real kinematics, so air traffic, patrols and air threats behave.

**Design.**
- **Point-mass aircraft mover**: speed, bank-limited turn rate, climb and acceleration limits, and
  Dubins turns between route points, replacing phase 1's instant turns. Helicopters can hover and
  fly terrain-following routes at a height above ground.
- **Patterns**: `orbit` and `racetrack` route items (combat air patrol, AEW orbit), repeated until
  a time.
- **Many intruders**: the swarm's single `intruder` becomes a list; each drone keeps one DAA track
  per aircraft, avoidance considers all, and `intruder_miss` / `well_clear_lost` become worst-case
  and summed over aircraft. The `intruder` key stays as one aircraft, bit for bit.
- Inbound DIS aircraft all come in, not only the nearest.

**Tests.** Turn radius matches speed and bank; Dubins path lengths; orbits repeat; avoidance of two
converging aircraft; single-intruder scenarios replay bit for bit.

**Scenarios.** `swarm_air_picture`: a survey under a helicopter patrol and a transiting jet; expect
no loss of well clear.

## Phase 9: ground mobility, units and formations

**Goal.** Realistic movement: real roads, off-road speed by terrain, and units moving as one.

**Design.**
- **Road network**: a graph of roads with classes (motorway, primary, track) and speeds, from
  OpenStreetMap extracts for the atlas sites (vendored GeoJSON with attribution, ODbL) or the
  existing grid. A* routing between points; the tracker's road-constrained prediction moves from
  `RoadGrid` to a `RoadNetwork` interface (the grid becomes one implementation, bit for bit).
- **Off-road trafficability**: speed by slope (as now) and land cover (water impassable from the
  existing water mask, woods slow).
- **Units**: `unit` entries: a platoon of N vehicles of a type with a formation (column, line,
  wedge, echelon) and spacing; the leader follows the route, the others hold formation slots and
  close up at halts.

**Tests.** A* on a small graph; formation slots rotate with the leader's heading; vehicles never
enter water; grid scenarios replay bit for bit.

**Scenarios.** `armor_platoon_offroad`: a platoon in wedge crossing open ground; the tracker without
road prediction; expect custody bounds.

## Phase 10: interoperability in depth

**Goal.** A real federate sees everything that happens and can take part in it.

**Design.**
- DIS Fire and Detonation PDUs for SAM launches, strikes and loitering munitions (munition entity
  types from SISO-REF-010, event IDs, detonation results), Emission PDUs for radars (phase 5),
  Collision PDUs never (no collisions modelled).
- Inbound: a federate's platform type maps to a Kestrel kind by table (land category 1 → `tank`,
  28 → `sam`, air → `jet`/`helo`), keeping its force and marking; a federate's Fire and Detonation
  PDUs against Kestrel's drones apply damage.
- Dead-reckoning thresholds (send when the extrapolation drifts past a position or angle limit, as
  the standard intends), heartbeat 5 s.
- Simulation management PDUs: start, stop, freeze.
- Optional HLA: an RPR FOM 2 federate over an open-source RTI behind a CMake option, off by default.
- CI: an `opendis`-based Python federate exercises every PDU type over loopback.

**Tests.** Byte layouts against hand-worked PDUs, as SW-16 does; round trips through `opendis`;
a federate's detonation downs a drone.

## Phase 11: analysis (experiments and measures of effectiveness)

**Goal.** Questions answered with confidence, which is what AFSIM is used for.

**Design.**
- **Experiment files** (`experiments/*.toml` or `.cfg`): a base scenario, factors (scenario keys
  and `platform_types` fields) with levels, a design (full factorial, Latin hypercube), seeds per
  point. `kestrel_tools.experiment` runs it on the existing thread pool and writes one table.
- **Measures of effectiveness**: exchange ratio (red losses per blue loss), drones lost per
  custody-hour, sensor-to-shooter time, probability of mission success, each with confidence
  intervals (bootstrap over seeds).
- A dashboard page comparing design points, and the existing Sobol tool over the same factors.

**Tests.** Designs generate the right points; confidence intervals cover a known mean in a
synthetic test; a small experiment over `armor_column` runs in CI.

## Phase 12: scale and performance

**Goal.** Hundreds of platforms with eight drones, still faster than real time.

**Design.** Platforms step at 10 Hz instead of the IMU rate (interpolated for sensors in between);
a uniform spatial grid for range queries (engagement, detection, ESM); line-of-sight results cached
per pair at 2 Hz; profile with `kestrel_bench` and record the numbers. Target: 500 platforms and
8 drones at 10× real time on one core.

**Tests.** Grid queries match brute force; the 10 Hz step matches the per-step result within a
tolerance; platform-free scenarios no slower.

## Phase 13: scenario authoring

**Goal.** Orders of battle that are pleasant to write and to edit.

**Design.** `order_of_battle = file.json` (units, types, routes, sides) alongside the one-line
`platforms` key; the live station's instructor places units, draws routes and saves them back as
scenario items (the live station already records operator actions); validation errors point at the
unit and field.

## Phase 14: command, control and communications

**Goal.** Orders and reports that take time, can be jammed and need approval.

**Design.** A C2 hierarchy per side (company, platoons); orders and reports as messages over radio
networks modelled with the existing link budget, latency and jammers; red reacts only when an order
reaches a unit; blue strikes wait for an approval message from a ground-station node (the
human-on-the-loop step), timed and loggable. Jamming red C2 delays its reactions; a measure:
decision cycle time per side.

## What we are not building

- A first-person 3-D game engine (VBS's role): VBS4 joins over DIS instead.
- Weapon-effect engineering (warhead, fragmentation, penetration physics): engagement-level
  probabilities only.
- Real system performance data, classified or export-controlled data, or red forces labelled as a
  real country.
- Infantry and dismounted forces, naval combat and space, until the platforms above are solid.

## Coordination with other work

- Another agent ("Astra") owns realistic computer vision, aircraft-specific physics, full
  fixed-wing 6-DOF and the atmosphere for Kestrel's own drones. Phase 8's point-mass mover is for
  other aircraft only; phase 3's stand-off camera is a detection model, not image synthesis.
- Open Codex draft pull requests touch nearby ground: a shared world model (#28), mixed-fleet
  teaming (#29), Mission Commander objective plans (#31) and a Decision Center for early returns
  (#32). Phase 3's threat picture and phase 6's nomination should reuse #28's world model and #31's
  objectives if they land first.
