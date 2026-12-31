// Kestrel's autopilot at the sticks of KestrelBeam's real flight model, over a made-up city.
import assert from "node:assert/strict";
import test from "node:test";
import { Autopilot, leg } from "../../dashboard/live/autopilot.ts";
import type { Field } from "../../dashboard/live/autopilot.ts";
import { Flight } from "../../dashboard/live/beam-flight.ts";
import type { World } from "../../dashboard/live/beam-flight.ts";
import { names } from "../../dashboard/live/jets.ts";

/** Level ground with a block of towers in the middle and the sea in the west. */
const city: World = {
  half: [30000, 30000],
  ground: () => 10,
  parts: (x, y) => (Math.abs(x) < 300 && Math.abs(y) < 300 && Math.abs(x % 100) < 30 && Math.abs(y % 100) < 30 ? [[10, 160]] : []),
  water: (x) => x < -4000,
};
const field: Field = { name: "Test Field", x: 6000, y: 0, runways: [[6000, -1500, 6000, 1500]] };
function pilot(id: string, at = [0, -3000], yaw = 0, world = city, fields = [field]) {
  const flight = Object.assign(new Flight(id, world, at, yaw), { lasts: Infinity }), // the small ones would not get far
    said: string[] = [],
    auto = new Autopilot(flight, { half: world.half, ground: world.ground, bad: (x, y) => !!world.water?.(x, y) }, fields, { side: 0.6 * flight.top, rise: Math.min(14, 0.45 * flight.top), sink: Math.min(14, 0.45 * flight.top) }, (text) => said.push(text));
  const fly = (seconds: number, until = () => false) => {
    let t = 0;
    for (; t < seconds && !until() && !flight.crashed; t += 1 / 60) flight.step(auto.input(1 / 60) ?? { forward: 0, right: 0, turn: 0, lift: 0 }, 1 / 60);
    return t;
  };
  return { flight, auto, said, fly };
}

test("every aircraft flies over the towers to a place and stays there", () => {
  for (const id of Object.keys(names)) {
    const { flight, auto, said, fly } = pilot(id);
    auto.go({ x: 0, y: 3000, name: "the park" });
    fly(900, () => said.length > 0);
    assert.match(said[0] ?? "", /the park/, `${id}: ${flight.why || auto.doing}`);
    fly(60);
    const { far } = leg(flight.p[0], flight.p[1], { x: 0, y: 3000 });
    assert.ok(!flight.crashed && far < (flight.hovers ? 10 : 4000), `${id} is ${far} m off, ${flight.why}`);
    assert.ok(flight.p[2] > 10 + (flight.hovers ? 25 : 80), `${id} is at ${flight.p[2]} m`);
  }
});

test("every aircraft lands on the runway from any side, and stops on it", () => {
  const from = [[[0, -3000], 0], [[12000, 8000], 2], [[6300, 300], 4], [[5000, -9000], 3], [[-9000, 15000], 5]] as const;
  for (const id of Object.keys(names))
    for (const [at, yaw] of ["mavic3", "mq9", "rq4b", "f15e"].includes(id) ? from : from.slice(2, 3)) {
      const { flight, auto, said, fly } = pilot(id, [...at], yaw);
      assert.equal(auto.descend(field), "");
      fly(1500, () => said.length > 0);
      const where = `${id} from ${at}`;
      assert.ok(flight.landed && !flight.crashed, `${where}: ${flight.why || auto.doing}`);
      assert.match(said.at(-1)!, /Landed at Test Field/, where);
      assert.ok(Math.abs(flight.p[0] - 6000) < 25 && Math.abs(flight.p[1]) < 1500, `${where} stands at ${flight.p}`);
      assert.equal(auto.task, null, "and gives the sticks back");
    }
});

test("a drone lands straight down on dry ground, and never in the water", () => {
  const { flight, auto, fly } = pilot("mavic3", [-3000, -3000]);
  auto.descend({ x: -4300, y: -3000, name: "the beach" });
  fly(600, () => flight.landed);
  assert.ok(flight.landed && !flight.crashed && flight.p[0] > -4001 && flight.p[0] < -3900, `${flight.p} ${flight.why}`);
  const lost = pilot("mavic3", [-15000, 0]);
  assert.match(lost.auto.descend({ x: -15000, y: 0, name: "here" }), /no dry and level/);
  assert.match(pilot("f16").auto.descend({ x: 0, y: 0, name: "here" }), /needs a runway/);
});

test("landing near a tower means beside it, and on it only when that is asked for", () => {
  for (const roof of [false, true]) {
    const { flight, auto, fly } = pilot("mavic3");
    assert.equal(auto.descend({ x: 0, y: 0, name: "the tower" }, roof), "");
    fly(600, () => flight.landed);
    assert.ok(flight.landed && !flight.crashed, flight.why);
    assert.ok(roof ? flight.p[2] > 159 : flight.p[2] < 12 && Math.hypot(flight.p[0], flight.p[1]) < 80, `${flight.p}`);
  }
});

test("cruising around goes from sight to sight and starts over, until the pilot or another order ends it", () => {
  for (const id of ["mavic3", "mq9", "f16"]) {
    const { flight, auto, said, fly } = pilot(id),
      far = id === "mavic3" ? 1 : id === "mq9" ? 3 : 6,
      sights = [["the tower", 0, 0], ["the park", 0, 2000], ["the pier", -1500, 1000]].map(([name, x, y]) => ({ name: name as string, x: far * (x as number), y: far * (y as number), short: name === "the tower" ? 70 : 0 }));
    auto.roam(sights);
    fly(6000, () => said.length > 4);
    assert.deepEqual(said.slice(0, 5), ["This is the tower.", "This is the park.", "This is the pier.", "This is the tower.", "This is the park."], `${id}: ${flight.why || auto.doing}`);
    assert.match(auto.doing, /^Cruising around\. /);
    auto.stay();
    said.length = 0;
    fly(120);
    assert.ok(!auto.roaming.length && !said.some((text) => /This is/.test(text)), id);
  }
});

test("with a share of the battery to keep, it turns for the airfield in time and has about that much left", () => {
  for (const id of ["mavic3", "mq9", "bolt"]) {
    const { flight, auto, said, fly } = pilot(id);
    flight.lasts = 1800;
    auto.reserve = 0.2;
    auto.go({ x: 0, y: 9000, name: "the hills" });
    fly(2500, () => flight.landed);
    assert.ok(flight.landed && !flight.crashed, `${id}: ${flight.why || auto.doing}`);
    assert.ok(said.some((text) => /Landing at Test Field now/.test(text)), id);
    assert.ok(Math.abs(flight.fuel - 0.2) < 0.03, `${id} has ${flight.fuel} left`);
  }
});

test("a runway behind a tower is used from the other side, and one walled in at both ends is not used", () => {
  const wall = (...at: number[]): World => ({ ...city, parts: (x, y) => (at.some((v) => Math.abs(y - v) < 60 && Math.abs(x - 6000) < 100) ? [[10, 210]] : []) });
  const { flight, auto, fly, said } = pilot("mq9", [6000, -9000], 0, wall(-2000));
  assert.equal(auto.descend(field), "");
  fly(1500, () => said.length > 0);
  assert.ok(flight.landed && !flight.crashed && Math.cos(flight.yaw) < -0.9, `${flight.why} ${flight.yaw}`);
  assert.match(pilot("mq9", [6000, -9000], 0, wall(-2000, 2000)).auto.descend(field), /needs a runway/);
});
