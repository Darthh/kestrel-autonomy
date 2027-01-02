import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { models, specs } from "../../dashboard/live/airframes.ts";
import { Area } from "../../dashboard/live/beam-area.ts";
import type { AreaMeta } from "../../dashboard/live/beam-area.ts";
import { CITIES, COMPANIES, LANDMARKS, TOWNS, project } from "../../dashboard/live/beam-labels.ts";
import { engine, power, surf, trafficSound } from "../../dashboard/live/beam-audio.ts";
import { Chase, Flight, JETS, burning, opening } from "../../dashboard/live/beam-flight.ts";
import type { Input, World } from "../../dashboard/live/beam-flight.ts";
import { cross, dot } from "../../dashboard/live/beam-model.ts";
import { jets } from "../../dashboard/live/jets.ts";

const still: Input = { forward: 0, right: 0, turn: 0, lift: 0 };
/** Flat ground at 10 m with one tower, 40 m square and 100 m tall, 300 m north of the middle. */
const world: World = {
  half: [4000, 4000],
  ground: () => 10,
  parts: (x, y) => (Math.abs(x) < 20 && Math.abs(y - 300) < 20 ? [[8, 110]] : []),
};
const fly = (flight: Flight, input: Partial<Input>, seconds: number) => {
  for (let t = 0; t < seconds * 120; t++) flight.step({ ...still, ...input }, 1 / 120);
  return flight;
};

test("every aircraft in the hangar flies, keeps to its top speed and stays inside the city", () => {
  const county: World = { ...world, half: [21500, 28000] };
  for (const id of Object.keys(models)) {
    const flight = new Flight(id, county, [13000, 500], 1);
    const top = parseFloat(specs[id][1].replace(/[~,]/g, "")) / 3.6;
    assert.ok(flight.size > 0.2 && flight.size < 45 && flight.top === top && flight.slow < top, id);
    fly(flight, { forward: 1 }, 25);
    assert.ok(!flight.crashed && Math.abs(flight.speed - top) < top * 0.03, `${id} flies at ${flight.speed} m/s, not ${top}`);
    let furthest = 0;
    for (let k = 0; k < 90; k++) {
      fly(flight, { forward: 1 }, 1);
      furthest = Math.max(furthest, Math.abs(flight.p[0]));
    }
    assert.ok(!flight.crashed && furthest < county.half[0] + 100, `${id} went ${furthest} m out`);
  }
});

test("a battery or tank lasts for its published range, and an empty one brings the aircraft down", () => {
  const drone = fly(new Flight("mavic3", world, [0, -1000], 0), {}, 12 * 60);
  assert.ok(Math.abs(drone.fuel - 0.5) < 0.01, `30 km at 75 km/h take 24 minutes, and ${drone.fuel} is left after 12`);
  fly(drone, {}, 13 * 60);
  assert.ok(drone.fuel === 0 && drone.landed && !drone.crashed);
  const { aloft } = drone;
  fly(drone, { lift: 1 }, 5);
  assert.ok(drone.landed && drone.aloft === aloft, "it stays down");
  const wing = new Flight("tb2", world, [0, -1000], 0);
  wing.aloft = wing.lasts;
  const [, , before] = wing.p;
  fly(wing, { forward: 1, lift: 1 }, 5);
  assert.ok(wing.p[2] < before - 5 && wing.throttle === 0, "a wing glides");
});

test("sticks turn and climb the way they point", () => {
  for (const id of ["mavic3", "tb2"]) {
    const flight = new Flight(id, world, [0, -1000], 0);
    fly(flight, { turn: 1 }, 3);
    assert.ok(flight.yaw > 0.1, "right is clockwise");
    const before = flight.p[2];
    fly(flight, { lift: 1 }, 2);
    assert.ok(flight.p[2] > before + 5);
    fly(flight, { lift: 1 }, 600);
    assert.ok(flight.p[2] <= 3000);
  }
  const drone = fly(new Flight("mavic3", world, [0, -1000], 0), { right: 1 }, 2);
  assert.ok(drone.p[0] > 5 && Math.abs(drone.p[1] + 1000) < 0.1 && drone.roll > 0);
});

