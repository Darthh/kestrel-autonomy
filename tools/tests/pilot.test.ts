import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { gunzipSync } from "node:zlib";
import {
  CELLS,
  HALF,
  STEP,
  WIDTH,
  BLOCK,
  COVER,
  TILES,
  Plains,
  starts,
  cameraPose,
  drones,
  guidance,
  pad,
  towns,
  places,
  sites,
  mgrs,
  photoFile,
  tileName,
  tilesAt,
} from "../../dashboard/live/pilot-model.ts";
import type { Drone, Flight } from "../../dashboard/live/pilot-model.ts";
import { mapPlaces } from "../../dashboard/live/pilot-hud.ts";
import { engine, needsEngine } from "./engine.ts";

const live = new URL("../../dashboard/live/", import.meta.url);
const file = (name: string) => readFileSync(new URL(name, live));
const read = (name: string) => gunzipSync(file("assets/plains/" + name + ".bin"));
const words = (name: string) => new Uint16Array(new Uint8Array(read(name)).buffer);
const overview = new Int16Array(words("overview").buffer);
const map = new Plains(overview);
map.engine = engine;
const tiles = Array.from({ length: TILES ** 2 }, (_, tile) => tile);
for (const tile of tiles) map.settle(tile, words("tile-" + tileName(tile)));
const all = !engine ? [] : Array.from({ length: (WIDTH / BLOCK) ** 2 }, (_, i) => map.block(i % (WIDTH / BLOCK), Math.floor(i / (WIDTH / BLOCK)))!);

test("the regional map starts with five bilingual cities and reveals smaller places in stages", () => {
  const region = mapPlaces(WIDTH);
  assert.equal(region.length, 5);
  assert.ok(region.every((p) => ["city", "town"].includes(p.kind) && p.uk && p.name));
  assert.ok(mapPlaces(28000).length > region.length);
  assert.ok(!mapPlaces(28000).some((p) => p.kind === "village"));
  assert.ok(mapPlaces(14000).some((p) => p.kind === "village"));
  assert.equal(mapPlaces(8000).length, places.length);
});

test("Every airframe has its own limits, camera damping, field of view, zoom and tone", () => {
  const profiles = Object.values(drones);
  assert.equal(profiles.length, 9);
  for (const key of ["id", "lens", "tone"] as const) assert.equal(new Set(profiles.map((p) => p[key])).size, profiles.length);
  const menu = file("pilot.html").toString().match(/<select id="drone"[^>]*>([\s\S]*?)<\/select>/)![1];
  assert.equal(menu.match(/<option /g)!.length, profiles.length);
  assert.match(menu, /^\s*<option value="vbat">/, "the V-BAT is the one that is chosen at first");
  for (const [key, drone] of Object.entries(drones))
    assert.ok(menu.includes(`<option value="${key}">${drone.name}</option>`), drone.name);
  const pose = (drone: Drone) => cameraPose({ drone, mode: "normal", roll: 0.35, pitch: -0.25, yaw: 1 }, 0);
  assert.ok(pose(drones.swift).roll > pose(drones.scout).roll && pose(drones.scout).roll > pose(drones.atlas).roll);
  assert.equal(pose(drones.reaper).roll, 0);
  assert.equal(pose(drones.shark).roll, 0);
  assert.equal(pose(drones.shark).pitch, 0);
  assert.equal(pose(drones.hornet).roll, 0.35);
  assert.equal(pose(drones.hornet).pitch, -0.155);
  for (const drone of profiles) {
    assert.ok(drone.normal.speed < drone.sport.speed && drone.zoom >= 2, drone.name);
    assert.ok(drone.id < profiles.length, "wasm profile index");
  }
  // Existing airframes keep their speeds.
  assert.deepEqual(
    [drones.scout, drones.swift, drones.atlas].map((d) => [d.normal.speed, d.sport.speed]),
    [
      [15, 30],
      [18, 34],
      [10, 20],
    ]
  );
});

