import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { gunzipSync } from "node:zlib";
import { launcher } from "../../dashboard/live/buk.ts";
import { HALF, Plains, drones, inView, pad, places, tileName, tilesAt } from "../../dashboard/live/pilot-model.ts";
import type { Flight } from "../../dashboard/live/pilot-model.ts";
import { DELAY, RADIUS, Strike, areas, fronts, held } from "../../dashboard/live/pilot-strike.ts";
import { engine, needsEngine } from "./engine.ts";

const words = (name: string) => new Uint16Array(new Uint8Array(gunzipSync(readFileSync(new URL(`../../dashboard/live/assets/plains/${name}.bin`, import.meta.url)))).buffer);

test("The front runs across the map, with Kramatorsk on one side and Bakhmut on the other", () => {
  const at = (name: string) => places.find((p) => p.name === name)!;
  for (const [name, side] of [["Kramatorsk", false], ["Bakhmut", true], ["Krasna Hora", true]] as const) assert.equal(held(at(name).x, at(name).y), side, name);
  assert.equal(held(pad.x, pad.y), false);
  const [line] = fronts;
  assert.ok(line[0][1] > HALF - 200 && line.at(-1)![1] < -HALF, "from edge to edge");
});

test("Every launcher stands behind the front, inside its circle, on open dry ground", needsEngine, () => {
  const spots = areas.flatMap((area) => area.spots.map((spot) => ({ area, spot })));
  assert.equal(spots.length, 30);
  const map = new Plains(new Int16Array(words("overview").buffer));
  map.engine = engine;
  for (const tile of new Set(spots.flatMap(({ spot: [x, y] }) => tilesAt(x, y, 50)))) map.settle(tile, words("tile-" + tileName(tile)));
  for (const { area, spot: [x, y] } of spots) {
    assert.ok(held(x, y), `${area.name} ${x}, ${y}`);
    assert.ok(Math.hypot(x - area.x, y - area.y) <= RADIUS);
    assert.notEqual(map.land(x, y), 80);
    for (const [dx, dy] of [[0, 0], [5, 0], [-5, 0], [0, 5], [0, -5]]) assert.equal(map.collision(x + dx, y + dy, map.ground(x + dx, y + dy) + 2), "", `${area.name} ${x}, ${y}`);
  }
});

test("The strike: search, look closer, mark, a hit after 30 seconds, and home", () => {
  const strike = new Strike(() => 0),
    f = { x: pad.x, y: pad.y, yaw: 0, time: 0, outcome: "", drone: drones.vbat } as unknown as Flight;
  const step = (seconds = 0) => {
    f.time += seconds;
    strike.step(f);
  };
  step();
  assert.deepEqual([strike.phase, strike.task(f).text, f.outcome], ["search", "Fly to the search area", ""]);
  [f.x, f.y] = [strike.area.x, strike.area.y];
  step(600);
  assert.equal(strike.task(f).text, "Find the Buk");
  strike.mark(f, null, 0);
  strike.mark(f, { x: strike.x + 61, y: strike.y }, 40);
  assert.deepEqual([strike.phase, strike.misses.length], ["search", 1]);
  strike.mark(f, strike, 13);
  assert.equal(strike.phase, "search", "too small in the picture to be told from a truck");
  strike.mark(f, { x: strike.x, y: strike.y - 59 }, 14);
  assert.deepEqual([strike.phase, strike.left(f), DELAY], ["inbound", 30, 30]);
  step(29.9);
  assert.equal(strike.phase, "inbound");
  step(0.2);
  assert.equal(strike.phase, "home");
  [f.x, f.y] = [pad.x + 251, pad.y];
  step(600);
  assert.equal(f.outcome, "");
  f.x = pad.x + 249;
  step();
  assert.equal(f.outcome, "Back at base");
});

test("The Buk keeps its published size, and its missiles come last so that the wreck can go without them", () => {
  const { data, hull, bare } = launcher(),
    range = (axis: number, from = 0, to = data.length / 10) => {
      let [low, high] = [Infinity, -Infinity];
      for (let i = from; i < to; i++) [low, high] = [Math.min(low, data[10 * i + axis]), Math.max(high, data[10 * i + axis])];
      return high - low;
    };
  assert.ok(data.every(Number.isFinite));
  assert.ok(0 < hull && hull < bare && 10 * bare < data.length && data.length % 30 === 0);
  assert.ok(Math.abs(range(0, 0, hull) - 9) < 0.5 && Math.abs(range(2, 0, hull) - 3.25) < 0.2);
  assert.ok(Math.abs(range(0, bare) - 5.6) < 0.6, "a missile's length, raised by 20 degrees");
});

test("Grass is planted wherever the camera can see the ground near it, and in no more than half of the square when it looks ahead", () => {
  const reach = 1;
  for (const pitch of [0.2, -0.1, -0.4, -0.8, -1.4])
    for (let yaw = -3; yaw <= 3.2; yaw += 0.3) {
      const [s, c, st, ct] = [Math.sin(yaw), Math.cos(yaw), Math.sin(pitch), Math.cos(pitch)],
        axes = [c, -s, 0, -s * st, -c * st, ct, s * ct, c * ct, st],
        [wide, tall] = [0.9, 1.5],
        [west, east, south, north] = inView(axes, wide, tall);
      for (let a = -1; a <= 1; a += 0.25)
        for (let b = -1; b <= 1; b += 0.25) {
          const [x, y, z] = [0, 1, 2].map((i) => axes[6 + i] + (a * axes[i]) / wide + (b * axes[3 + i]) / tall);
          if (z >= 0) continue;
          const flat = Math.hypot(x, y) || 1;
          for (const r of [0, 0.5, reach]) {
            const [u, v] = [(x / flat) * r, (y / flat) * r];
            assert.ok(u >= west - 1e-9 && u <= east + 1e-9 && v >= south - 1e-9 && v <= north + 1e-9, `${pitch} ${yaw} ${a} ${b}`);
          }
        }
      if (pitch > -0.2) assert.ok((east - west) * (north - south) < 2.4);
    }
});
