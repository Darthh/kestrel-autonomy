import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { gunzipSync } from "node:zlib";
import { launcher } from "../../dashboard/live/buk.ts";
import { Flight, HALF, Plains, drones, inView, pad, places, tileName, tilesAt } from "../../dashboard/live/pilot-model.ts";
import type { PilotWasm } from "../../dashboard/live/pilot-model.ts";
import { DELAY, RADIUS, fronts, held } from "../../dashboard/live/pilot-strike.ts";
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
  const map = new Plains(new Int16Array(words("overview").buffer));
  map.engine = engine;
  const flight = new Flight(engine as KestrelModule & PilotWasm, map),
    spots = new Set<string>();
  for (let i = 0; i < 30; i++) {
    const draws = [(Math.floor(i / 6) + 0.5) / 5, ((i % 6) + 0.5) / 6, 0];
    flight.seek(true, () => draws.shift()!);
    const { area, x, y } = flight.strike!;
    spots.add([area.name, x, y].join());
    for (const tile of tilesAt(x, y, 50)) if (!map.settled.has(tile)) map.settle(tile, words("tile-" + tileName(tile)));
    assert.ok(held(x, y), `${area.name} ${x}, ${y}`);
    assert.ok(Math.hypot(x - area.x, y - area.y) <= RADIUS);
    assert.notEqual(map.land(x, y), 80);
    for (const [dx, dy] of [[0, 0], [5, 0], [-5, 0], [0, 5], [0, -5]]) assert.equal(map.collision(x + dx, y + dy, map.ground(x + dx, y + dy) + 2), "", `${area.name} ${x}, ${y}`);
  }
  assert.equal(spots.size, 30);
});

test("The page follows the strike: search, look closer, mark, a hit after 30 seconds, and home", needsEngine, () => {
  const f = new Flight(engine as KestrelModule & PilotWasm, { ground: () => 0, land: () => 40, collision: () => "" }, pad),
    hover = { forward: 0, right: 0, lift: 0, turn: 0 };
  f.drone = drones.vbat;
  f.seek(true, () => 0);
  f.reset();
  const strike = f.strike!;
  assert.deepEqual([strike.phase, strike.task.text, strike.left, f.outcome, strike.note], ["search", "Fly to the search area", Infinity, "", ""]);
  [f.x, f.y] = [strike.area.x, strike.area.y];
  f.step(hover);
  assert.ok(strike.arrived && strike.task.text === "Find the Buk" && strike.task.range < 1 && strike.until > f.time);
  strike.mark(null, 0);
  strike.mark({ x: strike.x + 61, y: strike.y }, 40);
  assert.deepEqual([strike.phase, strike.misses], ["search", [[strike.x + 61, strike.y]]]);
  strike.mark(strike, 13);
  assert.equal(strike.phase, "search", "too small in the picture to be told from a truck");
  strike.mark({ x: strike.x, y: strike.y - 59 }, 14);
  assert.deepEqual([strike.phase, strike.left, strike.tracking], ["inbound", DELAY, true]);
  strike.tracking = false;
  assert.equal(strike.tracking, false);
  f.time += 29.9;
  f.step(hover);
  assert.equal(strike.phase, "inbound");
  f.time += 0.2;
  f.step(hover);
  assert.equal(strike.phase, "home");
  assert.equal(strike.task.text, "Return to " + pad.name);
  [f.x, f.y] = [pad.x + 255, pad.y];
  f.step(hover);
  assert.ok(Math.abs(strike.task.range - 255) < 1 && f.outcome === "", "the engine and the page mean the same pad");
  f.x = pad.x + 245;
  f.step(hover);
  assert.equal(f.outcome, "Back at base");
  f.seek(false);
  assert.equal(f.strike, undefined);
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
  // Measure along the raised rack. Its tail guards extend slightly past the missiles.
  let back = Infinity, front = -Infinity;
  const tips = new Set<number>();
  for (let i = bare * 10; i < data.length; i += 10) {
    const along = data[i] * Math.cos(Math.PI / 6) + data[i + 1] * Math.sin(Math.PI / 6);
    back = Math.min(back, along);
    front = Math.max(front, along);
    if (data[i + 1] > 5.7) tips.add(Math.round(data[i + 2] * 10));
  }
  assert.ok(Math.abs(front - back - 5.55) < 0.15);
  assert.deepEqual([...tips].sort((a, b) => a - b), [-12, -4, 4, 12]);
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
