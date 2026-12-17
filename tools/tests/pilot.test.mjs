import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { gunzipSync } from "node:zlib";
import { CELLS, HALF, STEP, WIDTH, Plains, starts, cameraPose } from "../../dashboard/live/pilot-model.mjs";

const live = new URL("../../dashboard/live/", import.meta.url);
const file = (name) => readFileSync(new URL(name, live));
const read = (name) => gunzipSync(file("assets/plains/" + name + ".bin"));
const bytes = read("surface");
const map = new Plains(new Int16Array(bytes.buffer, bytes.byteOffset, bytes.length / 2), read("cover"));

test("A tilted FPV mount turns with a banked quad", () => {
  const body = { mode: "fpv", yaw: 0, pitch: 0, roll: 0 };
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
  ]) {
    const i = 2500,
      j = 2500;
    const cover = new Uint8Array(map.cover.length);
    cover[5000 * j + i] = kind;
    const t = new Plains(map.z, cover);
    const obj = t.object(i, j);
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
  const manifest = file("offline.js").toString();
  for (const name of [
    "pilot.html",
    "pilot.css",
    "pilot.js",
    "pilot-hud.js",
    "pilot-model.mjs",
    "pilot-scene.js",
    "pilot-shaders.js",
    "assets/plains/fields.webp",
    "assets/plains/cover.bin",
    "assets/plains/surface.bin",
  ]) {
    assert.ok(manifest.includes(JSON.stringify(name)), name);
  }
});
