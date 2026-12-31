// Kestrel's autopilot in Ukraine Sim, on its real engine and map.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { gunzipSync } from "node:zlib";
import { handsFor } from "../../dashboard/live/pilot-kestrel.ts";
import { DT, Flight, Plains, TILES, drones, pad, placed, places, starts, tileName, where } from "../../dashboard/live/pilot-model.ts";
import type { Drone, PilotWasm } from "../../dashboard/live/pilot-model.ts";
import { engine, needsEngine } from "./engine.ts";

const words = (name: string) => new Uint16Array(new Uint8Array(gunzipSync(readFileSync(new URL(`../../dashboard/live/assets/plains/${name}.bin`, import.meta.url)))).buffer);
const map = new Plains(new Int16Array(words("overview").buffer));
map.engine = engine;
for (let tile = 0; tile < TILES ** 2; tile++) map.settle(tile, words("tile-" + tileName(tile)));

test("latitude and longitude lead back to the same place", () => {
  const [lat, lon] = where(places[0].x, places[0].y);
  assert.ok(Math.abs(lat - 48.739) < 0.005 && Math.abs(lon - 37.584) < 0.005, `Kramatorsk at ${lat}, ${lon}`);
  for (const [x, y] of [[0, 0], [-19000, 19000], [15000, -8000]]) assert.ok(Math.hypot(placed(...where(x, y))[0] - x, placed(...where(x, y))[1] - y) < 0.01);
});

test("every drone flies over the town to a place and lands on open ground", needsEngine, () => {
  for (const drone of Object.values(drones) as Drone[]) {
    const f = new Flight(engine as KestrelModule & PilotWasm, map, starts[0], 38);
    f.drone = drone;
    f.reset(starts[0], 38);
    const said: string[] = [],
      auto = handsFor(f, (text) => said.push(text)),
      fly = (seconds: number) => {
        const from = said.length;
        for (let t = 0; t < seconds && said.length === from && !f.outcome; t += DT) f.step(auto.input(DT) ?? { forward: 0, right: 0, turn: 0, lift: 0 });
      };
    const near = { name: "the fields", x: starts[0].x + 900, y: starts[0].y - 1200 }; // small batteries do not last long
    auto.go(near);
    fly(1500);
    assert.ok(Math.hypot(f.x - near.x, f.y - near.y) < 12, `${drone.name} is at ${f.x}, ${f.y}: ${f.outcome || auto.doing}`);
    const spot = drone.span && drone.span > 10 ? auto.fields.find((v) => v.name !== pad.name)! : near;
    assert.equal(auto.descend(spot), "");
    fly(1500);
    assert.ok(f.grounded && !f.outcome && Math.hypot(f.x - spot.x, f.y - spot.y) < 500, `${drone.name}: ${f.outcome || auto.doing}, ${f.battery}% left`);
  }
});
