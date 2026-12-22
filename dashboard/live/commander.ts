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

export function objectivePlan(draft: Plan, request: Request, visibility: number, relief = 0): Plan {
  const { goal, minutes, reserve, coverage } = request;
  const inspect = goal === "inspect";
  const single = inspect || goal === "rescue";
  const repeated = goal === "maintain" || goal === "monitor";
  const count = single ? 1 : Math.max(draft.count, repeated ? 2 : 1);
  const area = (goal === "monitor" && draft.priority ? draft.priority : draft.area).slice() as Rect;
  const [south, west, north, east] = area;
  const width = east - west;
  const window = minutes * 60;
  // Scale the footprint to stay inside the station's row limit. More overlap
  // in mapping mode and at high coverage targets. Round to whole metres.
  const overlap = (goal === "terrain" ? 0.95 : goal === "monitor" ? 1.07 : 1.08) - 0.003 * coverage;
  const swathFactor = 2 * Math.tan(40 * Math.PI / 180) * visibility * overlap;
  const clearance = Math.max(40, Math.ceil(Math.max(width / 47, 20) / swathFactor));
  const alt = Math.max(Math.min(draft.alt, 150), Math.ceil(relief + clearance));
  const intervals = Math.max(1, Math.min(47, Math.floor(width / 20),
    Math.ceil(width / ((alt - relief) * swathFactor))));
  const spacing = Math.max(20, Math.floor(width / intervals), Math.floor(width / 48) + 1);
  const rows = Math.floor(width / spacing + 1e-9) + 1;
  const passTime = (rows * (north - south) + width) / (10 * count);
  const passes = repeated ? Math.min(4, Math.max(2, Math.floor((window - alt / 3) / passTime))) : 1;
  const intent = { goal, minutes, reserve, coverage, passes };
  const p: Plan = {
    ...draft, intent, count, area, alt, spacing, preset: false,
    // These exercises use the sandbox physics. Keep the selected field and any
    // explicitly chosen mixed fleet when the objective supports its size.
    id: goal === "rescue" ? "mountain" : goal === "terrain" ? "forest" :
      inspect ? "offshore" : goal === "maintain" ? "infrastructure" : "sandbox",
    fleet: !single && draft.fleet.length === count ? [...draft.fleet] : [],
    skill: inspect ? "orbit" : "survey", loss: count > 1 ? draft.loss : 0,
    sea: 0, grid: goal === "terrain" || draft.grid,
    priority: goal === "monitor" ? null : draft.priority,
  };
  if (inspect) {
    const a = draft.priority || area;
    p.orbit = Math.min(500, Math.max(25, Math.round(Math.min(a[2] - a[0], a[3] - a[1]) / 3)));
    p.dwell = Math.min(600, Math.round(window * 0.75));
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
