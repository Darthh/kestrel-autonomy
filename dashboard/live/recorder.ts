import { callsign } from "./geography.ts";
import { weather, modelAt } from "./missions.ts";
import { models } from "./airframes.ts";
import type { FieldSite } from "./geography.ts";
import type { Plan } from "./missions.ts";

// The JSON the WebAssembly engine returns (apps/kestrel_live_wasm.cpp, src/simulation/live.cpp).
// Flags are 1 or 0. Positions are local north/east metres; heights are above the launch datum.

/** A zone row in Layers: [north, east, radius, active from, active until or null, command index or -1]. */
export type ZoneRow = [n: number, e: number, radius: number, from: number, until: number | null, index: number];
export type ZoneKey = "no_fly_zones" | "gps_jammers" | "gps_spoofers" | "comm_jammers" | "air_defenses";
/** The scenario's limits, in kl_layers().limits. */
export interface Limits {
  nav_sigma_max: number;
  battery_reserve: number;
  battery_critical: number;
  link_timeout: number;
  avoid_radius: number;
  comm_range: number;
  cruise_speed: number;
  wing_speed: number;
  altitude: number;
}
/** kl_layers(): the scenario's fixed geometry and zones, updated by each command. */
export interface Layers extends Record<ZoneKey, ZoneRow[]> {
  fence: number;
  /** [south, west, north, east]. */
  survey: number[];
  mission: string;
  agents: number;
  duration: number;
  airframe: string;
  limits: Limits;
  /** Each aircraft's airframe, for a mixed fleet. */
  airframes: string[];
  /** Survey lanes [north, east, north, east] from start to end; empty for a skill. */
  lanes: number[][];
  /** Rescue exercises: the current that carries the people, north and east m/s. */
  rescue_drift?: [n: number, e: number];
  /** m²/s: how fast the place of someone out of sight grows uncertain, because they may walk. */
  rescue_spread?: number;
}
export interface Deck {
  n: number;
  e: number;
  heave: number;
  /** Degrees. */
  roll: number;
  pitch: number;
  speed: number;
}
export interface Touchdown {
  t: number;
  onDeck: boolean;
  offset: number;
  speed: number;
  /** Degrees. */
  tilt: number;
}
export interface Observation {
  id: number;
  sensor: "optical" | "thermal";
  n: number;
  e: number;
  hits: number;
  time: number;
  /** When it was last detected, and the time n, e and cov are for. */
  last: number;
  at: number;
  /** Position covariance [nn, ne, ee], m². */
  cov: Cov;
}
/** A symmetric 2 x 2 matrix as [nn, ne, ee]. */
export type Cov = [nn: number, ne: number, ee: number];
/** One aircraft in kl_state(). */
export interface EngineAgent {
  id: number;
  alive: number;
  /** "flying" until done, then e.g. completed, crashed, failed, shot_down. */
  outcome: string;
  /** True north, east, height. */
  p: number[];
  /** True north and east velocity. */
  v: number[];
  /** Estimated north and east. */
  e: number[];
  /** Horizontal position covariance [nn, ne, ee]. */
  P: number[];
  /** Horizontal estimate error, m. */
  err: number;
  sigma: number;
  battery: number;
  /** Estimated charge above the reserve after landing, in points: returning now, or after the assigned work. */
  returnMargin: number;
  finishMargin: number;
  /** Active behavior-tree path, "A > B > C". */
  behavior: string;
  wing: number;
  gps: number;
  gps_used: number;
  vo: number;
  link: number;
  safety: number;
  avoiding: number;
  spoof: number;
  /** 0 while a spoofed GPS could lead the aircraft far off unnoticed. */
  gps_checked: number;
  fusions: number;
  task: number;
  surveyAlt: number;
  airframe: string;
  /** Estimated height. */
  alt: number;
  /** Estimated north, east, up velocity. */
  velocity: number[];
  wind: number[];
  accel: number[];
  gyro: number[];
  goal: number[] | null;
  /** The detour still ahead, to the goal: [north, east, metres above the launch point] each. */
  route?: number[][];
  imu_ok: number;
  baro_ok: number;
  mag_ok: number;
  /** Estimated attitude quaternion [w, x, y, z]. */
  attitude: number[];
  deck?: Deck;
  touchdown?: Touchdown;
  observations?: Observation[];
}
/** An engine event: [t, aircraft or -1 for the team, kind, detail]. */
export type EngineEvent = [t: number, id: number, kind: string, detail: string];
/** kl_state(). Events are only those since the previous call. */
export interface EngineState {
  t: number;
  finished: boolean;
  agents: EngineAgent[];
  /** Per lane: [owner, completed by], -1 for none. */
  lanes: [owner: number, done: number][];
  /** When the survey was complete, or null. */
  surveyed: number | null;
  /** Surface vehicles [north, east]. */
  vehicles: number[][];
  /** Fused tracks [north, east, cov nn, cov ne, cov ee]. */
  tracks: number[][];
  events: EngineEvent[];
}
/** kl_tree(): a behavior-tree node and its status. */
export interface TreeNode {
  name: string;
  kind: string;
  status: "idle" | "running" | "success" | "failure";
  children?: TreeNode[];
}
/** The instructor actions Engine.command() takes. */
export type CommandKind = "zone" | "fail" | "outage" | "wind" | "recall";
/** What Recorder.push() takes: the engine state, plus what the station adds. */
export interface StateSample extends EngineState {
  nextTime?: number;
  layers?: Layers;
}
/** An engine agent once recorded, with its visual model id. */
export interface FrameAgent extends EngineAgent {
  model: string;
}
/** What the operator sees of an aircraft: frozen at the last report while the link is down. */
export interface AgentReport extends FrameAgent {
  lost: boolean;
  /** Time of the report shown, or null before the first. */
  seen: number | null;
}
export interface Frame extends StateSample {
  agents: FrameAgent[];
  reports: AgentReport[];
  /** Recorder.events up to and including this frame. */
  eventCount: number;
}
export type EventLevel = "Critical" | "Warning" | "Advisory" | "Info" | "Resolved" | "Trace";
/** An engine event put in operator terms. */
export interface ExplainedEvent {
  t: number;
  id: number;
  who: string;
  kind: string;
  level: EventLevel;
  title: string;
  why: string;
  key: string;
}
export interface RecordedEvent extends ExplainedEvent {
  frame: number;
}
/** One recorded sample of an aircraft's reported track. */
export interface TrackPoint {
  n: number;
  e: number;
  alt: number;
  t: number;
  /** Distance flown so far, m. */
  d: number;
  ground: number | null;
  lost: boolean;
  battery: number;
  sigma: number;
}
export interface TreeSnapshot {
  /** Frame index. */
  k: number;
  t: number;
  tree: TreeNode;
}
/** The same plan flown without instructor changes, in the background worker. */
export interface Baseline {
  key: string;
  running?: boolean;
  error?: string;
  survey?: number | null;
  returned?: number;
}

