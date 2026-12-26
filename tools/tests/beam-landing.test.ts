import assert from "node:assert/strict";
import test from "node:test";
import { Flight } from "../../dashboard/live/beam-flight.ts";
import type { Input, World } from "../../dashboard/live/beam-flight.ts";
import { names } from "../../dashboard/live/jets.ts";

const level: World = { half: [30000, 30000], ground: () => 10, parts: () => [] };
const still: Input = { forward: 0, right: 0, turn: 0, lift: 0 };
const fly = (flight: Flight, input: Partial<Input>, seconds: number, until = () => false) => {
  for (let t = 0; t < seconds * 120 && !until(); t++) flight.step({ ...still, ...input }, 1 / 120);
  return flight;
};
/** Come down with the engine at idle, as the page tells one to. */
const land = (id: string, world: World) => {
  const flight = new Flight(id, world, [0, 0], 0);
  const forward = flight.hovers ? 0 : -1;
  fly(flight, { forward }, 40);
  return fly(flight, { forward, lift: -1 }, 120, () => flight.landed || flight.crashed);
};

test("every aircraft lands on level ground, rolls to a stop and takes off again", () => {
  for (const id of Object.keys(names)) {
    const flight = land(id, level);
    assert.ok(flight.landed && !flight.crashed, `${id}: ${flight.why}`);
    assert.ok(flight.hovers || flight.gear, id);
    const [, touched] = flight.p;
    fly(flight, { forward: flight.hovers ? 0 : -1 }, 30);
    assert.ok(flight.speed < 0.1 && flight.p[1] - touched < 1300 && Math.abs(flight.p[2] - flight.legs - 10) < 0.01, `${id} rolls ${flight.p[1] - touched} m`);
    fly(flight, flight.hovers ? { lift: 1 } : { forward: 1 }, 12);
    fly(flight, { forward: 1, lift: 1 }, 5);
    assert.ok(!flight.landed && !flight.crashed && flight.height > 5, `${id} takes off again`);
  }
});

test("a jet that dives in fast, or lands on a slope, on water or against a wall, blows up and says why", () => {
  const dive = new Flight("f16", level, [0, 0], 0);
  fly(dive, { forward: 1 }, 8);
  fly(dive, { forward: 0.1, lift: -1 }, 20, () => dive.crashed);
  assert.ok(dive.crashed && dive.burns, "it keeps no gear at 900 km/h");
  assert.match(dive.why, /fast|hard/);
  const { p } = dive;
  fly(dive, { lift: 1 }, 1);
  assert.ok(dive.since > 0.99 && dive.p === p);
  assert.match(land("f16", { ...level, ground: (_, y) => 10 + 0.15 * Math.max(0, y) }).why, /uneven|hard/);
  const sea = land("f16", { ...level, water: () => true });
  assert.ok(sea.crashed && !sea.burns && /water/.test(sea.why));
  const wall = land("f16", level),
    [, from] = wall.p;
  wall.world = { ...level, parts: (_, y) => (y > from + 20 ? [[0, 40]] : []) };
  assert.match(fly(wall, {}, 5).why, /building/);
});

test("the end of a deck lets a fast jet fly and a slow one fall", () => {
  for (const [forward, why] of [[1, ""], [0.4, "Rolled over the edge"]] as const) {
    const jet = land("fa18e", level);
    fly(jet, { forward: -1 }, 40);
    const [, from] = jet.p;
    jet.world = { ...level, ground: () => 0, parts: (_, y) => (y < from + 700 ? [[0, 10]] : []) };
    fly(jet, { forward }, forward === 1 ? 12 : 1);
    fly(jet, {}, 90, () => jet.crashed || !jet.landed);
    assert.equal(jet.why, why);
  }
});
