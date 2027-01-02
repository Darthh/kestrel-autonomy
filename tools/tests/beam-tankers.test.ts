// The oil tankers of Hormuz Sim: where they sail, what locks on to them and hits them, and that the server agrees about them.
import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { Area, TILE } from "../../dashboard/live/beam-area.ts";
import { MEND } from "../../dashboard/live/beam-damage.ts";
import { Flight } from "../../dashboard/live/beam-flight.ts";
import type { Vec3 } from "../../dashboard/live/beam-model.ts";
import { LOCKING, Missiles, REACH, chase, missiles } from "../../dashboard/live/beam-missiles.ts";
import { ANCHORED, LANES, RETURNS, TANKERS, Tankers, deck, voyage } from "../../dashboard/live/beam-tankers.ts";
import { readLandmarks } from "../../dashboard/live/landmarks.ts";
import { HOWS, MEND as KEPT, TANKERS as SERVED } from "../../worker/beam.ts";

const live = new URL("../../dashboard/live/", import.meta.url);
globalThis.fetch = (async (path: string) => new Response(readFileSync(new URL(path, live)))) as typeof fetch;
const area = await Area.read("hormuz"),
  sail = voyage((lat, lon) => area.place(lat, lon)),
  NOW = 1_800_000_000;
/** As much of a scene as the fleet and the missiles ask for. */
const scene = () => ({ area, actors: [], eye: [0, 0, 100], height: () => 0 }) as unknown as ConstructorParameters<typeof Tankers>[0];
const world = { half: [152_000, 152_000] as [number, number], ground: () => 0, parts: () => [] as [number, number][], water: () => true };

test("the server knows as many tankers, as many ways to hit one, and when she is back", () => {
  assert.deepEqual([SERVED.area, SERVED.count], ["hormuz", TANKERS]);
  assert.deepEqual([RETURNS, KEPT], [MEND, MEND]);
  assert.deepEqual(HOWS, ["missile", "bomb", "drone", "jet"]);
});

test("tankers sail in and out through the strait, on the sea and clear of each other", () => {
  const ships = Array.from({ length: TANKERS }, (_, id) => sail(id, NOW)),
    later = Array.from({ length: TANKERS }, (_, id) => sail(id, NOW + 60));
  assert.equal(ships.filter(({ sails }) => !sails).length, ANCHORED.length);
  for (const { p: [x, y] } of ships) {
    assert.ok(area.has(x, y));
    const col = Math.floor((x + 152_000) / TILE), row = Math.floor((152_000 - y) / TILE);
    assert.equal(area.kind(area.tile(col, row)), 0, `${area.where(x, y)} is no open sea`);
  }
  for (const [i, a] of ships.entries()) for (const b of ships.slice(i + 1)) assert.ok(Math.hypot(a.p[0] - b.p[0], a.p[1] - b.p[1]) > 340, `${a.id} and ${b.id}`);
  // The narrowest part has traffic both ways.
  const [x, y] = area.place(26.55, 56.45),
    near = ships.filter(({ p }) => Math.hypot(p[0] - x, p[1] - y) < 25_000);
  const east = near.filter(({ id }) => later[id].p[0] > ships[id].p[0]).length;
  assert.ok(near.length >= 6 && east > 1 && near.length - east > 1, `${near.length} there, ${east} of them out of the Gulf`);
  // All move ahead at the same pace, but for those that begin again at the other end.
  const gone = ships.filter(({ sails }) => sails).map(({ id, p, yaw }) => ({ far: Math.hypot(later[id].p[0] - p[0], later[id].p[1] - p[1]), ahead: (later[id].p[0] - p[0]) * Math.sin(yaw) + (later[id].p[1] - p[1]) * Math.cos(yaw) })).filter(({ far }) => far < 1000);
  assert.ok(gone.length > TANKERS - ANCHORED.length - 4);
  for (const { far, ahead } of gone) assert.ok(far > 530 && far < 541 && ahead > 0.9 * far, `${far} ${ahead}`);
  // Nobody's course jumps at a corner.
  for (let id = 0; id < TANKERS; id += 5) for (let s = 0; s < 40_000; s += 20) {
    const [a, b] = [sail(id, NOW + s), sail(id, NOW + s + 20)];
    if (Math.hypot(a.p[0] - b.p[0], a.p[1] - b.p[1]) < 1000) assert.ok(Math.cos(a.yaw - b.yaw) > 0.97, `${id} turns at once`);
  }
  assert.equal(LANES.length, 6);
});

test("a deck is as large as the ship, and her bridge stands near the stern", () => {
  const ship = { id: 0, p: [1000, 2000, 0] as Vec3, yaw: Math.PI / 2, sails: true };
  assert.ok(deck(ship, 1000, 2000) > 10 && deck(ship, 1000, 2028) > 10);
  assert.ok(deck(ship, 1000 - 125, 2000) > 25, "the bridge");
  for (const [x, y] of [[1000, 2031], [1162, 2000], [838, 2000], [1150, 2020], [9000, 2000]]) assert.equal(deck(ship, x, y), 0);
});