export const labels: Record<string, string> = {
  Survey: "Surveying",
  Takeoff: "Climbing",
  Land: "Landing",
  FlyHome: "Returning",
  ReturnHome: "Returning",
  Skill: "Skill active",
};
export const activity = (a: Pick<EngineAgent, "alive" | "outcome" | "behavior"> & { lost?: boolean }) =>
  a.lost
    ? a.alive
      ? "Disconnected"
      : a.outcome === "shot_down"
        ? "Shot down"
        : a.outcome === "crashed" ? "Crashed" : "Failed"
    : a.outcome !== "flying"
      ? a.outcome === "completed"
        ? "Landed"
        : a.outcome.replaceAll("_", " ")
      : labels[a.behavior.split(" > ").at(-1)!] || a.behavior.split(" > ").at(-1) || "At base";
const capital = (s: string) =>
  s
    .replaceAll("_", " ")
    .replace(/^./, (c) => c.toUpperCase())
    .replace(/gps|vo\b|imu\b|rth\b/gi, (k) => k.toUpperCase());
const fixed = (x: number | undefined, d = 0) => (Number.isFinite(x) ? (x as number).toFixed(d) : "the");
type LimitsSeen = Partial<Limits> & { fence?: number };
// Why the behavior tree turned for home, in terms of the scenario's own limits (layers.limits).
const returns: Record<string, [title: string, why: (l: LimitsSeen) => string]> = {
  time_budget: ["Returning at work limit", () => "The work window ended. The mission controller is bringing the aircraft home."],
  geofence: ["Returning: geofence risk", (l) => "The estimated position plus 3σ and the braking distance came too close to the " + fixed(l.fence) + " m geofence."],
  nav_degraded: ["Returning: navigation degraded", (l) => "Horizontal uncertainty passed the " + fixed(l.nav_sigma_max) + " m limit. The aircraft gives up its lanes while it still has a fair idea where home is."],
  link_lost: ["Returning: lost link", (l) => "No command heartbeat for more than " + fixed(l.link_timeout) + " s, so the aircraft flies its lost-link plan home."],
  safety_blocked: ["Returning: held by the safety monitor", () => "The runtime-assurance monitor kept braking the commanded motion, so the survey could not progress."],
  battery_low: ["Returning: energy reserve", (l) => "Remaining energy only just covers the flight home plus the " + fixed(l.battery_reserve) + " % reserve."],
  learned: ["Returning: learned policy", () => "The learned contingency policy scored a return above continuing."],
  operator: ["Returning by command", () => "Decision Center requested a return. Peers can claim unfinished lanes."],
  external: ["Returning: requested", () => "An outside caller asked the aircraft to return."],
};
export function explain([t, id, kind, detail]: EngineEvent, state: Pick<StateSample, "lanes" | "layers">): ExplainedEvent {
  const who = id < 0 ? "Team" : callsign(id);
  const left = state.lanes.filter((l) => l[1] < 0).length;
  const impact = left ? left + " lanes unfinished." : "";
  const limits: LimitsSeen = { ...state.layers?.limits, fence: state.layers?.fence };
  const reason = kind === "rth" ? returns[detail.split(":")[0]] : null;
  const name = /agent (\d+)/.exec(detail);
  const lane = /lane (\d+)/.exec(detail);
  const hints: Record<string, [level: EventLevel, title: string, why: string]> = {
    crashed: ["Critical", "Aircraft crashed", "Unexpected surface contact during flight. " + impact],
    agent_failed: [
      "Critical",
      "Aircraft stopped reporting",
      "Simulator failure. The last reported position is frozen. " + impact,
    ],
    missile_inbound: ["Critical", "Missile inbound", "An air defense launched at the aircraft. Impact in 6 s."],
    shot_down: ["Critical", "Shot down", "Air defense destroyed the aircraft. " + impact],
    agent_presumed_lost: [
      "Warning",
      "Team lost contact with " + (name ? callsign(+name[1]) : "a peer"),
      "No broadcast for 10 s. Unfinished lanes return to the auction.",
    ],
    alert_preventive: ["Advisory", "Traffic near", "An aircraft will pass close above or below. Hold this height. " + detail],
    alert_corrective: ["Warning", "Traffic: avoid", "On these courses an aircraft comes too close. " + detail],
    alert_warning: ["Critical", "Traffic: maneuver now", "An aircraft is about to come too close. " + detail],
    alert_clear: ["Resolved", "Traffic clear", "No tracked aircraft raises an alert any more."],
    handoff: ["Advisory", "Lane reassigned", detail],
    lane_blocked: [
      "Warning",
      lane ? "Lane " + (+lane[1] + 1) + " not searched" : "Lane not searched",
      "An end of it is in a no-fly zone or too close to a building, so it could not be flown.",
    ],
    lane_done: [
      "Info",
      lane ? "Lane " + (+lane[1] + 1) + " completed" : "Lane completed",
      impact || "Final survey pass complete.",
    ],
    rth: reason
      ? ["Warning", reason[0], reason[1](limits) + " Engine: " + detail.split(": ").slice(1).join(": ") + ". " + impact]
      : ["Warning", "Returning to base", detail.replaceAll("_", " ") + ". " + impact],
    gps_spoof_detected: ["Critical", "GPS spoofing detected", "GPS drifted away from the independent GPS-free reference solution (CUSUM test), so GPS is isolated. " + detail],
    gps_unchecked: ["Advisory", "GPS unchecked", "Nothing aboard would expose a spoofed GPS in time: " + detail + ". The aircraft still flies on GPS."],
    gps_checked: ["Resolved", "GPS checked again", "The GPS-free reference is accurate enough to expose a spoofed GPS."],
    imu_fault: ["Critical", "IMU fault", "An accelerometer or gyro axis is stuck, so that IMU can no longer be trusted. " + detail],
    obstacle_mapped: ["Info", "Obstacle found", "The lidar sees something the map lacks. The route goes round it."],
    nav_channel_switch: ["Warning", "Navigation changed over", "The aircraft now flies on a spare set of sensors and its own filter. Channel " + detail],
    yaw_backup: ["Warning", "Heading from GPS velocity", "The compass is out of use: the aircraft now finds its heading from GPS velocity. " + detail],
    gps_lost: ["Warning", "GPS lost", "Navigation continues on visual odometry and inertial sensors. Expect uncertainty to grow."],
    vo_lost: ["Warning", "Visual odometry lost", "Without GPS as well, the estimate drifts on inertial sensors alone."],
    link_lost: ["Warning", "Command link lost", "No heartbeat from the ground. After " + fixed(limits.link_timeout) + " s the aircraft returns home."],
    safety_override: ["Warning", "Safety monitor override", "Following the command for 0.5 s and then braking would have crossed the fence, a no-fly zone, a building's margin or the terrain floor, so the monitor braked instead."],
    no_route: ["Warning", "No route", "The goal is unreachable around the buildings and no-fly zones; the aircraft flies direct under the safety monitor."],
    replan: [
      "Advisory",
      "Route replanned",
      /obstacle/.test(detail) ? "An obstacle the map lacked is in the way." : "The active no-fly zones or known jammers changed. " + detail,
    ],
    route: ["Advisory", "Detour planned", "A* found a path around the buildings (8 m + 3σ margin), no-fly zones (10 m + 3σ) and known jammers. " + detail],
    gps_restored: ["Resolved", "GPS restored", detail],
    vo_restored: ["Resolved", "Visual odometry restored", detail],
    link_restored: ["Resolved", "Command link restored", detail],
    emergency: ["Critical", "Emergency landing", detail + " " + impact],
    survey_complete: ["Resolved", "Survey complete", "The aircraft can return to its base."],
    landed: ["Resolved", "Landed", detail],
    behavior: ["Trace", "Behavior changed", detail],
    target_confirmed: [
      "Advisory",
      "Rescue observation",
      detail + ". Review the simulated observation in Camera.",
    ],
    gps_rejected: ["Trace", "GPS sample rejected", detail],
    gps_accepted: ["Trace", "GPS sample accepted", detail],
    telemetry_lost: ["Warning", "Data link offline", "Position and instruments now show the last report."],
    telemetry_restored: ["Resolved", "Data link restored", "Fresh position reports are available."],
  };
  const [level, title, why] = hints[kind] || [
    /loss|lost|reject|degraded|avoiding|wave_off|no_route|skipped|fault/.test(kind) ? "Warning" : "Info",
    capital(kind),
    detail,
  ];
  return { t, id, who, kind, level, title, why: why.trim(), key: [t, id, kind, detail].join("/") };
}

