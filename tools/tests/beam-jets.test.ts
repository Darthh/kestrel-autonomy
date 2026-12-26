import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { decode, models, previewPoints } from "../../dashboard/live/airframes.ts";
import { engine } from "../../dashboard/live/beam-audio.ts";
import { Flight } from "../../dashboard/live/beam-flight.ts";
import type { Input, World } from "../../dashboard/live/beam-flight.ts";
import { fastest, jets, limit, names, sound } from "../../dashboard/live/jets.ts";

/** Flat ground as wide as an area of KestrelBeam. */
const world: World = { half: [28000, 21500], ground: () => 10, parts: () => [] };
const fly = (flight: Flight, input: Partial<Input>, seconds: number) => {
  for (let t = 0; t < seconds * 60; t++) flight.step({ forward: 0, right: 0, turn: 0, lift: 0, ...input }, 1 / 60);
  return flight;
};
const near = (a: number, b: number, share: number, what: string) => assert.ok(Math.abs(a - b) < share * b, `${what}: ${a}, not ${b}`);

test("the fighter jets are KestrelBeam's alone", () => {
  for (const id of Object.keys(jets)) {
    assert.ok(!Object.hasOwn(models, id) && names[id] === jets[id].name && /^[a-z0-9]{2,20}$/.test(id), id);
    assert.equal(engine(new Flight(id, world, [0, 0], 0)), "jet");
  }
});

test("a jet reaches its real top speeds, low down and high up, and takes its time", () => {
  for (const [id, jet] of Object.entries(jets)) {
    const flight = new Flight(id, { ...world, half: [1e6, 1e6] }, [0, 0], 0); // no edge to turn at
    const before = flight.speed;
    fly(flight, { forward: 1 }, 5);
    assert.ok(flight.speed < before + 5.1 * 9.81, `${id} speeds up at 1 g at most`);
    fly(flight, { forward: 1 }, 40);
    near(flight.speed * 3.6, fastest(jet, flight.p[2]) * 3.6, 0.01, id);
    near(flight.speed * 3.6, jet.low, 0.02, `${id} low down`);
    flight.p[2] = 11500;
    fly(flight, { forward: 1 }, 60);
    near(flight.speed * 3.6, jet.high, 0.01, `${id} high up`);
    near(limit(id) * 3.6, jet.high, 1e-9, `${id} at most`);
    fly(flight, { lift: 1 }, 120);
    near(flight.p[2], jet.ceiling, 0.001, `${id} stops at its ceiling`);
  }
  near(sound(0) * 3.6, 1225, 0.002, "Mach 1 at sea level");
  near(sound(11000) * 3.6, 1062, 0.002, "Mach 1 at 11 km");
});

test("a jet turns as tightly as its load limit allows, and wider when it is slow", () => {
  for (const [id, jet] of Object.entries(jets)) {
    const flight = fly(new Flight(id, world, [0, 0], 0), { forward: 1 }, 20);
    fly(flight, { forward: 1, right: 1 }, 3);
    const yaw = flight.yaw, { speed } = flight;
    fly(flight, { forward: 1, right: 1 }, 1);
    near(((flight.yaw - yaw) * speed) / 9.81, Math.sqrt(jet.g ** 2 - 1), 0.05, `${id} in g`);
    const slow = fly(new Flight(id, world, [0, 0], 0), { forward: -1 }, 40);
    fly(slow, { right: 1 }, 3);
    assert.ok(1 / Math.cos(slow.roll) < 1.6 && slow.speed * 3.6 < jet.slow * 1.05, id);
  }
});

test("the fastest aircraft come round before they leave the map, at any height", () => {
  for (const id of ["xbat", "rq4b", ...Object.keys(jets)])
    for (const height of [200, 12000])
      for (const yaw of [0, 0.8, 2.1, 2.6, 4.9]) {
        const flight = new Flight(id, world, [0, 0], yaw);
        flight.p[2] = height;
        let out = -Infinity;
        for (let k = 0; k < 240; k++) {
          fly(flight, { forward: 1, right: k % 90 < 20 ? 0.3 : 0 }, 1);
          out = Math.max(out, Math.abs(flight.p[0]) - world.half[0], Math.abs(flight.p[1]) - world.half[1]);
        }
        assert.ok(!flight.crashed && out < 100, `${id} at ${height} m went ${out} m beyond the edge`);
      }
});

test("every jet has a detailed model with a see-through canopy, at its true size", () => {
  for (const [id, { size }] of Object.entries(jets)) {
    const at = new URL(`../../dashboard/live/assets/aircraft/${id}.glb`, import.meta.url);
    assert.ok(existsSync(at), id);
    const bytes = readFileSync(at);
    assert.ok(bytes.length < 5e6, `${id} is ${bytes.length} bytes`);
    const parts = decode(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength));
    assert.deepEqual(parts.map((p) => p.name), ["Body", "Glass"], id); // the glass is drawn last
    assert.ok(parts[0].indices.length > 150000 && parts.every((p) => p.vertices.every(Number.isFinite)), id);
    const points = previewPoints(parts),
      span = [0, 1, 2].map((k) => {
        let [low, high] = [Infinity, -Infinity];
        for (let i = k; i < points.length; i += 3) [low, high] = [Math.min(low, points[i]), Math.max(high, points[i])];
        return [low, high];
      });
    const [long, , wide] = span.map(([low, high]) => high - low);
    assert.ok(Math.abs(span[2][0] + span[2][1]) < 0.02 * wide, `${id} is as wide to the left as to the right`);
    assert.ok(long > 3 && long < 4.5 && size > 15 && size < 20, id);
  }
});
