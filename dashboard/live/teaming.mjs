// A one-second, planar, civilian dispatch exercise. Distances are metres east/north
// of the simulated launch pad. The station's aircraft and flight engine stay paused.
import { callsign } from "./geography.mjs";
import { models } from "./airframes.mjs";

export const home = { x: 0, y: 0 };
export const bridge = { x: 840, y: 550 };
export const radioRange = 1110;
export const reserve = 20;
export const roles = {
  survey: "Survey",
  verify: "Thermal check",
  inspect: "Close inspection",
  watch: "Fire watch",
  relay: "Radio relay",
};
const dwell = { verify: 6, inspect: 8, watch: 40 };
const gap = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
const away = (p) => gap(p, home) > 0;
const remote = (p) => gap(p, home) > radioRange;
const flightTime = (a, point, from = a) => Math.ceil(gap(from, point) / a.speed);
const reserveTime = (a) => (a.capacity * reserve) / 100;
export const energy = (a) => (100 * a.remaining) / a.capacity;

// These are simulated loadouts and pack durations, independent of aircraft specs.
// The first scout has already flown most of a sortie. A second scout is on call.
const roster = [
  ["vbat", ["survey"], 28, 2400, 570],
  ["mavic3", ["verify", "survey"], 16, 1100],
  ["ghostx", ["inspect", "survey"], 24, 1550],
  ["vbat", ["watch", "survey"], 28, 2400],
  ["evomax", ["relay"], 18, 1450],
  ["mavic3", ["verify", "relay", "survey"], 16, 1100],
];
const aircraft = ([model, skills, speed, capacity, remaining = capacity], id) => ({
  id, name: callsign(id), model: model === "mavic3" ? "Mavic 3T" : models[model],
  ...home, skills, speed, capacity, remaining, job: null, recalled: false,
  waiting: false, reason: "Ready at the launch pad.", trail: [],
});

export function assignment(a) {
  if (a.waiting) return "Waiting for relay";
  if (a.job) return roles[a.job.role] + " " + a.job.label;
  if (away(a)) return "Returning";
  return a.recalled ? "Recovered" : "Ready";
}

function lanes() {
  return Array.from({ length: 6 }, (_, row) => ({
    role: "survey", label: "L" + (row + 1), owner: null, previous: null,
    // Transfer the cursor with the lane so no completed samples are reflown.
    points: Array.from({ length: 9 }, (_, i) => ({ x: 200 + i * 180, y: 175 + row * 180 })),
    cursor: 0,
    get goal() { return this.points[this.cursor]; },
  }));
}

export class WildfireTeam {
  constructor(seed = 1) {
    this.seed = seed;
    this.t = 0;
    this.fleet = roster.map(aircraft);
    this.lanes = lanes();
    this.relay = { role: "relay", label: "", goal: bridge, owner: null, previous: null };
    this.events = [];
    this.reports = [];
    this.status = "active";
    this.handoffs = 0;
    // Only the sensor simulation reads the hidden locations. The dispatcher
    // sees nothing until a survey aircraft visits the corresponding sample.
    this.sources = [0, 2, 4].map((row, i) => ({
      point: this.lanes[row].points[1 + ((seed * (i + 1) + i * 5) % 7)],
      hot: i !== 1,
    }));
    this.dispatch();
  }

  get connected() {
    const a = this.fleet[this.relay.owner];
    return Boolean(a && gap(a, bridge) === 0);
  }
  get samples() {
    return this.lanes.reduce((n, lane) => n + lane.cursor, 0);
  }
  get total() {
    return this.lanes.reduce((n, lane) => n + lane.points.length, 0);
  }
  get pending() {
    return this.reports.filter((r) => r.role !== "closed");
  }
  event(kind, reason, a) {
    this.events.push({ t: this.t, kind, who: a?.name || "Team", reason });
    if (a) a.reason = reason;
  }

  // A field observer can add a fresh heat report while the exercise is running.
  report(point, hot = true, source = "Field observer") {
    if (this.status !== "active") return;
    const label = "H" + (this.reports.length + 1);
    this.reports.push({
      role: "verify", label, goal: { x: point.x, y: point.y }, hot,
      owner: null, previous: null, elapsed: 0,
    });
    this.event("detected", source + " reported " + label + ". Thermal check requested.");
  }

  free(a) {
    if (a.job) {
      a.job.owner = null;
      a.job.previous = a.id;
    }
    a.job = null;
    a.waiting = false;
  }
  recall(id, reason = "Operator recalled aircraft.") {
    const a = this.fleet[id];
    if (!a || a.recalled || this.status !== "active") return;
    const released = a.job && (a.job.label || roles[a.job.role]);
    this.free(a);
    a.recalled = true;
    this.event("return", reason + (released ? " Released " + released + "." : ""), a);
    this.dispatch();
  }

