import test from "node:test";
import assert from "node:assert/strict";
import { departures, objectives, objectivePlan, orderedDraft, goalStatus, readOrder } from "../../dashboard/live/commander.ts";
import { template, config, validate, replaySpec, version, params, estimate } from "../../dashboard/live/missions.ts";
import { Engine } from "../../dashboard/live/recorder.ts";
import { engine as wasm, needsEngine } from "./engine.ts";
import type { Goal } from "../../dashboard/live/commander.ts";
import type { CoverageStats, Frame, Summary } from "../../dashboard/live/recorder.ts";
import type { Plan } from "../../dashboard/live/missions.ts";

const presets = { sandbox: { title: "sandbox", text: "agents=3\nsurvey=100 -300 600 300\ncomm_drop=0.2\ncomm_range=1500\n" } };
const field = { baseHeight: 25, ground: () => 25 };
const draft = template("wildfire", presets);
const goals = Object.keys(objectives) as Goal[];
const proposal = (goal: Goal, p = draft) => objectivePlan(wasm, p, { goal, minutes: 12, reserve: 25, coverage: 95 }, 1);
const compile = (p: Plan) => config(p, presets, [], field);

test("Commander converts six objectives without changing the original plan or legacy defaults", needsEngine, () => {
  const before = structuredClone(draft);
  for (const goal of goals) {
    const p = proposal(goal);
    const opts = params(compile(p));
    assert.equal(opts.survey_until, "720");
    assert.equal(opts.battery_reserve, "25");
    assert.deepEqual(replaySpec({ version, plan: p }).plan, p);
    assert.equal(p.site, draft.site);
  }
  assert.deepEqual(before, draft);
  assert.doesNotMatch(compile(draft), /survey_priority|survey_until|survey_passes/);
  assert.equal(params(compile(proposal("search"))).survey_priority, "200 -100 500 100");
  assert.equal(params(compile(proposal("rescue"))).sar_targets, "10");
  assert.equal(params(compile(proposal("inspect"))).skill, "orbit");
  assert.match(params(compile(proposal("inspect"))).skill_args, /^350 0 /);
  assert.equal(params(compile(proposal("terrain"))).elevation_grid.split(" ").length, 4225);
  assert.deepEqual(proposal("monitor").area, draft.priority);
  assert.ok(proposal("maintain").intent!.passes >= 2);
});

test("Intent validation protects shared plans and repeated sweep limits", needsEngine, () => {
  const p = proposal("maintain");
  for (const patch of [{ goal: "__proto__" }, { passes: 5 }, { minutes: 91 }, { coverage: 101 },
    { reserve: 1 }, { reserve: "15\nnew_key=1" }]) {
    assert.throws(() => validate({ ...p, intent: { ...p.intent, ...patch } } as Plan));
  }
  assert.throws(() => validate({ ...p, count: 1, loss: 0 }));
  const c = { seen: 98, stale: 5, total: 100, overlap: 65, pct: 98 } as CoverageStats;
  const f = { reports: [] } as Pick<Frame, "reports">,
    s = { events: [], finished: false } as unknown as Summary;
  assert.match(goalStatus(p, c, f, s), /65.0% repeat/);
  assert.match(goalStatus(proposal("monitor"), c, f, s), /93.0% seen/);
  assert.match(goalStatus(proposal("search"), c, f, s), /goal met/);
});

test("All generated plans fly in the WASM simulator with matching lane counts", needsEngine, () => {
    const engine = new Engine(wasm);
    for (const goal of goals) {
      const p = proposal(goal);
      const layers = engine.start(compile(p), 1);
      assert.equal(layers.lanes.length, estimate(p).lanes, goal);
      assert.equal(layers.limits.battery_reserve, 25);
      engine.advance(30);
      assert.equal(engine.state().agents.length, p.count);
    }
  });

test("The page gets a typed order as the engine read it, whatever the letters", needsEngine, () => {
  assert.deepEqual(readOrder(wasm, "Survey the café, the north half, for 20 minutes; don’t fly low “now”", draft.area), {
    goal: "search",
    area: [350, -300, 600, 300],
    minutes: 20,
    read: [["Objective", "Search area"], ["Area", "North half"], ["Start return by", "20 min"]],
    kept: ["Coverage goal", "Reserve", "Team", "Altitude"],
    unread: ["café", "don't fly low “now”"],
    clashes: [],
  });
});

const propose = (text: string, p = draft) => {
  const order = readOrder(wasm, text, p.area);
  const { goal = "search", minutes = 12, reserve = 20, coverage = 90 } = order;
  const plan = objectivePlan(wasm, orderedDraft(p, order, goal), { goal, minutes, reserve, coverage }, 1);
  return { plan, notes: departures(p, order, plan) };
};

test("A typed order becomes a valid plan and says where the plan departs from it", needsEngine, () => {
  const before = structuredClone(draft);
  const { plan, notes } = propose("survey the north half with 4 drones, back with 30% battery within 20 minutes");
  const opts = params(compile(plan));
  assert.deepEqual([opts.survey, opts.agents, opts.battery_reserve, opts.survey_until], ["350 -300 600 300", "4", "30", "1200"]);
  // The drawn priority box, 200 to 500 m north, keeps the part inside the new area.
  assert.deepEqual(plan.priority, [350, -100, 500, 100]);
  assert.deepEqual(notes, ["The priority box was cut to the new area."]);
  assert.deepEqual(propose("monitor the north half").plan.area, [350, -300, 600, 300]);
  assert.deepEqual(propose("inspect the structure with 3 drones at 200 m, 80% coverage").notes, [
    "You asked for 3 aircraft. This objective flies 1.",
    "You asked for 200 m. Mission Commander plans this objective at 150 m.",
    "An inspection has no coverage goal.",
  ]);
  const mixed = { ...draft, fleet: ["bolt", "ghostx", "vbat"], profile: "bolt", preset: false };
  assert.deepEqual(propose("search with 4 drones", mixed).plan.fleet, ["bolt", "ghostx", "vbat", "bolt"]);
  assert.deepEqual(before, draft);
});

test("Typed numbers out of range meet the existing plan validation", needsEngine, () => {
  assert.throws(() => propose("search for 3 hours"), /Check the objective, work window, coverage goal and reserve/);
  assert.throws(() => propose("search with 5% battery left"), /Check the objective, work window/);
  assert.throws(() => compile(propose("search with 99 drones").plan), /Review the highlighted numeric limits/);
});