// Keep engineering truth separate. Operator samples freeze at the last received report.
export function report(a: FrameAgent, previous: AgentReport | undefined, t: number): AgentReport {
  const lost = !a.alive || !a.link;
  const final = previous && previous.outcome !== "flying" && !previous.lost;
  const fields = lost || final ? previous : { ...a, p: [...a.e, a.alt], v: a.velocity.slice(0, 2), seen: t };
  const fallback = { ...a, p: [0, 0, 0], v: [0, 0], seen: null };
  return {
    ...(fields || fallback),
    alive: a.alive,
    lost,
    outcome: a.alive ? (fields?.outcome ?? "flying") : ["shot_down", "crashed"].includes(a.outcome) ? a.outcome : "failed",
  };
}
export class Recorder {
  declare plan: Plan;
  /** Planned flight time, s. */
  declare scheduled: number;
  declare layers: Layers;
  declare site: FieldSite;
  declare frames: Frame[];
  declare events: RecordedEvent[];
  /** Per aircraft, one point per frame. */
  declare history: TrackPoint[][];
  declare trees: TreeSnapshot[][];
  /** Lanes whose owner was lost, by lane, with that owner. */
  declare pending: Map<number, number>;
  /** Aircraft recalled by the operator, whose lanes go back to the team. */
  declare recalls: Set<number>;
  /** Set by the station: the no-change baseline run. */
  declare baseline?: Baseline;
  constructor(plan: Plan, layers: Layers, site: FieldSite, scheduled = layers.duration) {
    this.plan = plan;
    this.scheduled = scheduled;
    this.layers = layers;
    this.site = site;
    this.frames = [];
    this.events = [];
    this.history = Array.from({ length: layers.agents }, () => []);
    this.trees = Array.from({ length: layers.agents }, () => []);
    this.pending = new Map();
    this.recalls = new Set();
  }
  // The engine's behavior tree with every node's status, kept whenever an aircraft's active
  // path or outcome changes (tree(i) reads it from the engine at this frame).
  treeAt(i: number, k: number) {
    const list = this.trees[i] || [];
    let found: TreeSnapshot | null = null;
    for (const s of list) if (s.k <= k) found = s;
    return found;
  }
  push(state: StateSample, tree?: (i: number) => TreeNode | null) {
    state.agents.forEach((a, id) => ((a as FrameAgent).model = modelAt(this.plan, id)));
    const prev = this.frames.at(-1),
      t = state.t;
    const reports = state.agents.map((a, i) => report(a as FrameAgent, prev?.reports[i], t));
    if (tree)
      state.agents.forEach((a, i) => {
        const before = prev?.agents[i];
        if (!before || before.behavior !== a.behavior || before.outcome !== a.outcome) {
          const snapshot = tree(i);
          if (snapshot) this.trees[i].push({ k: this.frames.length, t, tree: snapshot });
        }
      });
    const fresh = [...state.events];
    for (const [i, a] of reports.entries()) {
      const h = this.history[i],
        last = h.at(-1);
      const [n, e, alt] = a.p;
      const d = last ? last.d + (a.lost || last.lost ? 0 : Math.hypot(n - last.n, e - last.e)) : 0;
      const ground = this.plan.grid ? this.site.ground(n, e) : this.site.baseHeight;
      h.push({ n, e, alt, t, d, ground, lost: a.lost, battery: a.battery, sigma: a.sigma });
      if (last && a.alive && a.lost !== last.lost)
        fresh.push([t, i, a.lost ? "telemetry_lost" : "telemetry_restored", ""]);
    }
    state.lanes.forEach(([owner, done], j) => {
      const old = prev?.lanes[j]?.[0] ?? -1;
      if (old >= 0 && done < 0 && (!reports[old].alive || this.recalls.has(old))) this.pending.set(j, old);
      if (this.pending.has(j) && owner >= 0 && owner !== this.pending.get(j)) {
        fresh.push([
          t,
          owner,
          "handoff",
          "Lane " +
            (j + 1) +
            " transferred from " +
            callsign(this.pending.get(j)!) +
            " to " +
            callsign(owner) +
            ".",
        ]);
        this.pending.delete(j);
      }
    });
    for (const item of fresh.sort((a, b) => a[0] - b[0]))
      this.events.push({ ...explain(item, state), frame: this.frames.length });
    this.frames.push({ ...state, reports, eventCount: this.events.length } as Frame);
  }
  /** The last frame at or before a time. */
  at(time: number) {
    let lo = 0,
      hi = this.frames.length - 1;
    while (lo < hi) {
      const m = Math.ceil((lo + hi) / 2);
      if (this.frames[m].t <= time + 1e-5) lo = m;
      else hi = m - 1;
    }
    return lo;
  }
  action(frame: number, kind: CommandKind, args: (string | number)[]) {
    if (kind === "recall") this.recalls.add(args[0] as number);
    const f = this.frames[frame];
    const name = {
      wind: "Wind change",
      recall: "Return approved",
      fail: "Aircraft failure",
      zone: "Map zone",
      outage: "Sensor or link interruption",
    }[kind];
    const why = ["fail", "recall"].includes(kind) ? callsign(args[0] as number) : args.join(" / ").replaceAll("_", " ");
    this.events.push({
      frame,
      t: f.t,
      id: -1,
      level: "Advisory",
      kind: kind === "recall" ? "decision" : "instructor",
      title: name,
      who: kind === "recall" ? "Decision Center" : "Instructor",
      why,
      key: [frame, kind, ...args].join("/"),
    });
    f.eventCount = this.events.length;
  }
}

