import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { existsSync } from "node:fs";
import { departures, objectives, objectivePlan, orderedDraft, goalStatus, readOrder } from "../../dashboard/live/commander.ts";
import { template, config, validate, replaySpec, version, params, estimate } from "../../dashboard/live/missions.ts";
import { Engine } from "../../dashboard/live/recorder.ts";
import type { Goal, Order } from "../../dashboard/live/commander.ts";
import type { CoverageStats, Frame, Summary } from "../../dashboard/live/recorder.ts";
import type { Plan } from "../../dashboard/live/missions.ts";

const presets = { sandbox: { title: "sandbox", text: "agents=3\nsurvey=100 -300 600 300\ncomm_drop=0.2\ncomm_range=1500\n" } };
const field = { baseHeight: 25, ground: () => 25 };
const draft = template("wildfire", presets);
const goals = Object.keys(objectives) as Goal[];
const proposal = (goal: Goal, p = draft) => objectivePlan(p, { goal, minutes: 12, reserve: 25, coverage: 95 }, 1);
const compile = (p: Plan) => config(p, presets, [], field);

test("Commander converts six objectives without changing the original plan or legacy defaults", () => {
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

test("Intent validation protects shared plans and repeated sweep limits", () => {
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

test("All generated plans fly in the WASM simulator with matching lane counts",
  { skip: !existsSync(new URL("../../build-wasm/kestrel_live.js", import.meta.url)) }, async () => {
    const engine = new Engine(await createRequire(import.meta.url)("../../build-wasm/kestrel_live.js")());
    for (const goal of goals) {
      const p = proposal(goal);
      const layers = engine.start(compile(p), 1);
      assert.equal(layers.lanes.length, estimate(p).lanes, goal);
      assert.equal(layers.limits.battery_reserve, 25);
      engine.advance(30);
      assert.equal(engine.state().agents.length, p.count);
    }
  });

// The drawn area is 100 to 600 m north and 300 m west to 300 m east.
const north = [350, -300, 600, 300], centre = [225, -150, 475, 150];
type Expected = Partial<Omit<Order, "area">> & { area?: number[] };
const orders: [text: string, expected: Expected][] = [
  ["survey the north half, avoid the jammer, be back with 30% battery within 20 minutes",
    { goal: "search", area: north, reserve: 30, minutes: 20, unread: ["avoid the jammer"] }],
  ["Survey the NORTHERN half of the map in half an hour with 4 drones at 200 feet",
    { goal: "search", area: north, minutes: 30, count: 4, alt: 61 }],
  ["Monitor the north-east quarter for an hour and a half. Keep 25 percent battery in reserve.",
    { goal: "monitor", area: [350, 0, 600, 300], minutes: 90, reserve: 25 }],
  ["map the terrain, 95% coverage, no more than twenty-five minutes", { goal: "terrain", coverage: 95, minutes: 25 }],
  ["maintain 90% coverage of the whole area for 1 hour 15 minutes with a team of five",
    { goal: "maintain", area: [100, -300, 600, 300], coverage: 90, minutes: 75, count: 5 }],
  ["keep the west half covered", { goal: "maintain", area: [100, -300, 600, 0] }],
  ["search and rescue in the centre of the survey area", { goal: "rescue", area: centre }],
  ["search the south half for missing hikers", { goal: "rescue", area: [100, -300, 350, 300] }],
  ["inspect the structure with a single drone, no lower than 50 m", { goal: "inspect", count: 1, alt: 50 }],
  ["Please could you search 90% of the map with two aircraft, returning at 25% battery?",
    { goal: "search", coverage: 90, count: 2, reserve: 25 }],
  ["send three drones to sweep the SE corner; reserve 35%", { goal: "search", area: [100, 0, 350, 300], count: 3, reserve: 35 }],
  ["return when the battery is at 30%", { reserve: 30 }],
  ["quarter of an hour, altitude 60", { minutes: 15, alt: 60 }],
  // Nothing to read.
  ["", {}],
  ["   ", {}],
  ["wibble wobble", { unread: ["wibble wobble"] }],
  ["search the lagoon", { goal: "search", unread: ["lagoon"] }],
  ["launch now", { unread: ["launch now"] }],
  // Negatives and conditions set nothing.
  ["do not survey the north half", { unread: ["do not survey the north half"] }],
  ["don’t take more than 20 minutes", { unread: ["don't take more than 20 minutes"] }],
  ["do not, under any circumstances, survey the north half", { unread: ["do not", "under any circumstances", "survey the north half"] }],
  ["avoid the jammer, the north half, then search for 20 minutes",
    { goal: "search", minutes: 20, unread: ["avoid the jammer", "the north half"] }],
  ["survey the south half but not the centre", { goal: "search", area: [100, -300, 350, 300], unread: ["not the centre"] }],
  ["if the wind drops, search the north half", { unread: ["if the wind drops", "search the north half"] }],
  ["watch out for the jammer", { unread: ["watch out for the jammer"] }],
  // Contradictions leave the setting alone.
  ["search for 15 minutes, be back within 20 minutes", { goal: "search", clashes: ["Start return by: “15 minutes” or “20 minutes”"] }],
  ["search for 20 minutes, back in 20 min", { goal: "search", minutes: 20 }],
  ["survey the north half and the south half", { goal: "search", clashes: ["Area: “north half” or “south half”"] }],
  ["search and monitor the area", { clashes: ["Objective: “monitor” or “search”"] }],
  // A number that means something else is handed back whole.
  ["search at 60 m spacing", { goal: "search", unread: ["at 60 m spacing"] }],
  ["search at 10 m/s", { goal: "search", unread: ["at 10 m/s"] }],
  ["search for at least 20 minutes", { goal: "search", unread: ["at least 20 minutes"] }],
  ["search below 60 m", { goal: "search", unread: ["below 60 m"] }],
  ["start in 20 minutes", { unread: ["start in 20 minutes"] }],
  ["launch with 80% battery", { unread: ["launch with 80% battery"] }],
  ["use at most 30% battery", { unread: ["at most 30% battery"] }],
  ["search with 30% battery used", { goal: "search", unread: ["with 30% battery used"] }],
  ["10-20 minutes with one or two drones", { unread: ["10-20 minutes with one or two drones"] }],
  ["search the north and east halves", { goal: "search", unread: ["north and east halves"] }],
  ["search the north-east half", { goal: "search", unread: ["north-east half"] }],
  // Numbers out of range are read as typed; validation refuses them below.
  ["search for -5 minutes with 99 drones at 9,000 m", { goal: "search", minutes: -5, count: 99, alt: 9000 }],
];
for (const [text, expected] of orders)
  test(`Order: ${JSON.stringify(text)}`, () => {
    const { read, kept, ...order } = readOrder(text, draft.area);
    assert.deepEqual(order, { unread: [], clashes: [], ...expected });
    assert.equal(read.length + kept.length, 7);
    assert.equal(read.length, Object.keys(expected).filter((k) => k !== "unread" && k !== "clashes").length);
  });

const propose = (text: string, p = draft) => {
  const order = readOrder(text, p.area);
  const { goal = "search", minutes = 12, reserve = 20, coverage = 90 } = order;
  const plan = objectivePlan(orderedDraft(p, order, goal), { goal, minutes, reserve, coverage }, 1);
  return { plan, notes: departures(p, order, plan) };
};

test("A typed order becomes a valid plan and says where the plan departs from it", () => {
  const before = structuredClone(draft);
  const { plan, notes } = propose("survey the north half with 4 drones, back with 30% battery within 20 minutes");
  const opts = params(compile(plan));
  assert.deepEqual([opts.survey, opts.agents, opts.battery_reserve, opts.survey_until], ["350 -300 600 300", "4", "30", "1200"]);
  // The drawn priority box, 200 to 500 m north, keeps the part inside the new area.
  assert.deepEqual(plan.priority, [350, -100, 500, 100]);
  assert.deepEqual(notes, ["The priority box was cut to the new area."]);
  assert.deepEqual(propose("monitor the north half").plan.area, north);
  assert.deepEqual(propose("inspect the structure with 3 drones at 200 m, 80% coverage").notes, [
    "You asked for 3 aircraft. This objective flies 1.",
    "You asked for 200 m. Mission Commander plans this objective at 150 m.",
    "An inspection has no coverage goal.",
  ]);
  const mixed = { ...draft, fleet: ["bolt", "ghostx", "vbat"], profile: "bolt", preset: false };
  assert.deepEqual(propose("search with 4 drones", mixed).plan.fleet, ["bolt", "ghostx", "vbat", "bolt"]);
  assert.deepEqual(before, draft);
});

test("Typed numbers out of range meet the existing plan validation", () => {
  assert.throws(() => propose("search for 3 hours"), /Check the objective, work window, coverage goal and reserve/);
  assert.throws(() => propose("search with 5% battery left"), /Check the objective, work window/);
  assert.throws(() => compile(propose("search with 99 drones").plan), /Review the highlighted numeric limits/);
});
