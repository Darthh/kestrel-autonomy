import type { Plan, Rect } from "./missions.ts";
import type { CoverageStats, Frame, Summary } from "./recorder.ts";

export type Goal = "search" | "monitor" | "inspect" | "rescue" | "maintain" | "terrain";
/** What the operator asks for. */
export interface Request {
  goal: Goal;
  /** Work window from launch. */
  minutes: number;
  /** Battery kept for landing, percent. */
  reserve: number;
  /** Coverage goal, percent. */
  coverage: number;
}
/** The objective kept with a generated plan. */
export interface Intent extends Request {
  /** Sweeps of the area. */
  passes: number;
}

// Translate a bounded civilian objective into normal, editable station inputs.
// The flight engine owns assignment, energy limits and the return decision.
export const objectives: Record<Goal, string> = {
  search: "Search area",
  monitor: "Monitor area",
  inspect: "Inspect structure",
  rescue: "Search and rescue",
  maintain: "Maintain coverage",
  terrain: "Map terrain",
};

export function checkIntent(p: Plan) {
  if (p.intent === undefined) return;
  const v = p.intent;
  const between = (x: number, lo: number, hi: number) => Number.isInteger(x) && x >= lo && x <= hi;
  if (!v || typeof v.goal !== "string" || !Object.hasOwn(objectives, v.goal) ||
      !between(v.minutes, 2, 90) || !between(v.reserve, 12, 60) ||
      !between(v.coverage, 50, 100) || !between(v.passes, 1, 4))
    throw Error("Check the objective, work window, coverage goal and reserve.");
  if ((["maintain", "monitor"].includes(v.goal) ? v.passes < 2 || p.count < 2 : v.passes !== 1) ||
      (v.goal === "inspect" ? p.skill !== "orbit" : p.skill !== "survey") ||
      (v.goal === "terrain" && !p.grid) || (v.goal === "rescue" && p.id !== "mountain"))
    throw Error("Regenerate the mission after changing its capability, team size or surface.");
}

export function objectivePlan(engine: KestrelModule, draft: Plan, request: Request, visibility: number, relief = 0): Plan {
  const { goal, minutes, reserve, coverage } = request;
  const inspect = goal === "inspect";
  const area = (goal === "monitor" && draft.priority ? draft.priority : draft.area).slice() as Rect;
  // The engine scales the camera strips to the objective (src/mission/commander.cpp).
  const at = engine.ccall("kl_sweep", "number", ["string", ...Array<string>(10).fill("number")], [goal, minutes, coverage, ...area, draft.count, draft.alt, visibility, relief]) / 8;
  const [count, alt, spacing, passes] = engine.HEAPF64.slice(at, at + 4);
  const intent = { goal, minutes, reserve, coverage, passes };
  const p: Plan = {
    ...draft, intent, count, area, alt, spacing, preset: false,
    // These exercises use the sandbox physics. Keep the selected field and any
    // explicitly chosen mixed fleet when the objective supports its size.
    id: goal === "rescue" ? "mountain" : goal === "terrain" ? "forest" :
      inspect ? "offshore" : goal === "maintain" ? "infrastructure" : "sandbox",
    fleet: !inspect && draft.fleet.length === count ? [...draft.fleet] : [],
    skill: inspect ? "orbit" : "survey", loss: count > 1 ? draft.loss : 0,
    sea: 0, grid: goal === "terrain" || draft.grid,
    priority: goal === "monitor" ? null : draft.priority,
  };
  if (inspect) {
    const a = draft.priority || area;
    p.orbit = Math.min(500, Math.max(25, Math.round(Math.min(a[2] - a[0], a[3] - a[1]) / 3)));
    p.dwell = Math.min(600, Math.round(minutes * 45));
  }
  checkIntent(p);
  return p;
}

// Compare measured cell visits to the original objective in replay as well.
export function goalStatus(p: Plan, c: CoverageStats, f: Pick<Frame, "reports">, s: Pick<Summary, "events" | "finished">) {
  const v = p.intent!;
  if (v.goal === "inspect") {
    const done = s.events.some(e => e.kind === "skill" && e.why.includes("orbit complete")) ||
      f.reports[0]?.outcome === "completed";
    return done ? "Orbit complete" : s.finished ? "Orbit incomplete" : "Inspection underway";
  }
  const pct = v.goal === "maintain" ? 100 * c.overlap / c.total :
    v.goal === "monitor" ? 100 * (c.seen - c.stale) / c.total : c.pct;
  const label = v.goal === "maintain" ? "repeat coverage" : v.goal === "monitor" ? "seen in 90 s" : "coverage";
  return `${pct.toFixed(1)}% ${label} · ${pct >= v.coverage ? "goal met" : "goal " + v.coverage + "%"}`;
}

/** What a typed order sets. Settings it does not mention are absent. */
export interface Order extends Partial<Request> {
  area?: Rect;
  count?: number;
  alt?: number;
  /** Each setting read, for the operator to check: [name, value]. */
  read: [name: string, value: string][];
  /** The settings left as they were. */
  kept: string[];
  /** The operator's own words that set nothing. */
  unread: string[];
  /** Settings given two different values, so left as they were. */
  clashes: string[];
}
/** Read a typed order against the drawn survey area. The phrases it knows are in src/mission/commander.cpp. */
export function readOrder(engine: KestrelModule, text: string, area: Rect): Order {
  return JSON.parse(engine.ccall("kl_order", "string", ["string", "number", "number", "number", "number"], [text, ...area]));
}

/** The drawn plan with the order's area, team and altitude, ready for objectivePlan(). */
export function orderedDraft(draft: Plan, { area = draft.area, count = draft.count, alt = draft.alt }: Partial<Order>, goal: Goal): Plan {
  let priority = draft.priority;
  if (area !== draft.area && priority) {
    const box = area.map((v, i) => (i < 2 ? Math.max : Math.min)(v, priority![i])) as Rect;
    // An area named in the order replaces the box Monitor would narrow to.
    priority = goal === "monitor" || box[2] - box[0] < 30 || box[3] - box[1] < 30 ? null : box;
  }
  const fleet = draft.fleet.length ? Array.from({ length: count }, (_, i) => draft.fleet[i] || draft.profile) : [];
  return { ...draft, area, priority, count, alt, fleet };
}

/** Where the proposal cannot follow the order's own numbers or the drawn priority box. */
export function departures(draft: Plan, order: Partial<Order>, p: Plan) {
  const notes: string[] = [];
  if ((order.count ?? p.count) !== p.count) notes.push(`You asked for ${order.count} aircraft. This objective flies ${p.count}.`);
  if ((order.alt ?? p.alt) !== p.alt) notes.push(`You asked for ${order.alt} m. Mission Commander plans this objective at ${p.alt} m.`);
  if (order.coverage && p.skill === "orbit") notes.push("An inspection has no coverage goal.");
  if (order.area && draft.priority && String(p.priority) !== String(draft.priority))
    notes.push(p.priority ? "The priority box was cut to the new area." : "The priority box is left out of the new area.");
  return notes;
}
