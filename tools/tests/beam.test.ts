import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { Blocks, SIZE, STRIDE, apart, bridges, cityMesh, dot, footprints, plots, starts, sunAt, sunMatrix, unpack, unpackBlock } from "../../dashboard/live/beam-model.ts";
import type { City, CityMeta, Vec3 } from "../../dashboard/live/beam-model.ts";
import { BeamScene } from "../../dashboard/live/beam-scene.ts";
import type { Piece } from "../../dashboard/live/beam-scene.ts";
import { FieldSite } from "../../dashboard/live/geography.ts";
import { LEVELS, MARK_STRIDE, landmarkMesh, readLandmarks } from "../../dashboard/live/landmarks.ts";
import { place, readStreets } from "../../dashboard/live/streets.ts";

const file = (name: string) => readFileSync(new URL("../../dashboard/live/" + name, import.meta.url));
const bytes = (name: string) => new Uint8Array(file(name)).buffer;
const folder = "assets/beam/san-diego/";
const meta: CityMeta = JSON.parse(file(folder + "site.json").toString());
const city = unpack(bytes(folder + "city.bin"), meta.counts);
const site = new FieldSite(folder, meta, new Int16Array(bytes(folder + "height.i16")));

/** The photo tiles as their files are called, row by row. */
const tileNames = (tiles: number) => Array.from({ length: tiles * tiles }, (_, i) => Math.floor(i / tiles).toString(16) + (i % tiles).toString(16));
/** Every area, the five of the station and the two wide ones that only KestrelBeam opens. */
const AREAS = ["san-diego", "mission-bay", "la-jolla", "miramar", "oceanside", "san-diego-wide", "la-jolla-wide"];
function area(name: string) {
  const at = `assets/beam/${name}/`,
    meta: CityMeta = JSON.parse(file(at + "site.json").toString()),
    { size = SIZE, tiles = 7 } = meta;
  // What a wide area keeps in a file for each photo tile comes back together here.
  const near = size > SIZE ? tileNames(tiles).map((tile) => unpackBlock(bytes(`${at}block-${tile}.bin`))) : [];
  const parts = [unpack(bytes(at + "city.bin"), meta.counts), ...near];
  const words = Object.fromEntries(
    Object.keys(meta.counts).map((name) => {
      const all = parts.map((part) => part[name as keyof City]),
        joined = new Uint16Array(all.reduce((sum, words) => sum + words.length, 0));
      let at = 0;
      for (const words of all) (joined.set(words, at), (at += words.length));
      return [name, joined];
    })
  ) as City;
  return { at, meta, size, tiles, words, near, site: new FieldSite(at, meta, new Int16Array(bytes(at + "height.i16"))) };
}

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
    trees: none, lights: none, cars: none, decks: none, deckPoints: none,
  };
  const points = corners(cityMesh(block, () => 0));
  assert.equal(points.length, 4 * 6 + 2 * 3);
  const middle = [2550 - SIZE / 2, SIZE / 2 - 2525];
  for (const { at, facing } of points.filter((p) => p.facing !== 255)) {
    const angle = (facing / 254) * 2 * Math.PI;
    const out = Math.cos(angle) * (at[0] - middle[0]) + Math.sin(angle) * (at[1] - middle[1]);
    assert.ok(out > 20, "a wall faces into the building");
  }
  // The walls carry on 0.9 m above the flat roof as a parapet.
  assert.deepEqual([...new Set(points.map((p) => p.at[2]))].sort((a, b) => a - b), [-1, 9, 9.9]);
  assert.ok(points.filter((p) => p.facing === 255).every((p) => p.at[2] === 9));
});

test("a house with a rise gets a hipped roof that sheds water outwards", () => {
  // 16 m x 10 m with 3 m walls, and a ridge 2 m above them along the long side.
  const q = (m: number) => Math.round((m / SIZE) * 65535);
  const none = new Uint16Array(0);
  const house: City = {
    prisms: Uint16Array.of(1 | (20 << 8), 0, 0, 30),
    rings: Uint16Array.of(4),
    points: Uint16Array.of(q(3000), q(3000), q(3016), q(3000), q(3016), q(3010), q(3000), q(3010)),
    triangles: none, trees: none, lights: none, cars: none, decks: none, deckPoints: none,
  };
  const points = corners(cityMesh(house, () => 0));
  const roof = points.slice(4 * 6);
  assert.equal(roof.length, 2 * 6 + 2 * 3);
  const ridge = roof.filter((p) => p.at[2] === 5);
  assert.ok(ridge.length > 0 && roof.every((p) => p.at[2] === 3 || p.at[2] === 5));
  const middle = [3008 - SIZE / 2, SIZE / 2 - 3005];
  // The ridge runs east to west, and stops 5 m short of each end.
  for (const { at } of ridge) assert.ok(Math.abs(at[1] - middle[1]) < 0.2 && Math.abs(Math.abs(at[0] - middle[0]) - 3) < 0.2);
  for (let i = 0; i < roof.length; i += 3) {
    const angle = (roof[i].facing / 254) * 2 * Math.PI;
    const low = roof.slice(i, i + 3).filter((p) => p.at[2] === 3);
    const out = Math.max(...low.map((p) => Math.cos(angle) * (p.at[0] - middle[0]) + Math.sin(angle) * (p.at[1] - middle[1])));
    assert.ok(out > 4.5, "a roof face slopes towards the ridge");
  }
});