  // Bid by arrival time with penalties for leaving a survey and calling the
  // replacement out of standby. Specialist work can interrupt lower-priority
  // surveys, but never another specialist task. Stable order breaks ties.
  assign(job) {
    if (job.owner !== null || !job.goal) return;
    const bids = [];
    for (const a of this.fleet) {
      if (a.recalled || !a.skills.includes(job.role)) continue;
      if (a.job && (a.job.role !== "survey" || job.role === "survey")) continue;
      const eta = flightTime(a, job.goal);
      const need = eta + (dwell[job.role] || 0) + flightTime(a, home, job.goal);
      if (a.remaining - need < reserveTime(a)) continue;
      const standby = a.id === 5 && !this.fleet[0].recalled && !away(a);
      const penalty = (a.job ? 10 : 0) + (standby ? 120 : 0);
      const preferred = job.role === "survey" ? [0, 0, 45, 60, 0, 0][a.id] :
        a.skills[0] === job.role ? 0 : 45;
      bids.push({ a, score: eta + penalty + preferred, eta });
    }
    const bid = bids.sort((a, b) => a.score - b.score)[0];
    if (!bid) return;
    const { a, eta } = bid;
    const release = a.job ? " Released " + a.job.label + "." : "";
    this.free(a);
    const previous = this.fleet[job.previous];
    const transfer = previous && previous !== a;
    if (transfer) this.handoffs++;
    a.job = job;
    job.owner = a.id;
    const detail = job.role === "relay" ? " to reach the far lanes" : " " + job.label;
    this.event(transfer ? "handoff" : "assign",
      roles[job.role] + detail + (transfer ? " from " + previous.name : "") +
      " · " + eta + " s transit." + release, a);
  }

  dispatch() {
    if (this.status !== "active") return;
    // Demand a relay before approaching a remote sample. The second radio
    // aircraft can take over even after the primary has been recalled.
    const needRelay = this.lanes.some((l) => l.goal && remote(l.points.at(-1))) ||
      this.pending.some((r) => remote(r.goal));
    if (needRelay) this.assign(this.relay);
    else if (this.relay.owner !== null) {
      const a = this.fleet[this.relay.owner];
      this.free(a);
      this.event("release", "Relay released. Remaining work is in direct range.", a);
    }
    for (const report of this.pending) this.assign(report);
    const open = this.lanes.filter((l) => l.goal);
    let active = open.filter((l) => l.owner !== null).length;
    for (const lane of open) {
      if (active >= 2) break;
      if (lane.owner !== null) continue;
      this.assign(lane);
      if (lane.owner !== null) active++;
    }
    if (!open.length && !this.pending.length) {
      this.status = "recovering";
      this.event("complete", "Survey and checks complete. Recover the team.");
    } else {
      const jobs = this.fleet.filter((a) => a.job);
      const progressing = jobs.some((a) => a.job.role !== "relay" && (!remote(a.job.goal) || this.relay.owner !== null));
      if (!progressing && !this.fleet.some((a) => !a.job && away(a) && !a.recalled)) {
        this.status = "blocked";
        this.event("blocked", "No capable aircraft can reach the remaining work with a safe return. Recover the team.");
        for (const a of this.fleet) this.free(a);
      }
    }
  }

  arrive(a) {
    const job = a.job;
    if (job.role === "relay") return;
    if (job.role === "survey") {
      const source = this.sources.find((s) => s.point === job.goal);
      if (source) this.report(source.point, source.hot, a.name);
      job.cursor++;
      if (!job.goal) {
        this.free(a);
        this.event("survey", job.label + " complete.", a);
      }
      return;
    }
    if (++job.elapsed < dwell[job.role]) return;
    this.free(a);
    const label = job.label;
    const outcomes = {
      verify: job.hot ? ["inspect", "Heat confirmed. Send a close inspection."] : ["closed", "Thermal check cleared a false alarm."],
      inspect: ["watch", "Inspection complete. Request 40 s of fire watch."],
      watch: ["closed", "Fire watch complete."],
    };
    const [next, message] = outcomes[job.role];
    this.event(job.role, label + " · " + message, a);
    job.elapsed = 0;
    job.previous = null;
    job.role = next;
  }

  advance() {
    if (this.finished) return;
    this.t++;
    const linked = this.connected;
    for (const a of this.fleet) {
      if (!a.job && !away(a)) continue;
      const before = flightTime(a, home);
      if (a.job && a.remaining - reserveTime(a) <= before + 2) {
        this.recall(a.id, "Return reserve reached.");
      }
      const goal = a.job?.goal || home;
      const length = gap(a, goal);
      const ratio = length ? Math.min(1, a.speed / length) : 1;
      const step = ratio === 1 ? goal : { x: a.x + (goal.x - a.x) * ratio, y: a.y + (goal.y - a.y) * ratio };
      const wait = Boolean(a.job && remote(step) && !linked);
      if (wait !== a.waiting) {
        this.event("link", wait ? "Holding for a radio relay." : "Link restored. Continue assignment.", a);
        a.waiting = wait;
      }
      if (!wait) {
        if (length > 0) {
          a.trail.push({ x: a.x, y: a.y });
          if (a.trail.length > 45) a.trail.shift();
        }
        a.x = step.x;
        a.y = step.y;
      }
      a.remaining--;
      if (!wait && a.job && ratio === 1) {
        if (a.job.role === "relay" && length > 0) this.event("relay", "Relay online over the survey area.", a);
        this.arrive(a);
      } else if (!a.job && !away(a)) {
        this.event("land", "Back at base with " + Math.floor(energy(a)) + "% remaining.", a);
      }
    }
    this.dispatch();
    if (this.status !== "active" && this.fleet.every((a) => !away(a))) {
      this.status = this.status === "blocked" ? "incomplete" : "complete";
      this.event("end", "All aircraft at base.");
    }
  }

  get finished() {
    return this.status === "complete" || this.status === "incomplete";
  }
}
