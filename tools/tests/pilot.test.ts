import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { gunzipSync } from "node:zlib";
import {
  CELLS,
  HALF,
  STEP,
  WIDTH,
  Plains,
  starts,
  cameraPose,
  drones,
  guidance,
  pad,
  towns,
  places,
  sites,
  roofHalf,
  mgrs,
} from "../../dashboard/live/pilot-model.ts";
import type { Drone, Flight } from "../../dashboard/live/pilot-model.ts";

const live = new URL("../../dashboard/live/", import.meta.url);
const file = (name: string) => readFileSync(new URL(name, live));
const read = (name: string) => gunzipSync(file("assets/plains/" + name + ".bin"));
const bytes = read("surface");
const map = new Plains(new Int16Array(bytes.buffer, bytes.byteOffset, bytes.length / 2), read("cover"));

test("Every airframe has its own limits, camera damping, field of view, zoom and tone", () => {
  const profiles = Object.values(drones);
  assert.equal(profiles.length, 8);
  for (const key of ["id", "lens", "tone"] as const) assert.equal(new Set(profiles.map((p) => p[key])).size, profiles.length);
  const menu = file("pilot.html").toString().match(/<select id="drone"[^>]*>([\s\S]*?)<\/select>/)![1];
  assert.equal(menu.match(/<option /g)!.length, profiles.length);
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
    assert.equal(drone.id, profiles.indexOf(drone), "wasm profile index");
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
  assert.equal(mgrs(0, 0), "37U CQ 27000 60000");
  assert.equal(mgrs(-HALF, HALF), "37U CQ 02000 85000");
  assert.equal(mgrs(HALF, -HALF), "37U CQ 52000 35000");
});

test("Mission guidance follows the short turn and scores only a safe touchdown in the circle", () => {
  const launch = guidance({ ...starts[0], yaw: (starts[0].yaw * Math.PI) / 180 });
  assert.ok(Math.abs(launch.range - 1990.56) < 0.1 && Math.abs(launch.turn) < 0.001);
  for (const sign of [1, -1]) {
    const angle = guidance({ x: pad.x - sign * 1, y: pad.y - 100, yaw: sign * (Math.PI * 2 - 0.01) }).turn;
    assert.ok(Math.sign(angle) === sign && Math.abs(angle) < 0.03);
  }
  const atEdge = { x: pad.x + pad.radius, y: pad.y, yaw: 0, outcome: "Landed" };
  assert.ok(guidance(atEdge).complete);
  assert.ok(!guidance({ ...atEdge, x: atEdge.x + 0.1 }).complete);
  assert.ok(!guidance({ ...atEdge, outcome: "Hard landing" }).complete);
  assert.ok(!guidance({ ...atEdge, aboveRoof: true }).complete);
  for (let i = -12; i <= 12; i++)
    for (let j = -12; j <= 12; j++) {
      const x = pad.x + i,
        y = pad.y + j;
      assert.equal(map.collision(x, y, map.ground(x, y) + 0.2), "");
    }
});

test("Every labelled settlement has one selectable start within one scenery cell diagonal", () => {
  assert.equal(new Set(places.map((p) => p.id)).size, 24);
  for (const place of places) {
    assert.match(place.uk, /[А-ЯІЄ]/u);
    const matches = sites.filter((s) => s.id === place.id);
    assert.equal(matches.length, 1);
    assert.ok(Math.hypot(matches[0].x - place.x, matches[0].y - place.y) < 15);
    assert.ok(Math.max(Math.abs(place.x), Math.abs(place.y)) < HALF);
  }
});

test("All gold town markers have a flat surface, clear approaches, and solid walls", () => {
  assert.equal(towns.length, 22);
  for (const { x, y, name } of towns) {
    const z = map.roof(x, y)!;
    assert.ok(z > map.ground(x, y) + 5, name);
    assert.equal(map.roof(x + roofHalf[0] - 0.01, y + roofHalf[1] - 0.01), z);
    assert.equal(map.roof(x + roofHalf[0] + 0.01, y), null);
    assert.equal(map.collision(x, y, z + 0.2), "", name);
    assert.equal(map.collision(x + roofHalf[0] - 0.2, y, z - 0.2), "Building contact", name);
  }
});

test("A tilted FPV mount turns with a banked quad", () => {
  // No airframe: the FPV mount does not read one.
  const body = { mode: "fpv", yaw: 0, pitch: 0, roll: 0 } as Pick<Flight, "drone" | "mode" | "roll" | "pitch" | "yaw">;
  const tilt = Math.PI / 6;
  assert.ok(Math.abs(cameraPose(body, tilt).pitch - tilt) < 1e-10);
  const banked = cameraPose({ ...body, roll: Math.PI / 2 }, tilt);
  assert.ok(Math.abs(banked.yaw - tilt) < 1e-10 && Math.abs(banked.pitch) < 1e-10);
});

test("The eastern plains cover a 50 km square, including the four edge vertices", () => {
  assert.equal(WIDTH, 50000);
  assert.equal(CELLS * STEP, WIDTH);
  assert.equal(map.z.length, (CELLS + 1) ** 2);
  assert.equal(map.cover.length, (WIDTH / 10) ** 2);
  assert.equal(file("assets/plains/fields.webp").toString("ascii", 8, 12), "WEBP");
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
  const z = new Int16Array(map.z.length);
  z[1] = 100;
  z[CELLS + 1] = 200;
  const t = new Plains(z, map.cover);
  for (const u of [0.25, 0.75]) {
    assert.equal(t.ground(-HALF + STEP * u, HALF - STEP * u), 7.5);
  }
  assert.equal(t.ground(-HALF + STEP / 2, HALF - STEP / 2), 15);
});

test("The same stable scenery drives rendering and collisions", () => {
  for (const [kind, expected] of [
    [10, "Tree contact"],
    [50, "Building contact"],
  ] as const) {
    const i = 2500,
      j = 2500;
    const cover = new Uint8Array(map.cover.length);
    cover[5000 * j + i] = kind;
    const t = new Plains(map.z, cover);
    const obj = t.object(i, j)!;
    assert.deepEqual(obj, t.object(i, j));
    assert.equal(t.collision(obj.x, obj.y, obj.z + 2), expected);
    assert.equal(t.collision(obj.x, obj.y, obj.z + obj.height + 1), "");
    assert.equal(t.collision(obj.x + 8, obj.y, obj.z + 2), "");
  }
});

test("Drone Simulator sits after Monte Carlo and all flight assets are available offline", () => {
  assert.match(
    file("index.html").toString(),
    /data-go="monte-carlo">Monte Carlo<\/button>\s*<button data-go="drone-simulator">Drone Simulator/
  );
  const manifest = file("offline.ts").toString();
  for (const name of [
    "pilot.html",
    "pilot.css",
    "pilot.js",
    "pilot-hud.js",
    "pilot-model.js",
    "pilot-scene.js",
    "pilot-shaders.js",
    "assets/plains/fields.webp",
    "assets/plains/cover.bin",
    "assets/plains/surface.bin",
  ]) {
    assert.ok(manifest.includes(JSON.stringify(name)), name);
  }
});