test("the packed city matches its index and stands on San Diego", () => {
  const [lat, lng] = site.latLng(SIZE / 2, SIZE / 2);
  const [w, s, e, n] = meta.bounds3857;
  const R = 6378137;
  assert.ok(Math.abs((lng * Math.PI * R) / 180 - e) < 1.5 && Math.abs(R * Math.asinh(Math.tan((lat * Math.PI) / 180)) - n) < 1.5);
  assert.ok(w < e && s < n);
  assert.ok(meta.counts.prisms > 25000 && meta.counts.trees > 50000 && meta.counts.lights > 10000 && meta.counts.cars > 5000);
  let houses = 0;
  for (let i = 0; i < city.prisms.length; i += 4) if ((city.prisms[i] >> 8) & 0x7f) houses++;
  assert.ok(houses > 7000, `${houses} pitched roofs`);
  for (let i = 0; i < 49; i++)
    for (const kind of ["photo", "far"]) assert.ok(existsSync(new URL(`../../dashboard/live/${folder}${kind}-${Math.floor(i / 7)}${i % 7}.webp`, import.meta.url)));
  const points = corners(cityMesh(city, (x, y) => site.ground(y, x) ?? 0));
  const highest = points.reduce((a, b) => (b.at[2] > a.at[2] ? b : a));
  // One America Plaza is 152 m tall and is the tallest building in San Diego.
  assert.ok(highest.at[2] > 145 && highest.at[2] < 165, `tallest point is ${highest.at[2]} m`);
  // The Coronado Bridge carries its deck about 61 m over the ship channel.
  const deck = footprints(city).filter((p) => p.base > 45 && p.top < 75 && p.ring.every(([x, y]) => x > 400 && x < 1700 && y < -900 && (site.ground(y, x) ?? 99) < 2));
  assert.ok(deck.length > 3 && deck.some((p) => p.top > 58), "the bridge deck is missing");
  assert.throws(() => unpack(bytes(folder + "height.i16"), meta.counts), /city data|City data/);
});

test("the sun rises in the east, stands in the south at noon and fills the shadow map", () => {
  for (const hour of [6.5, 9, 12, 15, 17.5]) assert.ok(Math.abs(dot(sunAt(hour), sunAt(hour)) - 1) < 1e-9);
  assert.ok(sunAt(7)[0] > 0.9 && sunAt(17)[0] < -0.9);
  assert.ok(sunAt(12)[1] < 0 && Math.abs(sunAt(12)[0]) < 1e-9);
  assert.ok(sunAt(5)[2] < 0 && sunAt(20)[2] < 0);
  for (const hour of [7, 12, 16]) {
    const m = sunMatrix(sunAt(hour), -5, 260);
    const inside = (m: Float32Array, x: number, y: number, z: number, rows: number[]) =>
      rows.every((row) => Math.abs(m[row] * x + m[4 + row] * y + m[8 + row] * z + m[12 + row]) <= 1.0001);
    for (const x of [-SIZE / 2, SIZE / 2]) for (const y of [-SIZE / 2, SIZE / 2]) for (const z of [-5, 260])
      assert.ok(inside(m, x, y, z, [0, 1, 2]));
    // The close map covers its own square, but keeps the depth of the whole city for tall neighbours.
    const near = sunMatrix(sunAt(hour), -5, 260, [900, -1200], 300);
    for (const x of [600, 1200]) for (const y of [-1500, -900]) for (const z of [-5, 260]) assert.ok(inside(near, x, y, z, [0, 1, 2]));
    assert.ok(inside(near, SIZE / 2, SIZE / 2, 260, [2]) && !inside(near, SIZE / 2, SIZE / 2, 260, [0, 1]));
  }
});

test("KestrelBeam sits after Drone Simulator, and the master lights sit left of the survey lanes", () => {
  const page = file("index.html").toString();
  assert.match(page, /data-go="drone-simulator">Drone Simulator<\/button>\s*<button data-go="kestrelbeam">KestrelBeam</);
  const order = ['</header>', 'id="masterWarning"', 'id="masterCaution"', "Survey lanes</small>"].map((s) => page.indexOf(s));
  assert.deepEqual(order, [...order].sort((a, b) => a - b));
});