// Coverage means sampled camera footprints, not just traversed waypoints.
// Lazily advance on playback, rebuilding only on a backwards seek.
/** A cell of the coverage grid: its centre, when it was last seen and by which aircraft (a bit each). */
export interface CoverageCell {
  n: number;
  e: number;
  seen: number;
  visits: number;
  mask: number;
}
export interface CoverageStats {
  seen: number;
  overlap: number;
  stale: number;
  total: number;
  priority: number;
  observed: number;
  pct: number;
}
export class Coverage {
  declare rec: Recorder;
  declare dx: number;
  declare dy: number;
  declare cells: CoverageCell[];
  declare cols: number;
  declare rows: number;
  /** The last frame folded in. */
  declare index: number;
  constructor(recorder: Recorder, cols = 32, rows = 24) {
    this.rec = recorder;
    const [s, w, n, e] = recorder.plan.area;
    this.dx = (e - w) / cols;
    this.dy = (n - s) / rows;
    // reset() fills in the rest.
    this.cells = Array.from({ length: cols * rows }, (_, i) => ({
      n: s + (Math.floor(i / cols) + 0.5) * this.dy,
      e: w + ((i % cols) + 0.5) * this.dx,
    }) as CoverageCell);
    this.cols = cols;
    this.rows = rows;
    this.reset();
  }
  reset() {
    this.index = -1;
    for (const c of this.cells) Object.assign(c, { seen: -1, visits: 0, mask: 0 });
  }
  seek(index: number) {
    if (index < this.index) this.reset();
    const { plan, history, frames, site } = this.rec;
    const [s, w] = plan.area;
    const factor = Math.tan((Math.PI * 40) / 180) * weather[plan.weather][1];
    while (this.index < index) {
      const k = ++this.index,
        f = frames[k];
      f.reports.forEach((a, i) => {
        const h = history[i][k],
          r = (h.alt + site.baseHeight - (h.ground ?? site.baseHeight)) * factor;
        if (a.lost || r < 5 || a.outcome !== "flying") return;
        const row = Math.max(0, Math.floor((h.n - r - s) / this.dy));
        const col = Math.max(0, Math.floor((h.e - r - w) / this.dx));
        for (let y = row; y < this.rows && y <= (h.n + r - s) / this.dy; y++)
          for (let x = col; x < this.cols && x <= (h.e + r - w) / this.dx; x++) {
            const c = this.cells[y * this.cols + x];
            if ((c.n - h.n) ** 2 + (c.e - h.e) ** 2 > r * r) continue;
            if (c.seen < 0 || f.t - c.seen > 2) c.visits++;
            c.mask |= 1 << i;
            c.seen = f.t;
          }
      });
    }
    return this.stats(index);
  }
  stats(k: number): CoverageStats {
    const t = this.rec.frames[k].t,
      p = this.rec.plan.priority;
    let seen = 0,
      overlap = 0,
      stale = 0,
      priority = 0,
      observed = 0;
    for (const c of this.cells) {
      const focus = p && c.n >= p[0] && c.e >= p[1] && c.n <= p[2] && c.e <= p[3];
      if (focus) priority++;
      if (c.seen < 0) continue;
      seen++;
      if (focus) observed++;
      if (c.visits > 1 || c.mask & (c.mask - 1)) overlap++;
      if (t - c.seen > 90) stale++;
    }
    return {
      seen,
      overlap,
      stale,
      total: this.cells.length,
      priority,
      observed,
      pct: (100 * seen) / this.cells.length,
    };
  }
}
// Only process newly viewed frames. A backwards seek rebuilds the summary,
// and a command appended at the current frame refreshes the event list.
export interface AgentSummary {
  id: number;
  /** Energy used per flight phase, %. */
  byPhase: Record<string, number>;
  /** Peak horizontal estimate error, m. */
  peak: number;
  /** Share of frames with a live link. */
  availability: number;
  rmse: number;
  /** Share of samples with the error inside 3 sigma. */
  inside: number;
  /** Lowest height above ground while surveying, m (Infinity if none). */
  minHeight: number;
  status: string;
  battery: number;
  distance: number;
  deck: Touchdown | undefined;
  airframe: string;
}
export interface Summary {
  /** Lanes done, of total. */
  done: number;
  total: number;
  agents: AgentSummary[];
  warnings: RecordedEvent[];
  events: RecordedEvent[];
  time: number;
  finished: boolean;
  surveyed: number | null;
  reassignments: number;
  completed: number;
}
interface Totals {
  error: number;
  peak: number;
  samples: number;
  inside: number;
  linked: number;
  minHeight: number;
}
const summaries = new WeakMap<Recorder, { k: number; eventCount: number; totals: Totals[]; value: Summary }>();
export function summary(rec: Recorder, k = rec.frames.length - 1): Summary {
  const f = rec.frames[k];
  const cached = summaries.get(rec);
  if (cached?.k === k && cached.eventCount === f.eventCount) return cached.value;
  const previous = cached && cached.k <= k ? cached : null;
  const totals: Totals[] = [];
  const events = rec.events.slice(0, f.eventCount);
  const done = f.lanes.filter((l) => l[1] >= 0).length;
  const agents = f.agents.map((a, i) => {
    const byPhase: Record<string, number> = { ...previous?.value.agents[i].byPhase };
    let { error = 0, peak = 0, samples = 0, inside = 0, linked = 0, minHeight = Infinity } =
      previous?.totals[i] ?? ({} as Partial<Totals>);
    for (let j = (previous?.k ?? -1) + 1; j <= k; j++) {
      if (!rec.history[i][j].lost) linked++;
      const frame = rec.frames[j],
        b = frame.agents[i];
      if (!b.alive || b.outcome !== "flying") continue;
      error += b.err * b.err;
      samples++;
      peak = Math.max(b.err, peak);
      inside += Number(b.err <= 3 * b.sigma);
      const phase = b.wing ? "Wing" : activity(b);
      byPhase[phase] =
        (byPhase[phase] || 0) + Math.max(0, (rec.frames[j - 1]?.agents[i].battery ?? 100) - b.battery);
      if (b.behavior.endsWith("Survey")) {
        const g = rec.site.ground(b.p[0], b.p[1]);
        if (g !== null) minHeight = Math.min(minHeight, rec.site.baseHeight + b.p[2] - g);
      }
    }
    totals.push({ error, peak, samples, inside, linked, minHeight });
    const availability = linked / (k + 1);
    return {
      id: i,
      byPhase,
      peak,
      availability,
      rmse: Math.sqrt(error / Math.max(1, samples)),
      inside: inside / Math.max(1, samples),
      minHeight,
      status: a.outcome,
      battery: a.battery,
      distance: rec.history[i][k].d,
      deck: a.touchdown,
      airframe: models[a.model],
    };
  });
  const warnings = events.filter((e) => ["Critical", "Warning"].includes(e.level));
  const value: Summary = {
    done,
    total: f.lanes.length,
    agents,
    warnings,
    events,
    time: f.t,
    finished: f.finished,
    surveyed: f.surveyed ?? null,
    reassignments: events.filter((e) => e.kind === "handoff").length,
    // An early return that landed at base also counts toward aircraft recovery.
    completed: agents.filter((a) => a.status === "completed" || a.status.startsWith("rth:")).length,
  };
  summaries.set(rec, { k, eventCount: f.eventCount, totals, value });
  return value;
}

