import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { Area, TILE } from "../../dashboard/live/beam-area.ts";
import { Flight } from "../../dashboard/live/beam-flight.ts";
import type { World } from "../../dashboard/live/beam-flight.ts";
import { Blocks } from "../../dashboard/live/beam-model.ts";
import type { Vec3 } from "../../dashboard/live/beam-model.ts";
import { COURSES, Race, best, clock, haunt, keep, lineUp, quickest, through } from "../../dashboard/live/beam-race.ts";
import type { Course } from "../../dashboard/live/beam-race.ts";

const live = new URL("../../dashboard/live/", import.meta.url);
globalThis.fetch = (async (path: string) => new Response(readFileSync(new URL(path, live)))) as typeof fetch;

const open: World = { half: [20000, 20000], ground: () => 0, parts: () => [] };
const line: Course = { id: "line", name: "Line", radius: 10, rings: [[0, 0, 50], [0, 100, 50], [0, 250, 50]] };
/** A race flown along the line at 30 m/s in steps of `dt`, `aside` metres off it, from `from` metres north. */
function flown(dt: number, aside = 0, from = -50, speed = 30) {
  const flight = new Flight("mavic3", open, [0, 0], 0);
  flight.p = [aside, from, 50];
  const race = new Race(line, flight);
  for (let k = 0; k * dt < 14; k++) {
    flight.p = [aside, flight.p[1] + speed * dt, 50];
    race.step(flight, dt);
  }
  return race;
}

test("the clock runs from the first ring to the last, however long a frame takes", () => {
  for (const dt of [1 / 240, 1 / 60, 0.05]) {
    const race = flown(dt);
    assert.ok(race.done && Math.abs(race.time - 250 / 30) < 1e-6, `${race.time} s at ${dt}`);
  }
  assert.equal(flown(1 / 60, 9.9).done, true);
  assert.equal(flown(1 / 60, 10.1).passed, 0, "past the ring is not through it");
  assert.equal(flown(1 / 60, 0, 50).passed, 0, "no ring counts before the ones ahead of it");
  assert.equal(flown(1 / 60, 0, 60, -30).passed, 1, "a ring counts from either side");
});

test("a ghost flies the kept run again", () => {
  const { path, time } = flown(1 / 60),
    ghost = new Flight("mavic3", open, [0, 0], 0);
  for (const t of [0, 1.234, 5, time]) {
    haunt(ghost, path, t);
    assert.ok(Math.abs(ghost.p[1] - 30 * t) < 3, `${ghost.p[1]} m after ${t} s`);
  }
  haunt(ghost, path, time + 60);
  assert.ok(Math.abs(ghost.p[1] - 250) < 4, "and waits at the end");
});

test("only a better run of the same aircraft replaces the best one, and times outlive ghosts", () => {
  const kept = new Map<string, string>();
  const storage = { getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => void kept.set(k, v) };
  Object.defineProperty(globalThis, "localStorage", { value: storage, configurable: true });
  assert.equal(best(line, "mavic3"), undefined);
  keep(line, "mavic3", { time: 20, path: [[1, 2, 3, 0, 0, 0]] });
  keep(line, "mavic3", { time: 21, path: [] });
  keep(line, "xbat", { time: 5, path: [] });
  assert.deepEqual(best(line, "mavic3"), { time: 20, path: [[1, 2, 3, 0, 0, 0]] });
  keep(line, "mavic3", { time: 19, path: [[4, 5, 6, 0, 0, 0]] });
  assert.equal(best(line, "mavic3")!.time, 19);
  // A run from before Florida Sim's middle moved 16 km west still goes through the rings, and a new one stays as it is.
  const course = COURSES.florida[0],
    [x, y, z] = course.rings[0];
  for (const [aircraft, old] of [["fpv", 16000], ["tb2", 0]] as const) {
    keep(course, aircraft, { time: 9, path: [[x - old, y, z, 0, 0, 0], [x - old + 50, y, z, 0, 0, 0]] });
    assert.deepEqual(best(course, aircraft)!.path.map((at) => at[0]), [x, x + 50]);
  }
  // The station keeps its plans in the same place, so races may not fill it.
  const long = Array.from({ length: 20000 }, () => [12345.67, -12345.67, 123.45, 12.345, 0.123, -0.123]);
  for (const id of ["tb2", "mq9", "fpv"]) keep(line, id, { time: 30, path: long });
  assert.ok([...kept.values()][0].length < 1.6e6);
  assert.ok(best(line, "mavic3")!.time === 19 && !best(line, "mavic3")!.path.length && best(line, "fpv")!.path.length === 20000);
  kept.set("kestrel-races", "not a run");
  assert.equal(best(line, "mavic3"), undefined);
  Object.defineProperty(globalThis, "localStorage", { get: () => assert.fail("blocked"), configurable: true });
  keep(line, "mavic3", { time: 1, path: [] });
  assert.equal(best(line, "mavic3"), undefined);
});

test("a time reads as minutes, seconds and hundredths", () => {
  assert.deepEqual([0, 4.5, 59.999, 60, 754.32].map(clock), ["0:00.00", "0:04.50", "0:59.99", "1:00.00", "12:34.32"]);
});

