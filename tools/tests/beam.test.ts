import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { Area, TILE, readBlock, readDistricts } from "../../dashboard/live/beam-area.ts";
import type { Part } from "../../dashboard/live/beam-area.ts";
import { Blocks, SIZE, STRIDE, apart, bridges, cityMesh, dot, footprints, plots, starts, sunAt, sunMatrix } from "../../dashboard/live/beam-model.ts";
import type { City, Vec3 } from "../../dashboard/live/beam-model.ts";
import { BeamScene } from "../../dashboard/live/beam-scene.ts";
import type { Piece } from "../../dashboard/live/beam-scene.ts";
import { LEVELS, MARK_STRIDE, landmarkMesh, readLandmarks } from "../../dashboard/live/landmarks.ts";
import { place } from "../../dashboard/live/streets.ts";
import { engine, needsEngine } from "./engine.ts";

const live = new URL("../../dashboard/live/", import.meta.url);
const file = (name: string) => readFileSync(new URL(name, live));
const bytes = (name: string) => new Uint8Array(file(name)).buffer;
globalThis.fetch = (async (path: string) => new Response(file(path))) as typeof fetch;

/** Both areas with all their tiles, as the page would hold them if it could load everything. */
const AREAS = await Promise.all(
  ["san-diego", "north-county"].map(async (name) => {
    const area = await Area.read(name);
    const tiles = Array.from({ length: area.cols * area.rows }, (_, tile) => tile).filter(area.kind);
    const blocks = await Promise.all(tiles.map((tile) => area.block(tile)));
    return { name, area, tiles, blocks, skyline: await area.districts() };
  })
);
const [south, north] = AREAS;
const signed = (word: number) => (word << 16) >> 16;
/** Where the Python camera has three of the movers on one tile, 100 s in: metres from the middle of its square. */
const PYTHON: { tile: number; middle: [number, number]; movers: [walking: boolean, number: number, there: Vec3][] } = {
  tile: 1545, middle: [9000, -9500],
  movers: [[false, 0, [-3992.63, 3371.28, 3.5]], [false, 20, [-4198.55, 3686.96, 3.71]], [true, 264, [-3295.5, 3642.03, 3.47]]],
};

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

test("the two areas are 43 x 56 km each, meet along one line and hold the places they are named for", () => {
  for (const { area } of AREAS) {
    assert.deepEqual(area.meta.size, [56000, 43000]);
    assert.ok(area.place(...area.meta.base).every((v) => Math.abs(v) < 0.02));
  }
  assert.equal(north.area.meta.up - south.area.meta.up, 43000);
  for (const { area } of AREAS)
    for (const [x, y] of [[0, 0], [28000, 21500], [-28000, -21500], [-9000, 20000]])
      assert.ok(area.place(...area.where(x, y)).every((v, i) => Math.abs(v - [x, y][i]) < 0.01), `${x}, ${y} and back`);
  const [lat, lon] = [32.99, -117.1];
  const [a, b] = AREAS.map(({ area }) => area.place(lat, lon));
  assert.ok(Math.abs(a[0] - b[0]) < 0.02 && Math.abs(a[1] - b[1] - 43000) < 0.02, "the same place in both");
  // The corners the map was asked to reach: San Onofre in the north-west, Otay Ranch in the south-east, and Poway in the east.
  for (const [lat, lon, { area }, other] of [[33.3689, -117.5551, north, south], [32.6243, -116.9673, south, north], [32.9628, -117.0359, south, north]] as const)
    assert.ok(area.has(...area.place(lat, lon)) && !other.area.has(...other.area.place(lat, lon)), `${lat}, ${lon}`);
});

test("the packed city matches its index and stands on San Diego", async () => {
  for (const { name, area, blocks, skyline } of AREAS) {
    const count = (section: keyof City, words: number, parts: City[]) => parts.reduce((sum, city) => sum + city[section].length / words, 0);
    const low = blocks.map(({ part }) => part.city);
    assert.ok(count("prisms", 4, low) > 200000 && count("trees", 4, low) > 1e6 && count("cars", 4, low) > 50000, name);
    assert.ok(count("lights", 3, skyline.map((p) => p.city)) > 50000 && count("lights", 3, low) === 0, name);
    let houses = 0;
    for (const { prisms } of low) for (let i = 0; i < prisms.length; i += 4) if ((prisms[i] >> 8) & 0x7f) houses++;
    assert.ok(houses > 50000, `${houses} pitched roofs in ${name}`);
    const packed = bytes(area.path + "city.bin");
    await assert.rejects(readDistricts(packed.slice(0, 5000), area.meta.size));
    await assert.rejects(readBlock(bytes(area.path + "landmarks.bin"), 0, 0, 0));
  }
});

