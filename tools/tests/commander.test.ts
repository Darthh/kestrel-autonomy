import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { existsSync } from "node:fs";
import { objectives, objectivePlan, goalStatus } from "../../dashboard/live/commander.ts";
import { template, config, validate, replaySpec, version, params, estimate } from "../../dashboard/live/missions.ts";
import { Engine } from "../../dashboard/live/recorder.ts";
import type { Goal } from "../../dashboard/live/commander.ts";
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
