// KestrelNav's page and what it hands to the engine. The flight itself is tested in tests/test_nav_flight.cpp.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { Area } from "../../dashboard/live/beam-area.ts";
import { footprints } from "../../dashboard/live/beam-model.ts";
import { AIDS, AREA, GROUND, HOME, NavEngine, PHOTO, ROUTE, SPAN, WATER, cityTiles, corners, missed, nearRoute, scenario } from "../../dashboard/live/nav-model.ts";
import { engine, needsEngine } from "./engine.ts";

const live = new URL("../../dashboard/live/", import.meta.url);
const file = (name: string) => readFileSync(new URL(name, live));
const area = (() => {
  const heights = file(`assets/beam/${AREA}/height.i16`);
  return new Area(AREA, JSON.parse(file(`assets/beam/${AREA}/site.json`).toString()), new Int16Array(heights.buffer.slice(heights.byteOffset, heights.byteOffset + heights.byteLength)));
})();

test("KestrelNav sits after Florida Sim, and its page has every element its script asks for", () => {
  assert.match(file("index.html").toString(), /data-go="kestrelbeam">KestrelBeam<\/button>\s*<button data-go="florida-sim">Florida Sim<\/button>\s*<button data-go="kestrelnav">KestrelNav</);
  const page = file("nav.html").toString();
  for (const [, id] of file("nav.ts").toString().matchAll(/\$(?:<\w+>)?\("([\w-]+)"\)/g)) assert.ok(page.includes(`id="${id}"`), id);
});

test("the route stays over the ground that is drawn and clear of it", () => {
  assert.ok(Math.hypot(ROUTE.at(-1)![0] - HOME.x, ROUTE.at(-1)![1] - HOME.y) < SPAN / 2);
  const datum = area.height(HOME.x, HOME.y);
  let [x0, y0, up0] = [HOME.x, HOME.y, 60];
  for (const [x, y, up, name] of ROUTE) {
    assert.ok(x > GROUND.west + 500 && x < GROUND.east - 500 && y > GROUND.south + 500 && y < GROUND.north - 500, name);
    for (let s = 0; s <= 1; s += 0.02) assert.ok(up0 + (up - up0) * s + datum - area.height(x0 + (x - x0) * s, y0 + (y - y0) * s) > 40, name);
    [x0, y0, up0] = [x, y, up];
  }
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
  const tile = cityTiles(area).find((t) => area.file("block", t % area.cols, Math.floor(t / area.cols)).includes("3036"))!,
    packed = file(area.file("block", tile % area.cols, Math.floor(tile / area.cols)));
  const { readBlock } = await import("../../dashboard/live/beam-area.ts"),
    { part } = await readBlock(packed.buffer.slice(packed.byteOffset, packed.byteOffset + packed.byteLength) as ArrayBuffer, ...area.middle(tile), tile);
  const buildings = footprints(engine, part.city, part.span, part.x, part.y);
  assert.ok(buildings.filter(({ ring }) => nearRoute(ring)).length > 50, "downtown stands near the route");
  assert.match(scenario(""), /^gps_outages = 0-/m);

  const nav = new NavEngine(engine, area);
  // Without a photo there is nothing to match, so this flight goes by the rest.
  nav.load(area, new Uint8Array(PHOTO ** 2).fill(127), new Uint8Array(WATER ** 2), buildings);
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