test("the simulators meet San Diego's towers and its bridge where they stand", needsEngine, () => {
  const parts = south.skyline.flatMap(({ x, y, span, city }) => footprints(engine, city, span, x, y));
  // One America Plaza is 152 m tall and is the tallest building in San Diego.
  const [cx, cy] = south.area.place(32.7156, -117.161);
  const highest = Math.max(...parts.filter(({ ring: [[x, y]] }) => Math.hypot(x - cx, y - cy) < 2000).map((p) => p.top));
  assert.ok(highest > 145 && highest < 175, `tallest point is ${highest} m`);
  // The Coronado Bridge carries its deck about 61 m over the ship channel.
  const deck = parts.filter((p) => p.base > 45 && p.top < 75 && p.ring.every(([x, y]) => x > 9700 && x < 11100 && y < -10600 && south.area.height(x, y) < 2));
  assert.ok(deck.length > 3 && deck.some((p) => p.top > 58), "the bridge deck is missing");
  const { city } = south.skyline.find((part) => part.city.rings.length > 9)!;
  assert.throws(() => footprints(engine, { ...city, rings: city.rings.subarray(1) }), /does not match its index/);
});

test("the ground of each tile joins its neighbours' and the coarse ground", () => {
  for (const { name, area, tiles, blocks } of AREAS) {
    const at = new Map(tiles.map((tile, i) => [tile, blocks[i].heights]));
    let off = 0;
    for (const [tile, z] of at) {
      assert.equal(z.length, 103 * 103);
      const east = tile % area.cols < area.cols - 1 ? at.get(tile + 1) : undefined;
      if (east) for (let row = 0; row < 103; row++) assert.equal(z[row * 103 + 101], east[row * 103 + 1], `${name}: tile ${tile}`);
      const [x, y] = area.middle(tile);
      off = Math.max(off, Math.abs(area.height(x, y) - new Area(name, area.meta, area.coarse).height(x, y)));
    }
    assert.ok(off < 40, `${name}: the coarse ground is ${off} m off`);
  }
});

test("no tile in reach is left out of those looked at for a picture", async () => {
  for (const area of [south.area, await Area.read("florida"), await Area.read("hormuz")]) {
    const all = Array.from({ length: area.cols * area.rows }, (_, tile) => tile),
      [east, north] = area.meta.size.map((v) => v / 2);
    for (let k = 0; k < 24; k++) {
      // Over the middle, an edge, a corner, and outside.
      const eye: Vec3 = [[0, 0.97, -1, 1.1][k % 4] * east, [0, 0.4, 1, -1.05][(k >> 1) % 4] * north, 60 * k * k],
        forward: Vec3 = [Math.sin(k) * 0.8, Math.cos(k) * 0.8, -0.6],
        metres = [800, 6250, 30000][k % 3];
      const near = area.round(eye[0], eye[1], metres + TILE),
        found = new Set(near);
      assert.ok(near.every((tile, i) => !i || tile > near[i - 1]), "row by row");
      for (const tile of all) {
        const [x, y] = area.middle(tile);
        if (apart({ eye, forward }, { x, y, z: 0, reach: 0.6 * TILE }) < metres) assert.ok(found.has(tile), `${area.name}: tile ${tile} from ${eye}`);
      }
    }
  }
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
    assert.ok(!inside(near, SIZE / 2, SIZE / 2, 260, [0, 1]));
    assert.ok(inside(sunMatrix(sunAt(hour), -5, 260, [900, -1200], 300, SIZE), SIZE / 2, SIZE / 2, 260, [2]));
  }
});

test("KestrelBeam sits after the other sims, and the master lights sit left of the survey lanes", () => {
  const page = file("index.html").toString();
  assert.match(page, /data-go="ukraine-sim">Ukraine Sim<\/button>\s*<button data-go="v-bat-sim">V-BAT Sim<\/button>\s*<button data-go="florida-sim">Florida Sim<\/button>\s*<button data-go="hormuz-sim">Hormuz Sim<\/button>\s*<button data-go="kestrelbeam">KestrelBeam</);
  const order = ['</header>', 'id="masterWarning"', 'id="masterCaution"', "Survey lanes</small>"].map((s) => page.indexOf(s));
  assert.deepEqual(order, [...order].sort((a, b) => a - b));
});