test("The camera pans about the vertical in every mode, and grid references match the map", () => {
  for (const mode of ["normal", "fpv"] as const) {
    const body = { drone: drones.scout, mode, yaw: 0.3, pitch: 0, roll: 0 };
    const ahead = cameraPose(body, -0.2),
      side = cameraPose(body, -0.2, Math.PI / 2);
    assert.ok(Math.abs(side.yaw - ahead.yaw - Math.PI / 2) < 1e-10 && Math.abs(side.pitch - ahead.pitch) < 1e-10);
  }
  // The square reaches over the corner of four 100 km grid squares.
  assert.equal(mgrs(0, 0), "37U DP 08920 87400");
  assert.equal(mgrs(-HALF, HALF), "37U CQ 88920 07400");
  assert.equal(mgrs(HALF, -HALF), "37U DP 28920 67400");
});

test("Mission guidance follows the short turn and scores only a safe touchdown in the circle", needsEngine, () => {
  const launch = guidance({ ...starts[0], yaw: (starts[0].yaw * Math.PI) / 180 });
  assert.ok(Math.abs(launch.range - 2050.56) < 0.1 && Math.abs(launch.turn) < 0.001);
  for (const sign of [1, -1]) {
    const angle = guidance({ x: pad.x - sign * 1, y: pad.y - 100, yaw: sign * (Math.PI * 2 - 0.01) }).turn;
    assert.ok(Math.sign(angle) === sign && Math.abs(angle) < 0.03);
  }
  const atEdge = { x: pad.x + pad.radius, y: pad.y, yaw: 0, grounded: true };
  assert.ok(guidance(atEdge).complete);
  assert.ok(!guidance({ ...atEdge, x: atEdge.x + 0.1 }).complete);
  assert.ok(!guidance({ ...atEdge, grounded: false }).complete);
  assert.ok(!guidance({ ...atEdge, aboveRoof: true }).complete);
  for (let i = -12; i <= 12; i++)
    for (let j = -12; j <= 12; j++) {
      const x = pad.x + i,
        y = pad.y + j;
      assert.equal(map.collision(x, y, map.ground(x, y) + 0.2), "");
    }
});

test("Every labelled place has one selectable start close to its label", () => {
  assert.equal(new Set(places.map((p) => p.id)).size, places.length);
  assert.ok(places.length > 90);
  for (const place of places) {
    assert.match(place.uk, /[А-ЯІЄ]/u);
    const matches = sites.filter((s) => s.id === place.id);
    assert.equal(matches.length, 1);
    assert.ok(Math.hypot(matches[0].x - place.x, matches[0].y - place.y) < 700, place.name);
    assert.ok(Math.max(Math.abs(place.x), Math.abs(place.y)) < HALF);
    if (place.kind === "water") assert.equal(map.land(place.x, place.y), 80, place.name);
  }
});

test("Every town and district start stands on a flat roof with a clear approach and solid walls", needsEngine, () => {
  assert.ok(towns.length > 70);
  for (const { x, y, name } of towns) {
    const z = map.roof(x, y)!;
    assert.ok(z > map.ground(x, y) + 2.3, name);
    for (const height of [0.2, 10, 38, 100]) assert.equal(map.collision(x, y, z + height), "", name);
    assert.equal(map.collision(x, y, z - 0.2), "Hit a building", name);
  }
});

test("The city holds the real buildings, and none stands inside the practice pad or in the air", needsEngine, () => {
  const solids = all.flatMap((block) => block.solids);
  const houses = solids.filter((s) => !s.fence);
  assert.ok(houses.length > 180000 && solids.length - houses.length > 90000);
  for (const { ring, base, rise } of houses) {
    const [x, y] = ring[0];
    assert.ok(Math.max(Math.abs(x), Math.abs(y)) < HALF + 250);
    assert.ok(Math.hypot(x - pad.x, y - pad.y) > pad.radius + 10);
    if (rise) assert.ok(base < map.ground(x, y) + 0.2, `a house floats at ${x}, ${y}`);
  }
});

