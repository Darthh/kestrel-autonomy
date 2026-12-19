import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import {
  Exploration,
  W,
  H,
  D,
  SLICE,
  CELL,
  beams,
  point,
  index,
  scan,
  integrate,
  frontiers,
  sliceStats,
  exportCloud,
} from "../../dashboard/live/exploration.mjs";

test("the scanner stops at the first surface, including structure away from flight height", () => {
  const truth = new Uint8Array(W * H * D);
  for (let z = 1; z < D; z++) for (let y = 0; y < H; y++) truth[index(10, y, z)] = 1;
  const pose = point(index(7, 8));
  const ranges = scan(truth, pose);
  assert.equal(ranges.length, 864);
  assert.ok(Math.abs(ranges[0] - 2.5 / beams[0][0]) < 1e-5);
  assert.equal(ranges[48], -1);
  const map = { grid: new Int32Array(truth.length), cloud: new Map() };
  integrate(map, { pose, ranges });
  assert.ok(map.grid[index(9, 8)] < 0);
  assert.ok(map.grid[index(10, 8)] > 0);
  assert.ok(map.grid[index(10, 8, SLICE + 2)] > 0);
  assert.equal(map.grid[index(11, 8)], 0);
  for (const [x] of map.cloud.values()) assert.ok(Math.abs(x - 10) < 1e-5);
});

test("frontiers only adjoin unknown space, without wrapping at the map edge", () => {
  const grid = new Int32Array(W * H * D).fill(-1);
  grid[index(0, 4)] = 0;
  assert.deepEqual(frontiers(grid), [index(0, 3), index(1, 4), index(0, 5)]);
  grid[index(1, 4)] = 4;
  assert.ok(!frontiers(grid).includes(index(1, 4)));
});

test("reference scoring excludes unknown voxels and follows the selected height", () => {
  const estimate = new Int32Array(W * H * D);
  const reference = new Uint8Array(W * H * D);
  estimate[index(2, 2, 7)] = 4;
  estimate[index(2, 3, 7)] = -1;
  assert.equal(sliceStats(estimate, 7, reference).agreement, 50);
  assert.equal(sliceStats(estimate, 7, reference).unknown, W * H - 2);
  assert.equal(sliceStats(estimate, SLICE, reference).agreement, null);
});

test("the shared map adds each drone’s evidence, while the local maps remain distinct", () => {
  const sim = new Exploration();
  for (let k = 0; k < 15; k++) sim.step();
  const [a, b] = sim.agents;
  assert.notDeepEqual(a.map.grid, b.map.grid);
  assert.ok(a.map.grid.some((v, i) => v !== 0 && b.map.grid[i] === 0));
  assert.ok(sim.grid.every((v, i) => v === a.map.grid[i] + b.map.grid[i]));
  assert.notDeepEqual(a.route.at(-1), b.route.at(-1));
  const ply = exportCloud([[1, b]])
    .trim()
    .split("\n");
  assert.equal(ply[3], "element vertex " + b.map.cloud.size);
  assert.equal(ply.length, 9 + b.map.cloud.size);
  assert.ok(ply.slice(9).every((row) => row.endsWith(" 2")));
  const [x, y, z] = b.map.cloud.values().next().value;
  assert.equal(ply[9], [x, y, z - 1].map((v) => (v * CELL).toFixed(4)).join(" ") + " 2");
});

test("contact is a terminal simulation stop, independent of route planning", () => {
  const sim = new Exploration();
  const next = sim.agents[1].route[0];
  sim.truth[next] = 1;
  sim.replan();
  assert.equal(sim.agents[1].route[0], next);
  sim.step();
  assert.equal(sim.phase, "Blocked");
  assert.equal(sim.stops, 1);
  assert.ok(sim.agents.every((a) => a.history.length === 1));
  sim.step();
  assert.equal(sim.ticks, 1);
});

for (const layout of ["racks", "rooms"]) {
  for (const count of [1, 2, 3]) {
    test(`${layout} with ${count} drone(s) explores free space and returns`, () => {
      const sim = new Exploration({ layout, count });
      assert.ok(sliceStats(sim.grid).percent < 50);
      while (!sim.done) {
        for (const a of sim.agents) assert.ok(a.route.every((i) => sim.grid[i] < 0));
        sim.step();
        assert.equal(new Set(sim.agents.map((a) => String(a.real))).size, count);
      }
      assert.equal(sim.stops, 0);
      assert.equal(sim.phase, "Docked");
      assert.ok(sliceStats(sim.grid).percent > 95);
      assert.ok(sliceStats(sim.grid, SLICE, sim.truth).agreement > 95);
      for (const a of sim.agents) {
        assert.deepEqual(a.real, point(a.home));
        assert.ok(a.loops.length > 0);
        for (const loop of a.loops) {
          assert.ok(loop.correction > 0);
          assert.deepEqual(a.history[loop.from].pose, a.history[loop.to].pose);
        }
      }
    });
  }
}

test("loop closure reduces end-of-run drift in the paired distribution hall trial", () => {
  function run(closeLoops) {
    const sim = new Exploration({ closeLoops });
    while (!sim.done) sim.step();
    const a = sim.agents[0];
    assert.equal(sim.phase, "Docked");
    assert.equal(a.loops.length > 0, closeLoops);
    return Math.hypot(a.pose[0] - a.real[0], a.pose[1] - a.real[1]);
  }
  assert.ok(run(true) < run(false));
});

test("Studio and the offline cache expose the complete exploration lab", () => {
  const live = new URL("../../dashboard/live/", import.meta.url);
  const source = (file) => readFileSync(new URL(file, live), "utf8");
  assert.match(source("studio.js"), /href="exploration.html"/);
  const manifest = source("offline.js");
  for (const file of [
    "exploration.html",
    "exploration.css",
    "exploration.js",
    "exploration.mjs",
    "exploration-view.js",
  ]) {
    assert.ok(source(file).length);
    assert.ok(manifest.includes(JSON.stringify(file)));
  }
});