test("cars and people are where the Python camera puts them", () => {
  // The first tile of the Python camera's San Diego, 33 across and 27 down, and the numbers of tools/tests/test_city.py.
  const loops = south.blocks[south.tiles.indexOf(PYTHON.tile)].loops;
  const [mx, my] = PYTHON.middle,
    out = new Float32Array(5 * 7000);
  for (const [walking, number, there] of PYTHON.movers) {
    const count = place(loops, walking, 100, [mx, my], 1e4, out);
    const at = Array.from({ length: count }, (_, k) => k).find((k) => out[5 * k + 4] === PYTHON.tile * 1000 + number)!;
    [there[0] + mx, there[1] + my, there[2]].forEach((v, i) => assert.ok(Math.abs(out[5 * at + i] - v) < 0.05, `${out[5 * at + i]} is not ${v}`));
  }
  // Only those near the camera are placed, each keeps its number, and time may run backwards.
  const all = south.blocks.flatMap((block) => block.loops),
    [x, y] = south.area.place(32.7126, -117.158);
  const near = place(all, false, -40, [x, y], 700, out);
  assert.ok(near > 20 && near < 2000, `${near} cars downtown`);
  for (let k = 0; k < near; k++) assert.ok(Math.hypot(out[5 * k] - x, out[5 * k + 1] - y) <= 700);
  assert.equal(new Set(Array.from({ length: near }, (_, k) => out[5 * k + 4])).size, near);
  assert.equal(place(all, false, 0, [x, y], 1e4, new Float32Array(50)), 10);
});

test("both areas' landmarks load, face outwards and leave the drawn city their place", async () => {
  for (const { name, area, skyline } of AREAS) {
    const packed = await readLandmarks(bytes(area.path + "landmarks.bin"));
    const { marks, materials, vertices, indices } = landmarkMesh(packed);
    assert.ok(packed.models.length > 3 && new Set(packed.models.map((m) => m.entry.name)).size === packed.models.length, name);
    assert.equal(vertices.byteLength % MARK_STRIDE, 0);
    const count = vertices.byteLength / MARK_STRIDE,
      places = new Float32Array(vertices);
    assert.ok(indices.every((i) => i < count));
    for (const { middle, radius, levels } of marks) {
      assert.ok(levels.length === LEVELS + 1 && levels.every((v, i) => !i || v >= levels[i - 1]));
      assert.ok(area.has(middle[0], middle[1]) && radius > 1 && radius < 1500, name);
    }
    for (let v = 0; v < count; v += 97) assert.ok([0, 1, 2].every((k) => Math.abs(places[(v * MARK_STRIDE) / 4 + k]) < 29000));
    // The shader divides by a pattern's sizes: windows and curtain walls have four, a lattice two, tiles and planks one.
    const sizes: Record<number, number> = { 2: 4, 3: 4, 4: 1, 8: 1, 9: 2 };
    for (let k = 0; k < materials.length; k += 8)
      assert.ok(materials.slice(k + 4, k + 4 + (sizes[materials[k + 3]] ?? 0)).every((size) => size > 0), `${name}: material ${k / 8} has no size`);
    // The simulator meets blocks in the landmarks' shape. The page draws the models instead.
    let blocks = 0;
    for (const { city } of skyline) for (let i = 0; i < city.prisms.length; i += 4) blocks += Number((city.prisms[i] & 0x80) > 0);
    assert.ok(blocks > 10, `${name}: ${blocks} blocks`);
    const { city, span } = skyline.find(({ city }) => city.prisms.some((w, i) => i % 4 === 0 && w & 0x80))!;
    const seen = { ...city, prisms: city.prisms.map((w, i) => (i % 4 === 0 ? w & ~0x80 : w)) };
    assert.ok(cityMesh(city, () => 0, span).count < cityMesh(seen, () => 0, span).count);
  }
  const names = await Promise.all(AREAS.map(async ({ area }) => (await readLandmarks(bytes(area.path + "landmarks.bin"))).models.map((m) => m.entry.name)));
  for (const name of ["USS Midway", "Scripps Pier", "Geisel Library"]) assert.ok(names[0].some((n) => n.includes(name)), name);
  for (const name of ["Oceanside Pier", "San Onofre"]) assert.ok(names[1].some((n) => n.includes(name)), name);
});