test("A hipped roof is solid up to its slope, and a fence only up to its top", needsEngine, () => {
  const solids = all[327].solids;
  const house = solids.find((s) => s.rise > 1.5 && s.ring.length === 4 && !s.fence)!;
  const middle = [0, 1].map((i) => house.ring.reduce((sum, p) => sum + p[i], 0) / 4);
  const [x, y] = middle;
  assert.equal(map.roof(x, y), null, "one cannot land on a pitched roof");
  assert.equal(map.collision(x, y, house.top - 0.3), "Hit a building");
  assert.equal(map.collision(x, y, house.top + 12), "");
  const [cx, cy] = house.ring[0].map((v, i) => v + (middle[i] - v) * 0.04);
  assert.equal(map.collision(cx, cy, house.top - house.rise - 0.2), "Hit a building");
  assert.notEqual(map.collision(cx, cy, house.top - 0.2), "Hit a building", "there is air over the eaves");
  const fence = all.flatMap((block) => block.solids).find((s) => s.fence)!;
  const [fx, fy] = [0, 1].map((i) => fence.ring.reduce((sum, p) => sum + p[i], 0) / 4);
  assert.equal(map.collision(fx, fy, fence.top - 0.5), "Hit a fence");
});

test("One can fly down into a courtyard, and the river is water from bank to bank", needsEngine, () => {
  const [x, y] = [-10799, 13423];
  assert.equal(map.roof(x, y), null);
  assert.equal(map.collision(x, y, map.ground(x, y) + 8), "");
  assert.ok([-30, 30].some((d) => map.roof(x + d, y) !== null), "the building stands round it");
  // The Kazennyi Torets is about 55 m wide here.
  let wet = 0;
  for (let e = -14900; e < -14500; e += 10) if (map.land(e, 15000) === 80) wet++;
  assert.ok(wet >= 5 && wet <= 9, `${wet} cells`);
});

test("Truncated map files are refused", () => {
  const tile = words("tile-0305");
  const part = new Plains(overview);
  assert.throws(() => part.settle(65, tile.subarray(0, tile.length - 1)), /Incomplete map tile/);
  assert.equal(part.settled.size, 0);
  assert.throws(() => new Plains(overview.subarray(1)), /Incomplete map data/);
});

test("The map comes tile by tile, and nothing is taken for empty ground before its tile is here", needsEngine, async () => {
  // Four tiles meet in the middle of the map.
  assert.deepEqual(tilesAt(10, 10, 20), [189, 190, 209, 210]);
  assert.deepEqual([[-HALF, HALF], [HALF, HALF], [-HALF, -HALF], [HALF, -HALF]].map(([x, y]) => tilesAt(x, y, 0)), [[0], [19], [380], [399]]);
  const { x, y } = towns[0],
    tile = tilesAt(x, y, 0)[0];
  const part = new Plains(overview);
  part.engine = engine;
  assert.ok(Math.abs(part.ground(x, y) - map.ground(x, y)) < 25, "the overview is close until then");
  const [col, row] = [Math.floor((x + HALF) / BLOCK), Math.floor((HALF - y) / BLOCK)];
  assert.equal(part.block(col, row), undefined);
  // Files are asked for once, and again after one has failed and a pause.
  const asked: string[] = [];
  const real = globalThis.fetch;
  let broken = true,
    news = 0;
  globalThis.fetch = (async (url: string) => {
    asked.push(url);
    return broken ? new Response(null, { status: 503 }) : new Response(file(url));
  }) as typeof fetch;
  const warn = console.warn;
  console.warn = () => {};
  part.arrived = () => news++;
  const settle = async () => {
    while (part.fetching.size) await new Promise((wake) => setTimeout(wake, 5));
  };
  try {
    assert.ok(!part.built(x, y, 0) && !part.built(x, y, 0));
    await settle();
    assert.deepEqual(asked, [`assets/plains/tile-${tileName(tile)}.bin`]);
    assert.ok(!part.built(x, y, 0));
    assert.deepEqual([news, asked.length], [1, 1], "it waits after a failure");
    broken = false;
    part.quiet = 0;
    assert.ok(!part.built(x, y, 0));
    await settle();
    assert.ok(part.built(x, y, 0));
    assert.deepEqual([news, asked.length], [2, 2]);
  } finally {
    globalThis.fetch = real;
    console.warn = warn;
  }
  assert.equal(part.roof(x, y), map.roof(x, y));
  assert.ok(!part.built(x, y, 5000), "the neighbours are still missing");
});