test("cars and people are where the Python camera puts them", () => {
  const loops = readStreets(bytes(folder + "streets.bin"));
  const out = new Float32Array(5 * 7000);
  // The same numbers as tools/tests/test_city.py.
  for (const [walking, number, there] of [
    [false, 0, [1030.43, -1270.02, 2.96]],
    [false, 5000, [146.59, -66.35, 3.57]],
    [true, 900, [742.79, 516.9, 20.39]],
  ] as [boolean, number, number[]][]) {
    const count = place(loops, walking, 100, [0, 0], 1e4, out);
    const at = Array.from({ length: count }, (_, k) => k).find((k) => out[5 * k + 4] === number)!;
    there.forEach((v, i) => assert.ok(Math.abs(out[5 * at + i] - v) < 0.05, `${out[5 * at + i]} is not ${v}`));
  }
  // Only those near the camera are placed, each keeps its number, and time may run backwards.
  const near = place(loops, false, -40, [0, 0], 500, out);
  assert.ok(near > 20 && near < 2000);
  for (let k = 0; k < near; k++) assert.ok(Math.hypot(out[5 * k], out[5 * k + 1]) <= 500);
  assert.equal(new Set(Array.from({ length: near }, (_, k) => out[5 * k + 4])).size, near);
  assert.equal(place(loops, false, 0, [0, 0], 1e4, new Float32Array(50)), 10);
  assert.throws(() => readStreets(bytes(folder + "streets.bin").slice(0, -8)));
});

test("every area's landmarks load, face outwards and leave the drawn city their place", async () => {
  for (const name of AREAS) {
    const { at, size, words } = area(name);
    const packed = await readLandmarks(bytes(at + "landmarks.bin"));
    const { marks, materials, vertices, indices } = landmarkMesh(packed);
    assert.ok(packed.models.length > 0 && new Set(packed.models.map((m) => m.entry.name)).size === packed.models.length, name);
    assert.equal(vertices.byteLength % MARK_STRIDE, 0);
    const count = vertices.byteLength / MARK_STRIDE,
      places = new Float32Array(vertices);
    assert.ok(indices.every((i) => i < count));
    for (const { middle, radius, levels } of marks) {
      assert.ok(levels.length === LEVELS + 1 && levels.every((v, i) => !i || v >= levels[i - 1]));
      assert.ok(Math.abs(middle[0]) < size / 2 && Math.abs(middle[1]) < size / 2 && radius > 1 && radius < 1500, name);
    }
    for (let v = 0; v < count; v += 97) assert.ok([0, 1, 2].every((k) => Math.abs(places[(v * MARK_STRIDE) / 4 + k]) < size * 0.625));
    // The shader divides by a pattern's sizes: windows and curtain walls have four, a lattice two, tiles and planks one.
    const sizes: Record<number, number> = { 2: 4, 3: 4, 4: 1, 8: 1, 9: 2 };
    for (let k = 0; k < materials.length; k += 8)
      assert.ok(materials.slice(k + 4, k + 4 + (sizes[materials[k + 3]] ?? 0)).every((size) => size > 0), `${name}: material ${k / 8} has no size`);
    // The simulator meets blocks in the landmarks' shape. The page draws the models instead.
    let blocks = 0;
    for (let i = 0; i < words.prisms.length; i += 4) blocks += Number((words.prisms[i] & 0x80) > 0);
    assert.ok(blocks > 10, `${name}: ${blocks} blocks`);
    const seen = { ...words, prisms: words.prisms.map((w, i) => (i % 4 === 0 ? w & ~0x80 : w)) };
    assert.ok(cityMesh(words, () => 0, size).count < cityMesh(seen, () => 0, size).count);
  }
});

test("no part of a building floats: each stands on the ground or on the part below it", () => {
  for (const name of AREAS) {
    const { size, words, site } = area(name);
    const blocks = new Blocks(words, size),
      from = starts(words);
    const floating: string[] = [];
    let raised = 0;
    for (let k = 0; k < words.prisms.length / 4; k++) {
      if (words.prisms[4 * k] & 0x80) continue; // a landmark's stand-in, which is not drawn
      const base = ((words.prisms[4 * k + 2] << 16) >> 16) / 10;
      const n = words.rings[from[3 * k]],
        first = from[3 * k + 1];
      const ring = Array.from({ length: n }, (_, i) => [(words.points[2 * (first + i)] / 65535 - 0.5) * size, (0.5 - words.points[2 * (first + i) + 1] / 65535) * size]);
      const [x, y] = [0, 1].map((axis) => ring.reduce((sum, p) => sum + p[axis], 0) / n);
      if (base <= Math.max(...ring.map(([x, y]) => site.ground(y, x) ?? -99), site.ground(y, x) ?? -99) + 2) continue; // the page takes its walls down to the ground
      raised++;
      const under = [[x, y], ...ring.map(([a, b]) => [a + (x - a) * 0.15, b + (y - b) * 0.15])];
      const held = under.some(([a, b]) => blocks.parts(a, b).some(([low, top]) => low < base - 0.2 && top >= base - 0.5));
      if (!held) floating.push(`${name}: a part at ${x.toFixed()}, ${y.toFixed()} starts at ${base} m with nothing below`);
    }
    assert.ok(raised > 0 && floating.length === 0, `${floating.length} of ${raised} raised parts float. ${floating.slice(0, 5).join("; ")}`);
  }
});

