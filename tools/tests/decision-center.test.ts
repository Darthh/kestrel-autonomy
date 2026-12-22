import test from "node:test";
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { createRequire } from "node:module";
import { assess, choices, newPolicy } from "../../dashboard/live/decision-policy.ts";
import { forecast } from "../../dashboard/live/decision-forecast.ts";
import { template, replaySpec, config, version } from "../../dashboard/live/missions.ts";
import { Engine, Recorder } from "../../dashboard/live/recorder.ts";
import type { Frame, Layers, StateSample } from "../../dashboard/live/recorder.ts";
import type { FieldSite } from "../../dashboard/live/geography.ts";
import type { ReplayCommand, ReplayData } from "../../dashboard/live/missions.ts";

const aircraft = (id: number, margin: number) => ({
  id, lost: false, alive: true, behavior: "Root > Mission > Survey", outcome: "flying",
  finishMargin: margin, returnMargin: 50,
});
const frame = {
  reports: [aircraft(0, 45), aircraft(1, 10), aircraft(2, 5)],
  lanes: [[0, -1], [1, -1], [2, -1]],
} as unknown as Pick<Frame, "reports" | "lanes">;
test("Require an eligible pilot, a live link and an unclaimed backup for automatic recall", () => {
  const p = newPolicy();
  assert.equal(assess(frame, p)!.id, 2);
  assert.equal(assess(frame, p)!.automatic, false);
  p.mode = "supervised";
  assert.equal(assess(frame, p)!.automatic, false);
  p.declined.add(2);
  assert.equal(assess(frame, p)!.id, 1);
  p.mode = "autonomous";
  assert.equal(assess(frame, p)!.automatic, true);
  const lost = structuredClone(frame);
  lost.reports[0].lost = true;
  assert.equal(assess(lost, p)!.automatic, false);
  lost.reports[1].behavior = "Root > FlyHome";
  assert.equal(assess(lost, p), null);
  assert.deepEqual(choices(lost).map(a => a.id), [2]);
  p.sent.add(0);
  assert.equal(assess(frame, p)!.automatic, false);
  p.sent.add(1);
  assert.equal(assess(frame, p), null);
});

const presets = { sandbox: { title: "sandbox", text: "agents=3\nsurvey=100 -300 600 300\ncomm_drop=0.2\ncomm_range=1500\n" } };
const plan = template("sandbox", presets);
test("Limit shared recalls to valid aircraft and preserve action and lane history", () => {
  const check = (row: unknown[]) => replaySpec({ version, plan, commands: [row] } as unknown as ReplayData);
  for (const row of [[1,"recall",3], [1,"recall",-1], [1,"recall",1,2], [1,"recall",0.5]])
    assert.throws(() => check(row));
  assert.deepEqual(check([1,"recall",2]).commands, [[1,"recall",2]]);
  const rec = new Recorder(plan, { agents: 3 } as Layers, { ground: () => 0, baseHeight: 0 } as unknown as FieldSite);
  const state = (owner: number) => ({
    t: rec.frames.length, events: [], lanes: [[owner, -1]],
    agents: frame.reports.map(a => ({ ...a, link: true, e: [0,0], velocity: [0,0], alt: 40 })),
  }) as unknown as StateSample;
  rec.push(state(2));
  rec.action(0, "recall", [2]);
  rec.push(state(-1));
  rec.push(state(1));
  assert.deepEqual(rec.events.map(e => e.kind), ["decision", "handoff"]);
});

test("Compare two isolated WASM flights at the same command and weather history",
  { skip: !existsSync(new URL("../../build-wasm/kestrel_live.js", import.meta.url)) }, async () => {
    const engine = new Engine(await createRequire(import.meta.url)("../../build-wasm/kestrel_live.js")());
    const site = { ground: () => 0, baseHeight: 0 } as unknown as FieldSite;
    const cfg = config(plan, presets, [], site);
    const [keep, recall] = forecast(engine, site, { plan, cfg, commands: [[20, "wind", 10, 235]] as ReplayCommand[], frame: 96, id: 2 });
    assert.equal(recall.outcome, "rth:operator");
    assert.notEqual(keep.outcome, recall.outcome);
    assert.ok(recall.energy > keep.energy);
    assert.ok(recall.coverage > 0 && keep.coverage > 0);
    assert.ok(engine.read("export").includes("agent_returns"));
  });