test("A tilted FPV mount turns with a banked quad", () => {
  // No airframe: the FPV mount does not read one.
  const body = { mode: "fpv", yaw: 0, pitch: 0, roll: 0 } as Pick<Flight, "drone" | "mode" | "roll" | "pitch" | "yaw">;
  const tilt = Math.PI / 6;
  assert.ok(Math.abs(cameraPose(body, tilt).pitch - tilt) < 1e-10);
  const banked = cameraPose({ ...body, roll: Math.PI / 2 }, tilt);
  assert.ok(Math.abs(banked.yaw - tilt) < 1e-10 && Math.abs(banked.pitch) < 1e-10);
});

test("The map covers a 40 km square with Kramatorsk in the north west, including the four edge vertices", needsEngine, () => {
  assert.equal(WIDTH, 40000);
  const city = places.find((p) => p.name === "Kramatorsk")!;
  assert.ok(city.x < -HALF / 2 && city.y > HALF / 2);
  assert.equal(CELLS * STEP, WIDTH);
  assert.equal(map.z.length, (CELLS + 1) ** 2);
  assert.equal(map.cover.length, COVER ** 2);
  for (const name of ["assets/plains/fields-preview.webp", ...tiles.map(photoFile)]) assert.equal(file(name).toString("ascii", 8, 12), "WEBP");
  for (const [x, y, i] of [
    [-HALF, HALF, 0],
    [HALF, HALF, CELLS],
    [-HALF, -HALF, CELLS * (CELLS + 1)],
    [HALF, -HALF, map.z.length - 1],
  ]) {
    assert.equal(map.ground(x, y), map.z[i] / 10);
    assert.ok(map.land(x, y) > 0);
  }
  for (const { x, y } of starts) {
    assert.ok(map.ground(x, y) > 0);
    assert.notEqual(map.land(x, y), 80);
    assert.equal(map.collision(x, y, map.ground(x, y) + 0.2), "");
  }
});

test("Ground contacts follow the mesh diagonal even on a saddle", () => {
  const t = new Plains(overview);
  t.z = new Int16Array(map.z.length);
  t.z[1] = 100;
  t.z[CELLS + 1] = 200;
  for (const u of [0.25, 0.75]) {
    assert.equal(t.ground(-HALF + STEP * u, HALF - STEP * u), 7.5);
  }
  assert.equal(t.ground(-HALF + STEP / 2, HALF - STEP / 2), 15);
});

test("The same stable trees drive rendering and collisions", () => {
  for (const kind of [10, 12]) {
    const i = COVER / 2;
    const t = new Plains(overview);
    t.cover[COVER * i + i] = kind;
    const tree = t.object(i, i)!;
    assert.deepEqual(tree, t.object(i, i));
    assert.equal(t.collision(tree.x, tree.y, tree.z + 2), "Hit a tree");
    assert.equal(t.collision(tree.x, tree.y, tree.z + tree.height + 1), "");
    assert.equal(t.collision(tree.x + 8, tree.y, tree.z + 2), "");
  }
});

test("Ukraine Sim sits after Monte Carlo and all flight assets are available offline", () => {
  assert.match(
    file("index.html").toString(),
    /data-go="monte-carlo">Monte Carlo<\/button>\s*<button data-go="ukraine-sim">Ukraine Sim/
  );
  const manifest = file("offline.ts").toString();
  for (const name of [
    "pilot.html",
    "pilot.css",
    "pilot.js",
    "pilot-ground.js",
    "photo-layers.js",
    "pilot-hud.js",
    "compass.js",
    "pilot-model.js",
    "pilot-scene.js",
    "pilot-shaders.js",
    "assets/plains/fields-preview.webp",
    "pilot-strike.js",
    "pilot-target.js",
    "buk.js",
    "shapes.js",
    "lighting.js",
    "beam-effects.js",
    "beam-model.js",
    "assets/flight/sky.bin",
    "assets/flight/ground.bin",
    "assets/plains/overview.bin",
    "assets/plains/tile-",
    "assets/plains/photo-",
  ]) {
    assert.ok(manifest.includes(JSON.stringify(name)), name);
  }
});