test("each aircraft turns as its kind does: a wing by its bank and speed, a big one slowly", () => {
  /** Radians a second once it is in the turn, and the steepest bank on the way there. */
  const turn = (id: string, throttle: number) => {
    const flight = new Flight(id, { ...world, half: [1e6, 1e6] }, [0, -1000], 0);
    flight.throttle = throttle;
    flight.v = flight.ahead(flight.speedAsked());
    fly(flight, { right: 1 }, 20);
    const { yaw, roll, speed } = flight;
    fly(flight, { right: 1 }, 1);
    return { rate: flight.yaw - yaw, roll, speed };
  };
  for (const id of Object.keys(models)) {
    if (new Flight(id, world, [0, -1000], 0).hovers) continue;
    const { rate, roll, speed } = turn(id, 0.5);
    assert.ok(Math.abs(rate - (9.81 * Math.tan(roll)) / speed) < 0.02 * rate, `${id} turns at ${rate}`);
    assert.ok(roll > 0.4 && roll < 1.4, `${id} banks ${roll}`);
  }
  assert.ok(turn("rq4b", 0.5).rate < 0.06 && turn("xbat", 0.5).rate > 4 * turn("rq4b", 0.5).rate, "a Global Hawk takes minutes for a circle, a jet fighter does not");
  assert.ok(turn("mq9", 0).roll < turn("mq9", 0.5).roll + 1e-6 && turn("xbat", 0).roll < 0.95, "slow wings cannot carry a steep bank");
  // On the spot, a helicopter comes round slower than a racing quadcopter.
  const spun = (id: string) => fly(new Flight(id, world, [0, -1000], 0), { turn: 1 }, 1).yaw;
  assert.ok(spun("mq8c") < 0.6 && spun("fpv") > 2);
});

test("towers stop an aircraft, and a slow drone can land and take off again", () => {
  const clear = new Flight("tb2", world, [0, 0], 0);
  assert.ok(clear.p[2] > 110, "a wing starts above what stands ahead");
  clear.p[2] = 60;
  assert.ok(fly(clear, {}, 15).crashed && Math.abs(clear.p[1] - 280) < 5);
  const place = [...clear.p];
  assert.deepEqual(fly(clear, { forward: 1 }, 2).p, place);

  const drone = new Flight("mavic3", world, [0, 300], 0);
  fly(drone, { lift: -0.4 }, 30);
  assert.ok(drone.landed && !drone.crashed && Math.abs(drone.p[2] - 110) < 0.5, "it lands on the roof");
  fly(drone, { lift: 1 }, 2);
  assert.ok(!drone.landed && drone.p[2] > 115);
  // A drone below a roof's edge meets the wall and not the roof.
  const low = new Flight("mavic3", world, [0, 200], 0);
  low.p[2] = 50;
  fly(low, { forward: 1 }, 10);
  assert.ok(low.crashed && low.p[1] < 281);
});

test("both cameras look at what they should, level or banked", () => {
  const flight = fly(new Flight("tb2", world, [0, -1500], 0.7), { right: 1 }, 1);
  const chase = new Chase(flight);
  for (const first of [true, false]) {
    chase.first = first;
    const { eye, forward, right, up, lens } = chase.shot(flight, 16 / 9, 1 / 60);
    for (const [a, b, want] of [[forward, forward, 1], [right, right, 1], [up, up, 1], [forward, right, 0], [forward, up, 0], [right, up, 0]] as const) assert.ok(Math.abs(dot(a, b) - want) < 1e-9);
    cross(right, forward).forEach((v, i) => assert.ok(Math.abs(v - up[i]) < 1e-9, "the picture is not mirrored"));
    if (first) assert.ok(right[2] < -0.3, "the right wing is down");
    else {
      const { u, v, z } = project({ eye, forward, right, up, lens }, flight.p);
      assert.ok(z > flight.size && Math.abs(u - 0.5) < 0.2 && Math.abs(v - 0.5) < 0.2);
    }
  }
});

const areas = ["san-diego", "north-county", "florida", "hormuz"].map((name) => {
  const meta = JSON.parse(readFileSync(new URL(`../../dashboard/live/assets/beam/${name}/site.json`, import.meta.url), "utf8")) as AreaMeta;
  return new Area(name, meta, new Int16Array(meta.size.reduce((all, side) => all * (side / (meta.step ?? 50) + 1), 1)));
});
const inside = (at: readonly [number, number]) => areas.filter((area) => area.has(...area.place(...at))).length;

