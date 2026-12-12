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
      : "Failed"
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
export function explain([t, id, kind, detail], state) {
  const who = id < 0 ? "Team" : callsign(id);
  const left = state.lanes.filter((l) => l[1] < 0).length;
  const impact = left ? left + " lanes unfinished." : "";
  const name = /agent (\d+)/.exec(detail);
  const lane = /lane (\d+)/.exec(detail);
  const hints = {
    agent_failed: [
      "Critical",
      "Aircraft stopped reporting",
      "Simulator failure. The last reported position is frozen. " + impact,
    ],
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
    rth: ["Warning", "Returning to base", detail.replaceAll("_", " ") + ". " + impact],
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
    outcome: a.alive ? (fields?.outcome ?? "flying") : "failed",
  };
}
export class Recorder {
  constructor(plan, layers, site) {
    this.plan = plan;
    this.layers = layers;
    this.site = site;
    this.frames = [];
    this.events = [];
    this.history = Array.from({ length: layers.agents }, () => []);
    this.pending = new Map();
  }
  push(state) {
    state.agents.forEach((a, id) => (a.model = modelAt(this.plan, id)));
    const prev = this.frames.at(-1),
      t = state.t;
    const reports = state.agents.map((a, i) => report(a, prev?.reports[i], t));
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
      if (old >= 0 && done < 0 && !reports[old].alive) this.pending.set(j, old);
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
    const f = this.frames[frame];
    const name = {
      wind: "Wind change",
      fail: "Aircraft failure",
      zone: "Map zone",
      outage: "Sensor or link interruption",
    }[kind];
    const why = kind === "fail" ? callsign(args[0]) : args.join(" / ").replaceAll("_", " ");
    this.events.push({
      frame,
      t: f.t,
      id: -1,
      level: "Advisory",
      kind: "instructor",
      title: name,
      who: "Instructor",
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
export function summary(rec, k = rec.frames.length - 1) {
  const f = rec.frames[k],
    events = rec.events.slice(0, f.eventCount);
  const done = f.lanes.filter((l) => l[1] >= 0).length;
  const agents = f.agents.map((a, i) => {
    const byPhase = {};
    let error = 0,
      peak = 0,
      samples = 0,
      inside = 0,
      minHeight = Infinity;
    for (let j = 0; j <= k; j++) {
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
    const availability = rec.history[i].slice(0, k + 1).filter((h) => !h.lost).length / (k + 1);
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
  return {
    done,
    total: f.lanes.length,
    agents,
    warnings,
    events,
    time: f.t,
    finished: f.finished,
    surveyed: events.filter((e) => e.kind === "lane_done").at(-1)?.t ?? null,
    reassignments: events.filter((e) => e.kind === "handoff").length,
    completed: agents.filter((a) => a.status === "completed").length,
  };
}

export class Engine {
  constructor(module) {
    this.create = module.cwrap("kl_create", "number", ["string", "number"]);
    this.advance = module.cwrap("kl_advance", null, ["number"]);
    this.read = (k) => module.UTF8ToString(module.ccall("kl_" + k, "number", [], []));
    this.ops = {
      zone: module.cwrap("kl_zone", "number", ["string", "number", "number", "number"]),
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
  command(key, ...args) {
    if (this.ops[key](...args)) throw Error(this.read("error"));
    return JSON.parse(this.read("layers"));
  }
}
