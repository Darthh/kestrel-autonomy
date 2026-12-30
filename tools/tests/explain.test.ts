import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { Engine, Recorder, explain } from "../../dashboard/live/recorder.ts";
import type { Layers } from "../../dashboard/live/recorder.ts";
import type { FieldSite, Ground } from "../../dashboard/live/geography.ts";
import type { Plan } from "../../dashboard/live/missions.ts";

const wasm = new URL("../../build-wasm/kestrel_live.js", import.meta.url);

test("a return home is explained against the scenario's own limits", () => {
  const state = {
    lanes: [[0, -1], [1, 3]] as [number, number][],
    layers: { fence: 1200, limits: { nav_sigma_max: 25, battery_reserve: 12 } } as Layers,
  };
  const nav = explain([80, 0, "rth", "nav_degraded: horizontal sigma 26.1 m"], state);
  assert.equal(nav.level, "Warning");
  assert.equal(nav.title, "Returning: navigation degraded");
  assert.match(nav.why, /25 m limit/);
  assert.match(nav.why, /horizontal sigma 26\.1 m/);
  assert.match(nav.why, /1 lanes unfinished/);
  assert.match(explain([90, 1, "rth", "battery_low: 20% left, return needs 9%"], state).why, /12 % reserve/);
  // An unknown reason still reads as a return, with the engine's words.
  assert.match(explain([95, 1, "rth", "something_new: detail"], state).why, /something new/);
  assert.equal(explain([5, 2, "gps_spoof_detected", "cusum 12.0"], state).level, "Critical");
  assert.match(explain([5, 2, "gps_unchecked", "spoofing could move the position 75.1 m unnoticed"], state).why, /75\.1 m unnoticed/);
});

test("each traffic alert level has its own label and passes on the guidance", () => {
  const detail = "intruder: well clear lost in 55 s. To keep well clear; heading 14 to 145";
  const seen = ["preventive", "corrective", "warning", "clear"].map((k) => explain([60, 0, "alert_" + k, detail], { lanes: [], layers: {} as Layers }));
  assert.deepEqual(seen.map((e) => e.level), ["Advisory", "Warning", "Critical", "Resolved"]);
  assert.match(seen[2].why, /heading 14 to 145/);
});

test(
  "the recorder keeps the engine's behavior tree whenever the active path changes",
  { skip: !existsSync(wasm) },
  async () => {
    const engine = new Engine(await createRequire(import.meta.url)("../../build-wasm/kestrel_live.js")());
    const cfg = readFileSync(new URL("../../scenarios/swarm_search.cfg", import.meta.url), "utf8");
    const layers = engine.start(cfg, 1);
    const site: Ground = { baseHeight: 0, ground: () => 0 };
    const rec = new Recorder({ count: layers.agents, area: [0, 0, 1, 1] } as Plan, layers, site as FieldSite);
    rec.push({ ...engine.state(), layers }, (i) => engine.tree(i));
    while (rec.frames.at(-1)!.t < 90) {
      engine.advance(0.5);
      rec.push({ ...engine.state(), layers }, (i) => engine.tree(i));
    }
    const snapshots = rec.trees[0];
    assert.ok(snapshots.length >= 2, "takeoff, then the survey");
    // The page shows a tree for every aircraft from the first frame on.
    assert.ok(rec.trees.every(([first]) => first.k === 0 && first.tree.name === "Root"));
    const now = rec.treeAt(0, rec.frames.length - 1)!.tree;
    assert.equal(now.name, "Root");
    const mission = now.children!.find((c) => c.name === "Mission")!;
    assert.equal(mission.status, "running");
    assert.equal(mission.children!.find((c) => c.name === "Takeoff")!.status, "success");
    assert.equal(engine.tree(99), null);
  }
);