test("every company has a logo and a building in one of the areas", () => {
  assert.ok(COMPANIES.length >= 4 && new Set(COMPANIES.map((c) => c.name)).size === COMPANIES.length);
  for (const { name, logo, at } of COMPANIES) {
    assert.ok(existsSync(new URL(`../../dashboard/live/assets/companies/${logo}.png`, import.meta.url)), name);
    assert.equal(inside(at), 1, name);
  }
});

test("every town and landmark has a name of its own and lies in one of the areas", () => {
  const all = [...CITIES, ...TOWNS, ...LANDMARKS];
  assert.equal(new Set(all.map((l) => l.name)).size, all.length);
  for (const { name, at } of all) assert.equal(inside(at), 1, name);
});

test("flight sound follows the engine type and power demand", () => {
  for (const [id, expected] of [["mavic3", "rotor"], ["mq8c", "heli"], ["tb2", "prop"], ["x47b", "jet"]]) {
    const flight = new Flight(id, world, [0, -1000], 0);
    assert.equal(engine(flight), expected);
    const initial = power(flight);
    fly(flight, { lift: 1, forward: 1 }, 1);
    assert.ok(power(flight) > initial && power(flight) <= 1);
    flight.crashed = true;
    assert.equal(power(flight), 0);
  }
  for (const name of ["rotor", "heli", "prop", "jet", "surf", "car", "air"]) {
    assert.ok(readFileSync(new URL(`../../dashboard/live/assets/flight/${name}.mp3`, import.meta.url)).length > 10000);
  }
});

test("the X-BAT's nozzle draws in as it speeds up and opens wide for the afterburner, which only the fighters have too", () => {
  const at = (id: string, throttle: number) => {
    const flight = new Flight(id, world, [0, -1000], 0);
    flight.throttle = throttle;
    return flight;
  };
  const [idle, half, dry, lit] = [0, 0.4, 0.7, 1].map((throttle) => opening(at("xbat", throttle)));
  assert.ok(idle > half && half > dry && lit > idle, `${[idle, half, dry, lit]}`);
  assert.deepEqual([0, 0.7, 1].map((throttle) => burning(at("xbat", throttle))), [0, 0, 1]);
  for (const id of Object.keys(JETS)) {
    assert.equal(engine(at(id, 1)), "jet");
    if (id !== "xbat") assert.ok(burning(at(id, 1)) === Number(Object.hasOwn(jets, id)) && !opening(at(id, 1)), id); // a fighter's follows in time: beam-jets.test.ts
  }
});

test("surf follows the water mask and clearance, including a high reservoir", () => {
  const data = new Uint8Array(21 * 21);
  data[10 * 21 + 10] = 255;
  const scene = { area: { meta: { size: [210, 210] as [number, number] } }, waterMask: { width: 21, height: 21, data }, height: () => 140 };
  assert.equal(surf([0, 0, 140], scene), 1);
  assert.equal(surf([33, 0, 184], scene), 0.5);
  assert.equal(surf([0, 0, 255], scene), 0);
  assert.equal(surf([90, 90, 140], scene), 0);
  data.fill(0);
  assert.equal(surf([0, 0, 140], scene), 0);
});

test("only nearby moving cars in this frame are audible and pan with the camera", () => {
  const cars = { count: 2, places: new Float32Array([-15, 0, 0, 0, 3, 10, 0, 0, 0, 4, 0, 0, 0, 0, 5]) };
  const near = trafficSound([0, 0, 1], [1, 0, 0], cars);
  assert.ok(near.id === 4 && near.pan > 0 && near.gain > 0);
  assert.ok(trafficSound([0, 0, 1], [-1, 0, 0], cars).pan < 0);
  assert.ok(trafficSound([0, 0, 20], [1, 0, 0], cars).gain < near.gain);
  assert.equal(trafficSound([0, 0, 70], [1, 0, 0], cars).gain, 0);
  assert.equal(trafficSound([0, 0, 1], [1, 0, 0]).gain, 0);
});