test("a wide area comes whole: every photo tile, and every building in just one of its blocks", () => {
  for (const [name, size] of [["san-diego-wide", 20000], ["la-jolla-wide", 16000]] as const) {
    const { at, meta, tiles, words, near } = area(name);
    assert.equal(meta.size, size);
    for (const tile of tileNames(tiles))
      for (const kind of ["photo", "far"]) assert.ok(existsSync(new URL(`../../dashboard/live/${at}${kind}-${tile}.webp`, import.meta.url)));
    // The page opens with the tall buildings. Each low one, tree and parked car waits in the file of its own tile.
    assert.ok(meta.counts.prisms < 0.2 * (words.prisms.length / 4) && meta.counts.trees === 0 && meta.counts.cars === 0);
    near.forEach(({ prisms, rings, points, trees, cars }, tile) => {
      const home = (places: Uint16Array, i: number) => [1, 0].reduce((sum, k) => sum * tiles + Math.min(tiles - 1, Math.floor((places[i + k] * tiles) / 65535)), 0);
      for (const records of [trees, cars]) for (let i = 0; i < records.length; i += 4) assert.equal(home(records, i), tile);
      let ring = 0,
        point = 0;
      for (let i = 0; i < prisms.length; i += 4) {
        assert.ok(((prisms[i + 3] << 16) >> 16) - ((prisms[i + 2] << 16) >> 16) <= 140 && home(points, 2 * point) === tile);
        for (let n = prisms[i] & 0x7f; n--; ) point += rings[ring++];
      }
    });
    const found = plots(words, size, 1000),
      from = starts(words);
    const seen = found.flatMap((plot) => plot.prisms);
    assert.equal(new Set(seen).size, seen.length);
    let triangles = 0;
    for (const { prisms } of found) triangles += cityMesh(words, () => 0, size, prisms, from).count;
    // What is left over in the whole mesh is the bridges.
    const decks = cityMesh(bridges(words), () => 0, size, undefined, from).count;
    assert.ok(decks > 1000, `${name} has its bridges`);
    assert.equal(triangles + decks, cityMesh(words, () => 0, size).count);
  }
});

test("every area has a small picture of the whole square to show first", () => {
  for (const name of AREAS) {
    assert.ok(file(`assets/beam/${name}/whole.webp`).length < 5e6, name);
    assert.ok(file(`assets/beam/${name}/whole-small.webp`).length < 5e5, name);
  }
});

test("what lies ahead is built first, and what is left behind is freed", () => {
  const north: Vec3 = [0, 1, 0],
    ball = (y: number) => ({ x: 0, y, z: 0, reach: 0 });
  assert.equal(apart({ eye: [0, 0, 0], forward: north }, ball(1000)), 1000);
  assert.equal(apart({ eye: [0, 0, 0], forward: north }, ball(-1000)), 2000);

  const built: string[] = [],
    freed: string[] = [];
  const piece = (name: string, y: number, limit = 5000): Piece => ({ ...ball(y), limit, seen: 0, build: () => (built.push(name), { vao: name, buffers: [], count: 3 }) });
  const pieces = [piece("behind", -2000), piece("far ahead", 9000), piece("skyline", -9000, Infinity), piece("ahead", 3000), piece("too far behind", -3000)];
  // The streaming needs only this much of a scene, and no graphics card.
  const scene: BeamScene = Object.assign(Object.create(BeamScene.prototype), {
    base: { pieces }, quarters: [], shaded: { x: 0, y: 0, half: 4000 }, fresh: false, cast: 0, shadowsStale: false,
    gl: { deleteVertexArray: (name: string) => freed.push(name) },
  });
  while (scene.build({ eye: [0, 0, 0], forward: north }, 1000));
  assert.deepEqual(built, ["ahead", "behind", "skyline"]);
  assert.ok(scene.shadowsStale, "their shadows are drawn");
  // Eight kilometres on, the first two have gone out of reach. They stay for a while in case the camera comes back.
  while (scene.build({ eye: [0, 8000, 0], forward: north }, 2000));
  assert.deepEqual([built.slice(3), freed], [["far ahead"], []]);
  while (scene.build({ eye: [0, 8000, 0], forward: north }, 9000));
  assert.deepEqual(freed.sort(), ["ahead", "behind"]);
});