/** The WebAssembly simulator session (one per module instance). */
export class Engine {
  declare module: KestrelModule;
  /** Returns 1 on a bad config, with the reason in read("error"). */
  declare create: (cfg: string, seed: number) => number;
  /** The time the next step reaches. */
  declare time: () => number;
  /** The run's config with commands up to a time, for kestrel_swarm. */
  declare exportAt: (at: number) => string;
  declare advance: (seconds: number) => void;
  /** kl_<k>(): "error", "state", "layers" or "export". */
  declare read: (k: string) => string;
  declare ops: Record<CommandKind, (...args: (string | number)[]) => number>;
  constructor(module: KestrelModule) {
    this.module = module;
    this.create = module.cwrap("kl_create", "number", ["string", "number"]);
    this.time = module.cwrap("kl_time", "number", []);
    this.exportAt = module.cwrap("kl_export_at", "string", ["number"]);
    this.advance = module.cwrap("kl_advance", null, ["number"]);
    this.read = (k: string) => module.UTF8ToString(module.ccall("kl_" + k, "number", [], []));
    this.ops = {
      zone: module.cwrap("kl_zone", "number", ["string", "number", "number", "number"]),
      recall: module.cwrap("kl_recall", "number", ["number"]),
      fail: module.cwrap("kl_fail", "number", ["number"]),
      outage: module.cwrap("kl_outage", "number", ["string", "number"]),
      wind: module.cwrap("kl_wind", "number", ["number", "number"]),
    };
  }
  start(cfg: string, seed: number) {
    if (this.create(cfg, seed)) throw Error(this.read("error"));
    return JSON.parse(this.read("layers")) as Layers;
  }
  state() {
    return JSON.parse(this.read("state")) as EngineState;
  }
  /** Aircraft i's behavior tree, or null if there is no such aircraft. */
  tree(i: number) {
    return JSON.parse(this.module.UTF8ToString(this.module.ccall("kl_tree", "number", ["number"], [i]))) as TreeNode | null;
  }
  command(key: CommandKind, ...args: (string | number)[]) {
    if (this.ops[key](...args)) throw Error(this.read("error"));
    return JSON.parse(this.read("layers")) as Layers;
  }
}