test("no part of a building floats: each stands on the ground or on the part below it", () => {
  for (const { name, area, blocks, skyline } of AREAS) {
    // What bears a part may lie in the file of another tile. Parts by the square of 2 km round them.
    const near = new Map<string, { part: Part; solid: Blocks }[]>();
    const key = (x: number, y: number) => `${Math.floor(x / 2000)},${Math.floor(y / 2000)}`;
    const all = [...blocks.map((b) => b.part), ...skyline].map((part) => ({ part, solid: new Blocks(part.city, part.span) }));
    for (const one of all) near.set(key(one.part.x, one.part.y), [...(near.get(key(one.part.x, one.part.y)) ?? []), one]);
    const over = (x: number, y: number) =>
      [-2000, 0, 2000].flatMap((dx) => [-2000, 0, 2000].flatMap((dy) => near.get(key(x + dx, y + dy)) ?? [])).flatMap(({ part, solid }) => solid.parts(x - part.x, y - part.y));
    const floating: string[] = [];
    let raised = 0;
    for (const { part: { x: mx, y: my, span, city } } of all) {
      const from = starts(city);
      for (let k = 0; k < city.prisms.length / 4; k++) {
        if (city.prisms[4 * k] & 0x80) continue; // a landmark's stand-in, which is not drawn
        const base = signed(city.prisms[4 * k + 2]) / 10,
          n = city.rings[from[3 * k]],
          first = from[3 * k + 1];
        const ring = Array.from({ length: n }, (_, i) => [mx + (city.points[2 * (first + i)] / 65535 - 0.5) * span, my + (0.5 - city.points[2 * (first + i) + 1] / 65535) * span]);
        const [x, y] = [0, 1].map((axis) => ring.reduce((sum, p) => sum + p[axis], 0) / n);
        if (base <= Math.max(...ring.map(([x, y]) => area.height(x, y)), area.height(x, y)) + 2) continue; // the page takes its walls down to the ground
        raised++;
        const under = [[x, y], ...ring.map(([a, b]) => [a + (x - a) * 0.15, b + (y - b) * 0.15])];
        const held = under.some(([a, b]) => over(a, b).some(([low, top]) => low < base - 0.2 && top >= base - 0.5));
        if (!held) floating.push(`${name}: a part at ${x.toFixed()}, ${y.toFixed()} starts at ${base} m with nothing below`);
      }
    }
    assert.ok(raised > 0 && floating.length === 0, `${floating.length} of ${raised} raised parts float. ${floating.slice(0, 5).join("; ")}`);
  }
});

test("an area comes whole: the photos of every tile, and each low building, tree and car in the file of its own tile", () => {
  for (const { name, area, tiles, blocks, skyline } of AREAS) {
    for (const tile of tiles) {
      const [col, row] = [tile % area.cols, Math.floor(tile / area.cols)];
      for (const url of [area.file("far", col, row), area.file("mid", col >> 2, row >> 2), ...(area.kind(tile) === 2 ? [area.file("photo", col, row)] : [])]) assert.ok(existsSync(new URL(url, live)), url);
    }
    blocks.forEach(({ part: { city, span, x, y } }, i) => {
      const own = (places: Uint16Array, k: number) => [0, 1].every((axis) => Math.abs((places[k + axis] / 65535 - 0.5) * span) < TILE / 2 + 0.1);
      for (const records of [city.trees, city.cars]) for (let k = 0; k < records.length; k += 4) assert.ok(own(records, k), `${name}: tile ${tiles[i]} at ${x}, ${y}`);
      for (let k = 0; k < city.prisms.length; k += 4) assert.ok(signed(city.prisms[k + 3]) - signed(city.prisms[k + 2]) <= 141);
    });
    // The pieces that go to the graphics card add up to the whole.
    for (const { city, span } of skyline.slice(0, 40)) {
      const from = starts(city),
        found = plots(city, span, 1000),
        seen = found.flatMap((plot) => plot.prisms);
      assert.equal(new Set(seen).size, seen.length);
      const triangles = found.reduce((sum, { prisms }) => sum + cityMesh(city, () => 0, span, prisms, from).count, 0);
      assert.equal(triangles + cityMesh(bridges(city), () => 0, span, undefined, from).count, cityMesh(city, () => 0, span).count);
    }
  }
});

test("the site stays within what its hosts take", () => {
  for (const { name, area } of AREAS) {
    assert.ok(file(area.path + "whole.webp").length < 6e6, name);
    assert.ok(file(area.path + "whole-small.webp").length < 5e5, name);
    for (const what of ["city.bin", "landmarks.bin"]) assert.ok(file(area.path + what).length < 25 * 2 ** 20, `${name}/${what}`); // Cloudflare's limit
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
    marks: pieces, shares: [], quarters: [], shaded: { x: 0, y: 0, half: 4000 }, fresh: false, cast: 0, shadowsStale: false,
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
