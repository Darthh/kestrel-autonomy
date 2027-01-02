// Monte Carlo in 3D: where the drones are between two samples, and how they lie.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { proxy } from "../../dashboard/live/airframes.ts";
import { choices, edges, hull, lie, smooth, spot } from "../../dashboard/live/runs-model.ts";
import type { Track } from "../../dashboard/live/runs-model.ts";

const read = (name: string) => readFileSync(new URL("../../dashboard/" + name, import.meta.url), "utf8");
/** Twenty seconds of flight, a sample a second, from metres north, east and up at a time. */
const track = (at: (t: number) => number[], more: Partial<Track> = {}): Track => {
  const list = Array.from({ length: 21 }, (_, t) => at(t));
  return { seed: 1, passed: true, n: list.map(([n]) => 10 * n), e: list.map(([, e]) => 10 * e), u: list.map(([, , u]) => 10 * u), yaw: list.map(() => 0), ...more };
};

test("the results page and the 3D view have every element that their scripts ask for", () => {
  const [page, view] = [read("monte-carlo.html"), read("live/runs.html")];
  for (const [, id] of read("app.ts").matchAll(/\$(?:<\w+>)?\("#([\w-]+)"\)/g)) assert.ok(page.includes(`id="${id}"`), id);
  for (const [, id] of read("live/runs.ts").matchAll(/\$(?:<\w+>)?\("([\w-]+)"\)/g)) assert.ok(view.includes(`id="${id}"`), id);
});

test("a flight runs smoothly through its samples and stops at both ends", () => {
  const list = [0, 10, 30, 30];
  assert.deepEqual([0, 1, 2, 3].map((t) => smooth(list, t)), list);
  assert.deepEqual([smooth(list, -5), smooth(list, 99)], [0, 30]);
  assert.ok(Math.abs(smooth([0, 10, 20, 30], 1.3) - 13) < 1e-9);
  assert.deepEqual(spot(track((t) => [3 * t, -t, 40]), 4), [12, -4, 40]);
});

test("rotors lean forward into the air, a wing banks into its turn, and a tail-sitter stands until it flies on its wing", () => {
  const still = lie(track(() => [0, 0, 40]), 10, "multirotor");
  assert.ok(Math.abs(still.pitch) < 1e-9 && Math.abs(still.roll) < 1e-9 && still.speed < 1e-9);
  const north = lie(track((t) => [10 * t, 0, 40]), 10, "multirotor");
  assert.ok(north.pitch < -0.1 && north.pitch > -0.3 && Math.abs(north.roll) < 1e-9 && Math.abs(north.speed - 10) < 0.01);
  assert.ok(lie(track((t) => [0, 10 * t, 40]), 10, "multirotor").roll > 0.1, "east of a drone that points north is its right");
  const round = (wing: number) => track((t) => [100 * Math.sin(0.2 * t), 100 * (1 - Math.cos(0.2 * t)), 40], { wing: Array(21).fill(wing) }), // 20 m/s, turning right
    banked = lie(round(1), 10, "vtol");
  assert.ok(banked.roll > 0.25 && banked.roll < 0.6);
  assert.ok(Math.abs(Math.atan2(Math.sin(banked.yaw - 2), Math.cos(banked.yaw - 2))) < 0.05, "it points where it flies");
  assert.ok(Math.abs(lie(track(() => [0, 0, 40], { wing: Array(21).fill(0) }), 10, "tailsitter").pitch - Math.PI / 2) < 0.01);
  assert.ok(Math.abs(lie(round(1), 10, "tailsitter").pitch) < 0.1);
});

test("each kind of scenario gets drones that fly the same way", () => {
  assert.deepEqual(choices({ airframe: "tailsitter", rotors: 4 }), ["vbat", "xbat", "omen", "roadrunner"]);
  assert.equal(choices({ airframe: "multirotor", rotors: 6 })[0], "vampire");
  for (const airframe of ["multirotor", "vtol"] as const) {
    const list = choices({ airframe, rotors: 4 });
    assert.ok(list.length > 3 && new Set(list).size === list.length && list.every((id) => proxy[id] === airframe));
  }
});

test("a scenario's buildings are read as the engine reads them, and its ship is where the flights land", () => {
  const box = edges("0 80 4 0 -45 120 -45 120 -12 0 -12   0 20 3 0 0 10 0 0 10");
  assert.equal(box.length, 12 + 9);
  assert.deepEqual(box[0], [0, -45, 0, 120, -45, 0]);
  assert.deepEqual(edges(""), []);
  const middle = (points: number[][]) => [0, 1].map((k) => Math.round((points[0][k] + points[1][k]) / 2));
  assert.deepEqual(middle(hull([5, 90, 0], 594)), [0, 2970 - 12]); // ship_precision's seed 1 lands 2970 m east
  assert.deepEqual(middle(hull([5, 0, 1], 180)), [12, Math.round(1800 / Math.PI)], "half a circle to the right");
});