/** An area as the page has it near a course. */
async function world(name: string, courses: Course[]): Promise<World & { area: Area }> {
  const area = await Area.read(name),
    tiles = new Set<number>();
  for (const { rings } of courses)
    rings.slice(1).forEach((to, i) => {
      for (let k = 0; k <= 40; k++) {
        const [x, y] = [0, 1].map((axis) => rings[i][axis] + ((to[axis] - rings[i][axis]) * k) / 40);
        for (const dx of [-600, 0, 600]) for (const dy of [-600, 0, 600]) tiles.add(area.tile(Math.floor((x + dx + area.meta.size[0] / 2) / TILE), Math.floor((area.meta.size[1] / 2 - y - dy) / TILE)));
      }
    });
  const blocks = await Promise.all([...tiles].filter(area.built).map((tile) => area.block(tile)));
  const all = [...blocks.map((b) => b.part), ...(await area.districts())].map((part) => ({ part, solid: new Blocks(part.city, part.span) }));
  const parts: World["parts"] = (x, y) => all.flatMap(({ part, solid }) => (Math.max(Math.abs(x - part.x), Math.abs(y - part.y)) < part.span / 2 ? solid.parts(x - part.x, y - part.y) : []));
  return { area, half: area.meta.size.map((v) => v / 2) as [number, number], ground: (x, y) => area.height(x, y), parts };
}

/** A pilot who holds the nose on the next ring. One with wings makes room for the turn first, above what stands around. */
function pilot(flight: Flight, course: Course, passed: number, here: World, leaving: Set<number>) {
  const ring = course.rings[Math.min(passed, course.rings.length - 1)],
    [dx, dy, dz] = ring.map((v, i) => v - flight.p[i]),
    off = Math.atan2(dx, dy) - flight.yaw,
    turn = Math.atan2(Math.sin(off), Math.cos(off)),
    away = Math.hypot(dx, dy);
  const clip = (v: number) => Math.max(-1, Math.min(1, v));
  if (!flight.hovers) {
    const radius = flight.speed ** 2 / (9.81 * Math.tan(flight.steepest()));
    if (Math.abs(turn) > 0.35 && away < 2 * radius * (Math.abs(turn) > Math.PI / 2 ? 2 : Math.abs(Math.sin(turn)))) leaving.add(passed);
    if (away > 3.2 * radius) leaving.delete(passed);
    /** What stands highest on the way ahead, which bends by so many radians a second. */
    const highest = (yaw: number, reach: number, bend = 0) => {
      let top = 0,
        [x, y] = flight.p;
      for (let k = 0; k <= 24; k++, yaw += (bend * reach) / flight.speed / 24) {
        top = Math.max(top, here.ground(x, y), ...here.parts(x, y).map(([, roof]) => roof));
        [x, y] = [x + (Math.sin(yaw) * reach) / 24, y + (Math.cos(yaw) * reach) / 24];
      }
      return top;
    };
    const straight = !leaving.has(passed) && Math.abs(turn) < 0.25 && highest(flight.yaw + turn, away * 0.9) < Math.min(flight.p[2], ring[2]) - 5,
      wanted = straight ? ring[2] : Math.max(ring[2], Math.max(...[0, 0.5, 1].map((share) => highest(flight.yaw, 14 * flight.speed, (share * Math.sign(turn) * flight.speed) / radius))) + 25);
    return { forward: -1, right: leaving.has(passed) ? 0 : clip(turn * 3), turn: 0, lift: clip((3 * (wanted - flight.p[2])) / (straight ? Math.max(away, 60) : 150)) };
  }
  // What it still drifts sideways goes against the stick.
  const drift = flight.v[0] * Math.cos(flight.yaw) - flight.v[1] * Math.sin(flight.yaw);
  return { forward: Math.abs(turn) < 0.5 ? Math.min(0.8, 0.25 + away / 200) : 0, right: clip(-drift / 8), turn: clip(turn * 3), lift: clip(dz / Math.max(8, 0.6 * away)) };
}

for (const [name, courses] of Object.entries(COURSES))
  test(`the courses of ${name} are clear of the city, and a quadcopter and a wing can fly them`, async () => {
    const here = await world(name, courses);
    assert.equal(new Set(courses.map((c) => c.id)).size, courses.length);
    assert.ok(courses.length > 1);
    const blocked = ([x, y, z]: Vec3) => z < here.ground(x, y) + 1 || here.parts(x, y).some(([base, top]) => z > base - 1 && z < top + 1);
    for (const course of courses) {
      const { rings, radius } = course;
      rings.forEach(([x, y, z], i) => {
        const [east, north] = through(course, i);
        assert.ok(here.area.has(x, y));
        for (let a = 0; a < 24; a++)
          for (const r of [0, 0.5, 1]) {
            const [across, up] = [Math.cos((a * Math.PI) / 12) * r * radius, Math.sin((a * Math.PI) / 12) * r * radius];
            assert.ok(!blocked([x + north * across, y - east * across, z + up]), `${course.name}: something stands in ring ${i + 1}`);
          }
      });
      // Between the towers there is no room for a jet to come round.
      for (const id of ["mavic3", course.id === "towers-2" ? "tb2" : "xbat"]) {
        const flight = new Flight(id, here, [rings[0][0], rings[0][1]], 0);
        lineUp(course, flight);
        const race = new Race(course, flight),
          leaving = new Set<number>();
        for (let t = 0; t < 1800 && !race.done && !flight.crashed; t += 1 / 30) {
          flight.step(pilot(flight, course, race.passed, here, leaving), 1 / 30);
          race.step(flight, 1 / 30);
        }
        assert.ok(!race.done || race.time > quickest(course, flight.top), "the leaderboard would refuse it");
        assert.equal(flight.fuel, 1); // no race is lost to a small battery
        assert.ok(race.done, `${course.name}: the ${id} ${flight.crashed ? "crashed" : "got lost"} after ring ${race.passed} at ${flight.p.map(Math.round)}`);
      }
    }
  });
