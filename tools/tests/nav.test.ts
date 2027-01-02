// KestrelNav's page and what it hands to the engine. The flight itself is tested in tests/test_nav_flight.cpp.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { Area } from "../../dashboard/live/beam-area.ts";
import { footprints } from "../../dashboard/live/beam-model.ts";
import { AIDS, AREA, CLEAR, GROUND, HOME, NavEngine, ROUTE, away, chartSize, cityTiles, corners, flaw, flown, missed, nearRoute, scenario, standard, trip } from "../../dashboard/live/nav-model.ts";
import type { Plan } from "../../dashboard/live/nav-model.ts";
import { engine, needsEngine } from "./engine.ts";

const live = new URL("../../dashboard/live/", import.meta.url);
const file = (name: string) => readFileSync(new URL(name, live));
const area = (() => {
  const heights = file(`assets/beam/${AREA}/height.i16`);
  return new Area(AREA, JSON.parse(file(`assets/beam/${AREA}/site.json`).toString()), new Int16Array(heights.buffer.slice(heights.byteOffset, heights.byteOffset + heights.byteLength)));
})();

test("Florida Sim and Hormuz Sim sit right of V-BAT Sim, KestrelNav is last, and its page has every element its script asks for", () => {
  assert.match(file("index.html").toString(), /data-go="v-bat-sim">V-BAT Sim<\/button>\s*<button data-go="florida-sim">Florida Sim<\/button>\s*<button data-go="hormuz-sim">Hormuz Sim<\/button>\s*<button data-go="kestrelbeam">KestrelBeam<\/button>\s*<button data-go="kestrelnav">KestrelNav</);
  const page = file("nav.html").toString();
  for (const [, id] of file("nav.ts").toString().matchAll(/\$(?:<\w+>)?\("([\w-]+)"\)/g)) assert.ok(page.includes(`id="${id}"`), id);
});

test("the standard route stays over the ground that is drawn and clear of it, at the heights it was written with", () => {
  const plan = standard(area),
    datum = area.height(HOME.x, HOME.y);
  flown(area, plan).slice(1).forEach(([x, y, z], i) => {
    const [, , up, name] = ROUTE[i];
    assert.ok(x > GROUND.west + 500 && x < GROUND.east - 500 && y > GROUND.south + 500 && y < GROUND.north - 500, name);
    assert.ok(Math.abs(z - datum - up) <= 0.5, name);
  });
  assert.equal(Math.round(trip(area, plan).metres / 1000), 13);
  assert.ok(trip(area, { ...plan, wind: 9 }).seconds > trip(area, { ...plan, wind: 0 }).seconds, "its first legs go against a west wind");
});

/** Metres between a route and the ground, where it is least. */
function room(plan: Plan) {
  const points = flown(area, plan);
  let least = Infinity;
  points.slice(1).forEach((b, i) => {
    for (let s = 0; s <= 1; s += 0.002) {
      const [x, y, z] = b.map((v, axis) => points[i][axis] + (v - points[i][axis]) * s);
      least = Math.min(least, z - area.height(x, y));
    }
  });
  return least;
}
test("a route set too low is raised over the hills between its points, and above its start", () => {
  const across: Plan = { home: { ...HOME }, stops: [{ x: 700, y: -10500, over: 40 }, { x: 2400, y: -10400, over: 40 }], speed: 18, wind: 4 }; // over Point Loma and back
  assert.ok(room(across) > CLEAR - 1.5);
  const down: Plan = { ...across, home: { x: 1300, y: -10560 }, stops: [{ x: 3700, y: -10900, over: 50 }] };
  assert.ok(flown(area, down).at(-1)![2] >= area.height(1300, -10560) + 10);
});

test("a plan is refused where the drone could not start, land or fly it, and the pilot reads why", () => {
  const dry = () => false,
    plan = (change: Partial<Plan>): Plan => ({ ...standard(area), ...change }),
    house = (x: number, y: number, top: number) => [{ ring: [[x - 20, y - 20], [x + 20, y - 20], [x + 20, y + 20], [x - 20, y + 20]] as [number, number][], base: 0, top, rise: 0 }];
  assert.equal(flaw(area, standard(area), [], dry), "");
  assert.match(flaw(area, plan({ stops: [] }), [], dry), /first point/);
  assert.match(flaw(area, standard(area), [], (x) => x === HOME.x), /start is on water/);
  assert.match(flaw(area, standard(area), house(HOME.x, HOME.y, 30), dry), /start is too close/);
  const [x, y] = ROUTE.at(-1)!;
  assert.match(flaw(area, standard(area), [], (a) => a === x), /last point is on water/);
  assert.match(flaw(area, standard(area), house(x + 35, y, 20), dry), /too close to a building to land/);
  assert.equal(flaw(area, standard(area), house(x + 40, y, 20), dry), "", "20 m from its wall is room enough");
  const tower = flaw(area, standard(area), house(ROUTE[8][0], ROUTE[8][1], 150), dry).match(/^Point 9 is inside .* to (\d+) m/)!;
  assert.ok(tower);
  const higher = standard(area);
  higher.stops[8].over = Number(tower[1]);
  assert.equal(flaw(area, higher, house(ROUTE[8][0], ROUTE[8][1], 150), dry), "", "the height it names is enough");
  assert.match(flaw(area, plan({ stops: [{ x: 2250, y: 1000, over: 100 }, { x: 2250, y: -14000, over: 100 }, { x: 11000, y: 1400, over: 100 }], home: { x: 2250, y: -14000 } }), [], dry), /Point 1 is more than 12 km/);
  const far = Array.from({ length: 6 }, (_, i) => ({ x: i % 2 ? 1000 : 11000, y: -10000, over: 150 }));
  assert.match(flaw(area, plan({ stops: far }), [], dry), /battery does not last to point \d/);
});