test("the models of the fleet are there, a tanker afloat and as long as she is", async () => {
  const file = new URL("assets/beam/hormuz/fleet.bin", live);
  assert.ok(existsSync(file));
  const { models } = await readLandmarks(new Uint8Array(readFileSync(file)).buffer);
  assert.deepEqual(models.map(({ entry }) => entry.name), ["tanker 0", "tanker 1", "tanker 2", "wake", "missile"]);
  const spread = (k: number, axis: number) => {
    const { entry, own } = models[k], all = Array.from(own.corners).filter((_, i) => i % 3 === axis).map((v) => v + entry.middle[axis]);
    return [Math.min(...all), Math.max(...all)];
  };
  for (const k of [0, 1, 2]) {
    const [stern, bow] = spread(k, 0), [low, high] = spread(k, 2);
    assert.ok(bow - stern > 310 && bow - stern < 330 && low <= 0 && high > 30 && high < 60, `${stern} ${bow} ${low} ${high}`);
  }
  const [tail, nose] = spread(4, 0);
  assert.ok(Math.abs(nose - 1.92) < 0.05 && Math.abs(tail + 1.9) < 0.05);
});

test("a missile hits a ship that sails on, from near and far", () => {
  for (const far of [1500, 6000, 15_000, 29_000])
    for (const height of [60, 900, 6000])
      for (const aside of [0, 0.6]) {
        const missile = { p: [0, 0, height] as Vec3, v: [0, 230, 0] as Vec3, since: 0, top: 760 },
          mark: Vec3 = [far * Math.sin(aside), far * Math.cos(aside), 9];
        let near = Infinity, low = Infinity;
        while (missile.since < 70 && near > 20) {
          mark[0] += 9 * 0.02;
          chase(missile, mark, 0.02);
          near = Math.min(near, Math.hypot(...missile.p.map((c, i) => c - mark[i])));
          if (Math.hypot(missile.p[0] - mark[0], missile.p[1] - mark[1]) > 200) low = Math.min(low, missile.p[2]);
        }
        assert.ok(near <= 20, `${near} m off from ${height} m and ${far} m away`);
        assert.ok(low > 3, `it dips to ${low} m on its way from ${height} m and ${far} m`);
      }
});

test("the seeker locks on to the tanker ahead, and a missile sinks her once", () => {
  const s = scene(), heard: number[] = [], struck: number[] = [],
    fleet = new Tankers(s, (metres) => heard.push(metres)),
    hunter = new Missiles(s, fleet, (ship) => { if (fleet.sink(ship.id, fleet.now)) struck.push(ship.id); }, () => assert.fail("it fell into the sea"));
  const prey = fleet.ships[3],
    flight = new Flight("f16", world, [prey.p[0], prey.p[1] - 9000], 0);
  flight.p = [prey.p[0], prey.p[1] - 9000, 1500];
  hunter.arm(flight);
  assert.equal(flight.missiles, 4);
  assert.match(hunter.fire(flight, 4.3), /No tanker|Locking/);
  hunter.seek(flight, 0.1);
  assert.equal(hunter.target, prey.id);
  assert.equal(hunter.fire(flight, 4.3), "Locking on");
  for (let t = 0; t < LOCKING; t += 0.1) hunter.seek(flight, 0.1);
  assert.ok(hunter.locked);
  assert.equal(hunter.fire(flight, 4.3), "");
  assert.equal(flight.missiles, 3);
  for (let t = 0; t < 40 && hunter.flying.length; t += 0.05) hunter.step(0.05, flight);
  assert.deepEqual(struck, [prey.id]);
  assert.equal(heard.length, 1);
  assert.equal(fleet.ship(prey.id), null);
  assert.equal(fleet.sink(prey.id, fleet.now), false, "nobody sinks a wreck");
  hunter.seek(flight, 0.1);
  assert.notEqual(hunter.target, prey.id);
  // Another sails in her place after a while.
  fleet.move(fleet.now + RETURNS + 1);
  assert.ok(fleet.ship(prey.id));
  // Behind, or too far off, nothing is locked.
  flight.p = [prey.p[0], prey.p[1] - REACH * 4, 90_000];
  hunter.seek(flight, 0.1);
  assert.equal(hunter.target, null);
});

test("jets carry four missiles, large drones two and small ones none", () => {
  assert.deepEqual([{ id: "f35", size: 15.7 }, { id: "mq9", size: 20.1 }, { id: "mavic3", size: 0.5 }].map(missiles), [4, 2, 0]);
});
