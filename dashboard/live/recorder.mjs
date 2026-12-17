import { callsign } from "./geography.mjs";
import { weather, modelAt } from "./missions.mjs";
import { models } from "./airframes.mjs";

export const labels = {
  Survey: "Surveying",
  Takeoff: "Climbing",
  Land: "Landing",
  FlyHome: "Returning",
  ReturnHome: "Returning",
  Skill: "Skill active",
};
export const activity = (a) =>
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
      : labels[a.behavior.split(" > ").at(-1)] || a.behavior.split(" > ").at(-1) || "At base";
const capital = (s) =>
  s
    .replaceAll("_", " ")
    .replace(/^./, (c) => c.toUpperCase())
    .replace(/gps|vo\b|imu\b|rth\b/gi, (k) => k.toUpperCase());
const fixed = (x, d = 0) => (Number.isFinite(x) ? x.toFixed(d) : "the");
// Why the behavior tree turned for home, in terms of the scenario's own limits (layers.limits).
const returns = {
  geofence: ["Returning: geofence risk", (l) => "The estimated position plus 3σ and the braking distance came too close to the " + fixed(l.fence) + " m geofence."],
  nav_degraded: ["Returning: navigation degraded", (l) => "Horizontal uncertainty passed the " + fixed(l.nav_sigma_max) + " m limit. The aircraft gives up its lanes while it still has a fair idea where home is."],
  link_lost: ["Returning: lost link", (l) => "No command heartbeat for more than " + fixed(l.link_timeout) + " s, so the aircraft flies its lost-link plan home."],
  safety_blocked: ["Returning: held by the safety monitor", () => "The runtime-assurance monitor kept braking the commanded motion, so the survey could not progress."],
  battery_low: ["Returning: energy reserve", (l) => "Remaining energy only just covers the flight home plus the " + fixed(l.battery_reserve) + " % reserve."],
  learned: ["Returning: learned policy", () => "The learned contingency policy scored a return above continuing."],
  operator: ["Returning by command", () => "Decision Center requested a return. Peers can claim unfinished lanes."],
  external: ["Returning: requested", () => "An outside caller asked the aircraft to return."],
};
export function explain([t, id, kind, detail], state) {
  const who = id < 0 ? "Team" : callsign(id);
  const left = state.lanes.filter((l) => l[1] < 0).length;
  const impact = left ? left + " lanes unfinished." : "";
  const limits = { ...state.layers?.limits, fence: state.layers?.fence };
  const reason = kind === "rth" ? returns[detail.split(":")[0]] : null;
  const name = /agent (\d+)/.exec(detail);
  const lane = /lane (\d+)/.exec(detail);
  const hints = {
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
    handoff: ["Advisory", "Lane reassigned", detail],
    lane_done: [
      "Info",
      lane ? "Lane " + (+lane[1] + 1) + " completed" : "Lane completed",
      impact || "Final survey pass complete.",
    ],
    rth: reason
      ? ["Warning", reason[0], reason[1](limits) + " Engine: " + detail.split(": ").slice(1).join(": ") + ". " + impact]
      : ["Warning", "Returning to base", detail.replaceAll("_", " ") + ". " + impact],
    gps_spoof_detected: ["Critical", "GPS spoofing detected", "GPS drifted away from the independent GPS-free reference solution (CUSUM test), so GPS is isolated. " + detail],
    imu_fault: ["Critical", "IMU fault", "An accelerometer or gyro axis is stuck; inertial navigation can no longer be trusted. " + detail],
    gps_lost: ["Warning", "GPS lost", "Navigation continues on visual odometry and inertial sensors. Expect uncertainty to grow."],
    vo_lost: ["Warning", "Visual odometry lost", "Without GPS as well, the estimate drifts on inertial sensors alone."],
    link_lost: ["Warning", "Command link lost", "No heartbeat from the ground. After " + fixed(limits.link_timeout) + " s the aircraft returns home."],
    safety_override: ["Warning", "Safety monitor override", "Following the command for 0.5 s and then braking would have crossed the fence, a no-fly zone or the terrain floor, so the monitor braked instead."],
    no_route: ["Warning", "No route", "The goal is unreachable around the no-fly zones; the aircraft flies direct under the safety monitor."],
    replan: ["Advisory", "Route replanned", "The active no-fly zones or known jammers changed. " + detail],
    route: ["Advisory", "Detour planned", "A* found a path around the no-fly zones and known jammers (10 m + 3σ margin). " + detail],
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
export function report(a, previous, t) {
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
  constructor(plan, layers, site, scheduled = layers.duration) {
    this.plan = plan;
    this.scheduled = scheduled;
    this.layers = layers;
    this.site = site;
    this.frames = [];
    this.events = [];
    this.history = Array.from({ length: layers.agents }, () => []);
    this.trees = Array.from({ length: layers.agents }, () => []);
    this.pending = new Map();
  }
  // The engine's behavior tree with every node's status, kept whenever an aircraft's active
  // path or outcome changes (tree(i) reads it from the engine at this frame).
  treeAt(i, k) {
    const list = this.trees[i] || [];
    let found = null;
    for (const s of list) if (s.k <= k) found = s;
    return found;
  }
  push(state, tree) {
    state.agents.forEach((a, id) => (a.model = modelAt(this.plan, id)));
    const prev = this.frames.at(-1),
      t = state.t;
    const reports = state.agents.map((a, i) => report(a, prev?.reports[i], t));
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
      if (old >= 0 && done < 0 && (!reports[old].alive || this.recalls?.has(old))) this.pending.set(j, old);
      if (this.pending.has(j) && owner >= 0 && owner !== this.pending.get(j)) {
        fresh.push([
          t,
          owner,
          "handoff",
          "Lane " +
            (j + 1) +
            " transferred from " +
            callsign(this.pending.get(j)) +
            " to " +
            callsign(owner) +
            ".",
        ]);
        this.pending.delete(j);
      }
    });
    for (const item of fresh.sort((a, b) => a[0] - b[0]))
      this.events.push({ ...explain(item, state), frame: this.frames.length });
    this.frames.push({ ...state, reports, eventCount: this.events.length });
  }
  at(time) {
    let lo = 0,
      hi = this.frames.length - 1;
    while (lo < hi) {
      const m = Math.ceil((lo + hi) / 2);
      if (this.frames[m].t <= time + 1e-5) lo = m;
      else hi = m - 1;
    }
    return lo;
  }
  action(frame, kind, args) {
    if (kind === "recall") (this.recalls ??= new Set()).add(args[0]);
    const f = this.frames[frame];
    const name = {
      wind: "Wind change",
      recall: "Return approved",
      fail: "Aircraft failure",
      zone: "Map zone",
      outage: "Sensor or link interruption",
    }[kind];
    const why = ["fail", "recall"].includes(kind) ? callsign(args[0]) : args.join(" / ").replaceAll("_", " ");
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
export class Coverage {
  constructor(recorder, cols = 32, rows = 24) {
    this.rec = recorder;
    const [s, w, n, e] = recorder.plan.area;
    this.dx = (e - w) / cols;
    this.dy = (n - s) / rows;
    this.cells = Array.from({ length: cols * rows }, (_, i) => ({
      n: s + (Math.floor(i / cols) + 0.5) * this.dy,
      e: w + ((i % cols) + 0.5) * this.dx,
    }));
    this.cols = cols;
    this.rows = rows;
    this.reset();
  }
  reset() {
    this.index = -1;
    for (const c of this.cells) Object.assign(c, { seen: -1, visits: 0, mask: 0 });
  }
  seek(index) {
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
  stats(k) {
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
const summaries = new WeakMap();
export function summary(rec, k = rec.frames.length - 1) {
  const f = rec.frames[k];
  const cached = summaries.get(rec);
  if (cached?.k === k && cached.eventCount === f.eventCount) return cached.value;
  const previous = cached && cached.k <= k ? cached : null;
  const totals = [];
  const events = rec.events.slice(0, f.eventCount);
  const done = f.lanes.filter((l) => l[1] >= 0).length;
  const agents = f.agents.map((a, i) => {
    const byPhase = { ...previous?.value.agents[i].byPhase };
    let { error = 0, peak = 0, samples = 0, inside = 0, linked = 0, minHeight = Infinity } =
      previous?.totals[i] ?? {};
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
  const value = {
    done,
    total: f.lanes.length,
    agents,
    warnings,
    events,
    time: f.t,
    finished: f.finished,
    surveyed: events.filter((e) => e.kind === "lane_done").at(-1)?.t ?? null,
    reassignments: events.filter((e) => e.kind === "handoff").length,
    // An early return that landed at base also counts toward aircraft recovery.
    completed: agents.filter((a) => a.status === "completed" || a.status.startsWith("rth:")).length,
  };
  summaries.set(rec, { k, eventCount: f.eventCount, totals, value });
  return value;
}

export class Engine {
  constructor(module) {
    this.module = module;
    this.create = module.cwrap("kl_create", "number", ["string", "number"]);
    this.advance = module.cwrap("kl_advance", null, ["number"]);
    this.read = (k) => module.UTF8ToString(module.ccall("kl_" + k, "number", [], []));
    this.ops = {
      zone: module.cwrap("kl_zone", "number", ["string", "number", "number", "number"]),
      recall: module.cwrap("kl_recall", "number", ["number"]),
      fail: module.cwrap("kl_fail", "number", ["number"]),
      outage: module.cwrap("kl_outage", "number", ["string", "number"]),
      wind: module.cwrap("kl_wind", "number", ["number", "number"]),
    };
  }
  start(cfg, seed) {
    if (this.create(cfg, seed)) throw Error(this.read("error"));
    return JSON.parse(this.read("layers"));
  }
  state() {
    return JSON.parse(this.read("state"));
  }
  tree(i) {
    return JSON.parse(this.module.UTF8ToString(this.module.ccall("kl_tree", "number", ["number"], [i])));
  }
  command(key, ...args) {
    if (this.ops[key](...args)) throw Error(this.read("error"));
    return JSON.parse(this.read("layers"));
  }
}