test("the distance to a building is 0 inside and counts from its walls outside", () => {
  const ring: [number, number][] = [[0, 0], [10, 0], [10, 10], [0, 10]];
  assert.deepEqual([[5, 5], [15, 5], [13, 14], [-2, 5]].map(([x, y]) => away({ ring }, x, y)), [0, 5, 5, 2]);
});

test("a corner is found where the picture has one, and none on an edge or on bare ground", () => {
  const side = 64,
    picture = (light: (x: number, y: number) => boolean) => {
      const data = new Uint8ClampedArray(4 * side * side);
      for (let i = 0; i < side * side; i++) data.fill(light(i % side, Math.floor(i / side)) ? 200 : 60, 4 * i, 4 * i + 3);
      return corners(data, side);
    };
  assert.deepEqual(picture(() => true), []);
  assert.deepEqual(picture((x) => x > 30), []);
  const [x, y, ...more] = picture((x, y) => x > 30 && y > 30);
  assert.ok(Math.abs(x * side - 31) < 4 && Math.abs(y * side - 31) < 4);
  assert.deepEqual(more, []);
});

test("the engine flies the page's scenario over the real ground, and knows no building at first", needsEngine, async () => {
  const plan = standard(area),
    near = nearRoute(area, plan);
  const tile = cityTiles(area, plan).find((t) => area.file("block", t % area.cols, Math.floor(t / area.cols)).includes("3036"))!,
    packed = file(area.file("block", tile % area.cols, Math.floor(tile / area.cols)));
  const { readBlock } = await import("../../dashboard/live/beam-area.ts"),
    { part } = await readBlock(packed.buffer.slice(packed.byteOffset, packed.byteOffset + packed.byteLength) as ArrayBuffer, ...area.middle(tile), tile);
  const buildings = footprints(engine, part.city, part.span, part.x, part.y);
  assert.ok(buildings.filter(({ ring }) => near(ring[0])).length > 50, "downtown stands near the route");
  assert.match(scenario(area, plan, ""), /^gps_outages = 0-/m);

  const nav = new NavEngine(engine),
    grid = (grain: "photo" | "water") => chartSize(grain).reduce((a, b) => a * b);
  // Without a photo there is nothing to match, so this flight goes by the rest.
  const chart = { grey: new Uint8Array(grid("photo")).fill(127), water: new Uint8Array(grid("water")) };
  nav.load(area, chart, plan, buildings);
  nav.start(3);
  assert.equal(nav.go(HOME.x + 100, HOME.y, 60), false, "it still stands on the ground");
  assert.ok(nav.advance(90));
  const now = nav.now();
  assert.ok(now.events.some(([, kind]) => kind === "gps_lost") && nav.now().events.length === 0, "each message comes once");
  assert.deepEqual((Object.keys(AIDS) as (keyof typeof AIDS)[]).filter((name) => now[name].used), ["vo", "flow", "terrain"]);
  const [x, y, z] = nav.place(now.truth);
  assert.ok(Math.hypot(x - ROUTE[0][0], y - ROUTE[0][1]) < 400 && z > 150 && missed(now) < 30);
  assert.ok(Math.abs(now.ground + nav.datum - area.height(x, y)) < 4, "the engine's ground is the page's");
  assert.equal(nav.blocks().length, 0);
  const profile = nav.profile();
  assert.ok(profile.length === 256 && Math.abs(profile.indexOf(Math.max(...profile)) * 1.5 - now.height) < 0.3 * now.height);
  nav.use("vo", false);
  assert.ok(nav.go(x, y - 300, z));
  nav.advance(5);
  assert.deepEqual([nav.now().vo.on, nav.now().steered], [false, true]);
});

test("the engine flies a route of the pilot's own, from a start of its own, with its speed and wind", needsEngine, () => {
  const plan: Plan = { home: { x: 6400, y: -4000 }, stops: [{ x: 6900, y: -3600, over: 80 }, { x: 7000, y: -4100, over: 60 }], speed: 12, wind: 2 };
  const nav = new NavEngine(engine),
    [photo, water] = [chartSize("photo"), chartSize("water")];
  nav.load(area, { grey: new Uint8Array(photo[0] * photo[1]).fill(127), water: new Uint8Array(water[0] * water[1]) }, plan, []);
  nav.start(1);
  let fastest = 0;
  while (nav.advance(5)) fastest = Math.max(fastest, Math.hypot(...nav.now().velocity.slice(0, 2)));
  const end = nav.now(),
    [x, y, z] = nav.place(end.truth);
  assert.equal(end.outcome, "completed");
  assert.ok(Math.hypot(x - 7000, y + 4100) < 15 && Math.abs(z - area.height(x, y)) < 5);
  assert.ok(fastest > 10 && fastest < 14, String(fastest));
});
