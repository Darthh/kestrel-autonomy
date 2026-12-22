import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { SIZE, STRIDE, cityMesh, dot, sunAt, sunMatrix, unpack } from "../../dashboard/live/beam-model.ts";
import type { City, CityMeta, Vec3 } from "../../dashboard/live/beam-model.ts";
import { FieldSite } from "../../dashboard/live/geography.ts";

const file = (name: string) => readFileSync(new URL("../../dashboard/live/" + name, import.meta.url));
const bytes = (name: string) => new Uint8Array(file(name)).buffer;
const folder = "assets/beam/san-diego/";
const meta: CityMeta = JSON.parse(file(folder + "site.json").toString());
const city = unpack(bytes(folder + "city.bin"), meta.counts);
const site = new FieldSite(folder, meta, new Int16Array(bytes(folder + "height.i16")));

/** Corners of a mesh in metres, with each vertex's facing and seed. */
function corners(mesh: ReturnType<typeof cityMesh>) {
  const view = new DataView(mesh.data.buffer, mesh.data.byteOffset);
  return Array.from({ length: mesh.count }, (_, i) => {
    const o = i * STRIDE;
    return {
      at: [
        (view.getUint16(o, true) / 65535 - 0.5) * SIZE,
        (0.5 - view.getUint16(o + 2, true) / 65535) * SIZE,
        view.getInt16(o + 4, true) / 10,
      ] as Vec3,
      facing: view.getUint8(o + 14),
      seed: view.getUint8(o + 15),
    };
  });
}

test("a block becomes four outward walls and a roof", () => {
  // 100 m x 50 m, listed the way the builder writes it: x east, y south, 10 m tall on ground at -1 m.
  const q = (m: number) => Math.round((m / SIZE) * 65535);
  const none = new Uint16Array(0);
  const block: City = {
    prisms: Uint16Array.of(1, 2, 65536 - 10, 90),
    rings: Uint16Array.of(4),
    points: Uint16Array.of(q(2500), q(2500), q(2600), q(2500), q(2600), q(2550), q(2500), q(2550)),
    triangles: Uint16Array.of(0, 1, 2, 0, 2, 3),
    trees: none, lights: none, decks: none, deckPoints: none,
  };
  const points = corners(cityMesh(block, () => 0));
  assert.equal(points.length, 4 * 6 + 2 * 3);
  const middle = [50, -25];
  for (const { at, facing } of points.filter((p) => p.facing !== 255)) {
    const angle = (facing / 254) * 2 * Math.PI;
    const out = Math.cos(angle) * (at[0] - middle[0]) + Math.sin(angle) * (at[1] - middle[1]);
    assert.ok(out > 20, "a wall faces into the building");
  }
  assert.deepEqual([...new Set(points.map((p) => p.at[2]))].sort((a, b) => a - b), [-1, 9]);
  assert.ok(points.filter((p) => p.facing === 255).every((p) => p.at[2] === 9));
});

test("the packed city matches its index and stands on San Diego", () => {
  const [lat, lng] = site.latLng(SIZE / 2, SIZE / 2);
  const [w, s, e, n] = meta.bounds3857;
  const R = 6378137;
  assert.ok(Math.abs((lng * Math.PI * R) / 180 - e) < 1.5 && Math.abs(R * Math.asinh(Math.tan((lat * Math.PI) / 180)) - n) < 1.5);
  assert.ok(w < e && s < n);
  assert.ok(meta.counts.prisms > 9000 && meta.counts.trees > 5000 && meta.counts.lights > 3000);
  const points = corners(cityMesh(city, (x, y) => site.ground(y, x) ?? 0));
  const highest = points.reduce((a, b) => (b.at[2] > a.at[2] ? b : a));
  // One America Plaza is 152 m tall and is the tallest building in San Diego.
  assert.ok(highest.at[2] > 145 && highest.at[2] < 165, `tallest point is ${highest.at[2]} m`);
  // The Coronado Bridge carries its deck about 61 m over the ship channel.
  const deck = points.filter((p) => p.seed === 0 && p.facing === 255 && (site.ground(p.at[1], p.at[0]) ?? 99) < 2);
  assert.ok(deck.some((p) => p.at[2] > 58), "the bridge deck is missing");
  assert.throws(() => unpack(bytes(folder + "height.i16"), meta.counts), /city data|City data/);
});

test("the sun rises in the east, stands in the south at noon and fills the shadow map", () => {
  for (const hour of [6.5, 9, 12, 15, 17.5]) assert.ok(Math.abs(dot(sunAt(hour), sunAt(hour)) - 1) < 1e-9);
  assert.ok(sunAt(7)[0] > 0.9 && sunAt(17)[0] < -0.9);
  assert.ok(sunAt(12)[1] < 0 && Math.abs(sunAt(12)[0]) < 1e-9);
  assert.ok(sunAt(5)[2] < 0 && sunAt(20)[2] < 0);
  for (const hour of [7, 12, 16]) {
    const m = sunMatrix(sunAt(hour), -5, 260);
    for (const x of [-2500, 2500]) for (const y of [-2500, 2500]) for (const z of [-5, 260])
      for (const row of [0, 1, 2])
        assert.ok(Math.abs(m[row] * x + m[4 + row] * y + m[8 + row] * z + m[12 + row]) <= 1.0001);
  }
});

test("KestrelBeam sits after Drone Simulator, and the master lights sit left of the survey lanes", () => {
  const page = file("index.html").toString();
  assert.match(page, /data-go="drone-simulator">Drone Simulator<\/button>\s*<button data-go="kestrelbeam">KestrelBeam</);
  const order = ['</header>', 'id="masterWarning"', 'id="masterCaution"', "Survey lanes</small>"].map((s) => page.indexOf(s));
  assert.deepEqual(order, [...order].sort((a, b) => a - b));
});
