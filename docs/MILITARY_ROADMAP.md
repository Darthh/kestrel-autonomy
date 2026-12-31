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
- [Phase 5: red sensors and emission control (done)](#phase-5-red-sensors-and-emission-control-done)
- [Phase 6: red behaviour](#phase-6-red-behaviour)
- [Phase 7: the air domain](#phase-7-the-air-domain)
- [Phase 8: ground mobility, units and formations](#phase-8-ground-mobility-units-and-formations)
- [Phase 9: interoperability in depth](#phase-9-interoperability-in-depth)
- [Phase 10: analysis (experiments and measures)](#phase-10-analysis-experiments-and-measures)
- [Phase 11: scale and performance](#phase-11-scale-and-performance)
- [Phase 12: scenario authoring](#phase-12-scenario-authoring)
- [Phase 13: command, control and communications](#phase-13-command-control-and-communications)
- [What we are not building](#what-we-are-not-building)
- [Coordination with other work](#coordination-with-other-work)

## The approach

AFSIM and VBS are different kinds of simulation:

- **AFSIM is constructive.** Computer-controlled platforms (a mover, sensors, radios and decision
  logic, on a side) play out a mission in code, faster than real time, over many runs, and the
  output is analysis.
- **VBS is virtual.** People drive the vehicles and fly the aircraft in a 3-D game engine.

Kestrel is already constructive: a deterministic C++ core, seeded Monte Carlo on a thread pool,
scenario files that state their own pass/fail checks, a regression report on every pull request,
and DIS. So Kestrel becomes an AFSIM-style constructive simulation, and VBS4, VR-Forces or AFSIM
join it over DIS (later HLA) for the virtual side. We do not build a first-person game engine.

Fidelity goes where Kestrel's value is. Kestrel's own drones keep their full stack (navigation
filter, integrity monitoring, behaviour tree, flight models), because the autonomy is what is under
test. Everything else on the battlefield is a platform with simpler models: kinematic movers and
probabilistic sensors. The question Kestrel answers is how well its drones navigate, coordinate,
track and stay safe in a crowded, contested battlespace.

## Rules every phase follows

1. **Opt-in, bit for bit.** A scenario that does not use the new feature replays byte for byte
   (`swarm.json`, telemetry). New randomness gets its own seeded stream so existing streams do not
   shift. The pull request's regression report (SW-12) proves it.
2. **One phase, one pull request**, on a branch named for what it does (`claude/platform-types`),
   merged once tests pass and review finds nothing serious. At most five work branches open on
   origin at once; a short-lived extra branch is merged within the hour.
3. **Every phase ships**: C++ unit tests for the new logic, at least one scenario with `expect_`
   lines that passes on every CI seed, a requirement row in `docs/REQUIREMENTS.md` (the trace check
   fails without one), a section in `docs/REFERENCE.md`, the README table row, and its line struck
   through on this page.
4. **Notional data only.** The repository is public under MIT. No real system's performance from
   anything but open sources, nothing classified or export-controlled (ITAR, EAR). Figures suit a
   swarm's few-kilometre world and are labelled notional. Red platforms carry DIS country 0 (other)
   unless a scenario names a type's enumeration itself.
5. **Performance budget.** Scenarios without platforms must not get slower (`kestrel_bench`).

## Order and dependencies

| Phase | Needs | Size | Status |
|---|---|---|---|
| 1 Platforms | none | done | Sides, movers, air-defence engagements on drones, DIS types |
| 2 Platform types | 1 | S | Done (SW-19) |
| 3 Threat-aware drones | 1 | L | Partly done: known threats, moving keep-out, lookouts, gimballed camera (SW-24), threats heard on the air (SW-27) |
| 4 Live station | 1 | M | |
| 5 Red sensors, emission control | 1, 3 | L | Done (SW-27) |
| 6 Red behaviour | 1, 5 | M | |
| 7 Air domain | 1 | L | Partly done: turn-limited aircraft and patrol orbits (SW-20), many aircraft in the air picture (SW-22), tracking through turns (SWM-12) |
| 8 Ground mobility, units | 1 | L | Partly done: units in formation (SW-21) |
| 9 Interop depth | 5, 7 | M | |
| 10 Analysis | 2 | M | Partly done: experiment runner (SW-23) |
| 11 Scale | 1 | M | |
| 12 Authoring | 2, 8 | M | |
| 13 C2 and comms | 6 | L | |

S is a day's work, M two to three, L a week. Phases 2, 4, 7, 8 and 11 touch separate files and can
run in parallel sessions; 3, 5 and 6 all touch `swarm.cpp` and go one at a time.

## Phase 1: battlefield platforms (done)

`include/kestrel/platform.hpp`, `src/world/platform.cpp`, scenario key `platforms`,
`scenarios/armor_column.cfg`, requirement SW-18.

- Kinds `tank`, `apc`, `sam` (ground) and `jet`, `helo` (air), each with a notional top speed and
  DIS domain and category; the air-defence kind has a notional magazine, reach and hit chance
  against drones.
- Sides blue, red and neutral. Routes driven or flown at a speed, held at the end. Ground platforms
  keep to the terrain and slow on slopes.
- Non-blue ground platforms are a track mission's vehicles; aircraft are non-cooperative traffic;
  red air defences can down drones in range and line of sight.
- DIS: every platform goes out with its own type, force and marking; friendly land entities coming
  in are not targets of the tracker.
- Finding: with the air defence present, custody 78 to 86 % and 1.2 drones lost per run; without it
  82 to 86 % and none. One surviving drone covers a compact column, so the threat costs drones, not
  custody, which is what phase 3 addresses.

Shortcuts left in the code (`shortcut:` comments): aircraft turn instantly at route points
(phase 7 replaces this).

## Phase 2: platform types in the scenario (done)

**Goal.** A scenario defines its own platform types from the built-in kinds, as AFSIM's
`platform_type` does, so a scenario can field a specific vehicle with its own speed and the exact
DIS enumeration a federate needs to show the right model.

**Design.** Key `platform_types`, comma separated: `name base field value ...`, for example
`t90 tank speed 16 dis 1.1.0.1.2.0.0, mi8 helo speed 60`. Fields: `speed` (top speed) and `dis`
(a full seven-field entity type in the base kind's domain). A type name works anywhere a kind does
in `platforms`. Unknown fields, out-of-range values and a name that shadows a built-in kind are
refused. `Platform` holds its own copy of its `PlatformKind`; `kestrel_dis` sends the type's
enumeration.

**Tests.** Parsing and refusals; a type's speed limit applies; DIS sends the type's enumeration.

## Phase 3: threat-aware drones and stand-off sensing

Done (SW-24, `armor_column_aware`): `threats = known` (positions and reaches from an intelligence
feed) as moving no-fly zones padded by 30 s of each air defence's travel, lookouts outside the
envelope, missions re-planning when zones move, and `camera = gimbal` with range-faded detection
and line-of-sight geolocation covariance. No drone lost, custody 49 % against 64 % and 1.2 lost
knowing nothing. Still to do from the design below: `threats = revealed` and limiting exposure
when no safe lookout exists.

**Goal.** Drones that know where air defences are keep custody while losing fewer aircraft. This
answers phase 1's finding.

**Why it needs a sensor change.** At 100 m with an 80° downward cone a drone sees 84 m around it,
while the air defence reaches 600 m, so a downward camera cannot track from outside the envelope.
Real ISR drones stand off with a gimballed, zoomed camera.

**Design.**
- **Stand-off camera** (`camera = gimbal`): the camera points at the tasked track. Detection
  probability falls with slant range (a notional curve out to `camera_range`), and geolocation error
  grows with range and with the drone's own uncertainty, so stand-off costs track quality.
- **Threat picture**, shared over the swarm radio: known air-defence positions and reaches, from a
  briefing (`threats = briefed`), revealed when one engages (`threats = revealed`), or none (today).
- **Tasking**: each drone's goal is the best observation point outside every known envelope plus
  its own 3σ, within camera range; when none exists, at most one drone at a time accepts exposure.
- **Path planning**: known envelopes become moving keep-out circles for the existing A* planner.

**Scenarios.** `armor_column_aware` and `armor_column_revealed`, compared with `armor_column` on
custody and drones lost.

## Phase 4: platforms in the live ground station

**Goal.** Platforms visible and controllable on the public site.

**Design.** The WebAssembly build exports each platform's kind, side, position and heading;
platforms are drawn with NATO joint military symbology (MIL-STD-2525D / APP-6) from `milsymbol`
(MIT licence, vendored with its licence), framed by side; air-defence reach rings; the missile
banner uses each engagement's own flight time; instructor tools place platforms and draw routes;
`armor_column` joins the live presets. Tested with the existing `.test.ts` suite and a headless
screenshot.

## Phase 5: red sensors and emission control (done)

Done (SW-27, `armor_column_emitters`): `sam_radar`, `sam_blink`, `sam_cue` and `threats = emitters`. Drones that
only listen lose none, as when told where the SAM is, and keep 43 % custody against 49 %. A radar that
stays silent most of the time is placed three times worse and costs a drone in one flight of ten.
Left out: a radar cross-section key (scale `sam_radar`'s range by its fourth root) and scheduled windows
other than a repeating one.

**Goal.** Red air defences see drones through a radar that can miss them and can stay silent, and
drones that sense radar emissions learn where the threats are and stay clear.

**Design.** A notional search radar on air-defence types (scan period, detection probability from
range and the drone's radar cross-section, terrain masking, low-angle clutter, track initiation
over several scans); emission control (`always`, `on_cue`, scheduled windows); drones with an RF
receiver hear radiating radars and share bearings, which are combined into a threat position with
covariance for phase 3's threat picture. Scenario: drones locate a radar by its emissions and
route around it.

## Phase 6: red behaviour

**Goal.** An opponent that reacts, as AFSIM's scripted processors do.

**Design.** Red platforms run a small behaviour tree (reusing `bt.hpp`) over red's own picture:
halt and disperse off the road when drones are detected, move into `cover` zones that block
cameras (woods, buildings), relocate an air defence after it has engaged, and re-plan road routes
toward an objective. Scenario: a column that disperses when it sees drones, compared on custody
with one that does not.

## Phase 7: the air domain

**Goal.** Many aircraft with real kinematics, so traffic and patrols behave.

**Design.**
- ~~**Turn-limited aircraft**~~ (done, SW-20, `swarm_helo_patrol`): aircraft turn at a bank-limited rate
  (rate = g·tan(bank)/speed) instead of instantly at route points, with a notional bank limit per
  kind, and a route can repeat (`loop`) to fly an orbit or racetrack patrol until the run ends.
- ~~**Many aircraft in the air picture**~~ (done, SW-22, `swarm_air_picture`): every aircraft platform is non-cooperative
  traffic; each drone keeps a detect-and-avoid track per aircraft and avoids them all, and
  `intruder_miss` and `well_clear_lost` cover every aircraft. The `intruder` key stays a single
  aircraft and replays bit for bit.
- ~~**Graded alerts and guidance bands**~~ (done, SWM-11, `swarm_daa_alerts`): `daa_alerts` grades each
  aircraft preventive, corrective or warning, as in DO-365 and DAIDALUS, and says which headings,
  speeds and climb rates keep well clear. It assumes straight-line flight, like the tracks below.
- ~~**Tracking manoeuvring aircraft**~~ (done, SWM-12, `swarm_helo_overtakes`): with `air_tracker = imm`
  each drone's track follows turns (interacting multiple models) and avoidance keeps clear of every way
  the aircraft could leave its turn. Over 320 patrols, passes under 5 m fell from 58 to 5. A turn begun
  within about 60 m is still a surprise, and the graded alerts still assume straight flight.
- Later: acceleration limits, helicopters that follow the terrain, and every federate aircraft over
  DIS, not only the nearest.

## Phase 8: ground mobility, units and formations

**Goal.** Realistic movement: units moving as one, real roads, off-road speed by terrain.

**Design.**
- ~~**Units in formation**~~ (done, SW-21, `armor_platoon`): a `units` key fields a group of vehicles of one kind or
  type behind a leader that drives the route, the others holding formation slots (column, line,
  wedge) at a spacing, turning with the leader's heading.
- Later: road networks from OpenStreetMap extracts for the atlas sites (ODbL, with attribution) and
  A* routing, the tracker's road prediction on any road network, and off-road speed by land cover.

## Phase 9: interoperability in depth

**Goal.** A real federate sees everything that happens and its entities come in as what they are.

**Design.** Inbound entity types mapped to Kestrel kinds by table (a federate tank comes in as a
`tank` with its force and marking); Fire and Detonation PDUs for the air-defence engagements that
already happen; dead-reckoning thresholds (send when extrapolation drifts) with a 5 s heartbeat;
simulation management PDUs (start, stop, freeze); an optional HLA RPR FOM federate behind a CMake
option; an `opendis`-based federate in CI.

## Phase 10: analysis (experiments and measures)

**Goal.** Questions answered with confidence, which is what AFSIM is mostly used for.

**Design.**
- ~~**Experiment runner**~~ (done, SW-23, `experiments/armor_column_radio.exp`): an experiment file names a base scenario, factors
  (scenario keys) with levels, and seeds; `kestrel_study experiment` runs every
  combination on the existing tooling and writes a table of measures per design point (mean and a
  bootstrap 95 % interval over seeds), as CSV and Markdown.
- Later: Latin hypercube designs, a dashboard page comparing design points, and the existing Sobol
  tool over the same factors.

## Phase 11: scale and performance

**Goal.** Hundreds of platforms with eight drones, still faster than real time: platforms stepped at
10 Hz, a spatial grid for range queries, cached line-of-sight checks, numbers recorded with
`kestrel_bench`.

## Phase 12: scenario authoring

**Goal.** Orders of battle that are pleasant to write: `order_of_battle = file.json` alongside the
one-line keys, the live station's instructor placing units and drawing routes, and validation errors
that name the unit and field.

## Phase 13: command, control and communications

**Goal.** Orders and reports that take time and can be disrupted: a C2 hierarchy per side, messages
over radio networks modelled with the existing link budget, latency and jammers, and red reacting
only when an order reaches a unit. Measure: decision cycle time per side.

## What we are not building

- A first-person 3-D game engine (VBS's role): VBS4 joins over DIS instead.
- Strike, targeting or weapon-effects modelling for blue forces. Kestrel's drones are sensors and
  their autonomy is what is under test.
- Real system performance data, classified or export-controlled data, or red forces labelled as a
  real country by default.
- Infantry, naval combat and space, until the platforms above are solid.

## Coordination with other work

- Another agent ("Astra") owns realistic computer vision, aircraft-specific physics, full
  fixed-wing 6-DOF and the atmosphere for Kestrel's own drones. Phase 7's movers are for other
  aircraft only; phase 3's stand-off camera is a detection model, not image synthesis.
- The ground station has [shared rescue tracks](RESCUE_WORLD.md) (#28), [Mission
  Commander](COMMANDER.md) objective plans (#31) and a [Decision Center](DECISION_CENTER.md) for
  early returns (#32). Phase 3's threat picture should reuse #28's track fusion. The browser-only
  teaming (#29) and indoor mapping (#30) exercises were closed: they did not use Kestrel's engine.
