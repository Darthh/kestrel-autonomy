// KestrelBeam's roads, freeway traffic and what stands along them.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { Area } from "../../dashboard/live/beam-area.ts";
import { CELL, Solid, TRACE, boardSize, drive, hang, lots, ribbonMesh, solids, streams } from "../../dashboard/live/beam-detail.ts";
import type { Detail } from "../../dashboard/live/beam-detail.ts";
import { CONCRETE, STEEL } from "../../dashboard/live/beam-near.ts";
import { MARK_STRIDE, readLandmarks } from "../../dashboard/live/landmarks.ts";

const live = new URL("../../dashboard/live/", import.meta.url);
globalThis.fetch = (async (path: string) => new Response(readFileSync(new URL(path, live)))) as typeof fetch;
const models = async (name: string) => readLandmarks(new Uint8Array(readFileSync(new URL("assets/beam/" + name, live))).buffer);
const props = await models("props.bin");

/** Every tile's detail in both areas. */
const TILES = (
  await Promise.all(
    ["san-diego", "north-county"].map(async (name) => {
      const area = await Area.read(name);
      const tiles = Array.from({ length: area.cols * area.rows }, (_, tile) => tile).filter(area.kind);
      return Promise.all(tiles.map(async (tile) => ({ name, tile, middle: area.middle(tile), detail: await area.detail(tile) })));
    })
  )
).flat();

/** A ribbon as the builder writes it: points in metres east and north of the tile's middle. */
function strip(kind: number, lanes: number, points: [number, number][], start = 0, left = 5, right = 5): Pick<Detail, "areas" | "ribbons" | "points" | "levels"> {
  const q = (v: number) => Math.round((v / 2000 + 0.5) * 65535);
  return {
    areas: new Uint16Array(0),
    ribbons: Uint16Array.of(points.length, kind + 16 * lanes, 50 * left, 50 * right, 80 * start),
    points: Uint16Array.from(points.flatMap(([x, y]) => [q(x), q(-y)])),
    levels: new Uint16Array(0),
  };
}

test("every tile's roads and things lie on it or just beyond", () => {
  assert.ok(TILES.length > 2500);
  for (const { name, tile, middle, detail } of TILES) {
    const where = `${name} ${tile}`,
      { ribbons, points, things, stands } = detail;
    let count = 0;
    for (let i = 0; i < ribbons.length; i += 5) {
      assert.ok(ribbons[i] >= 2 && (ribbons[i + 1] & 15) > 0, where);
      count += ribbons[i];
    }
    assert.equal(count, points.length / 2, where);
    for (let i = 0; i < things.length; i += 5) assert.ok(Math.abs(things[i] - middle[0]) <= 500.1 && Math.abs(things[i + 1] - middle[1]) <= 500.1, where);
    assert.equal(stands.reduce((sum, stand) => sum + stand.count, 0), things.length / 5, where);
    for (const { prop, x, y, first } of stands) {
      assert.ok(prop < props.models.length, where);
      assert.ok(Math.abs(things[5 * first] - x) <= CELL / 2 && Math.abs(things[5 * first + 1] - y) <= CELL / 2, where);
    }
  }
});

test("the props and the areas' landmarks share one table of materials", async () => {
  // The page reads the area's. Florida Sim alone has the props that came with it, whose paints stand at the table's end.
  for (const name of ["san-diego", "north-county"]) {
    const { materials } = await models(name + "/landmarks.bin");
    assert.deepEqual(materials, props.materials.slice(0, materials.length));
    for (const { detail } of TILES.filter((tile) => tile.name === name)) for (const { prop } of detail.stands) assert.ok(prop <= props.models.findIndex(({ entry }) => entry.name === "semi"));
  }
  assert.deepEqual((await models("florida/landmarks.bin")).materials, props.materials);
  assert.deepEqual(props.materials[CONCRETE].slice(0, 3), [176, 174, 168]);
  assert.deepEqual(props.materials[STEEL].slice(0, 3), [150, 155, 160]);
  assert.ok(props.models.some(({ entry }) => entry.name === "semi"));
});

test("a ribbon knows how far each spot is across and along it", () => {
  const { mesh, raised } = ribbonMesh(strip(9, 4, [[-100, 20], [0, 20], [100, 20]], 30));
  assert.equal(raised, mesh.length / TRACE);
  for (let o = 0; o < mesh.length; o += TRACE) {
    const [x, y, across, along, turn, code] = mesh.subarray(o, o + TRACE);
    assert.ok(Math.abs(across - (20 - y)) < 0.05); // south is to the right of a road east
    assert.ok(Math.abs(along - (130 + x)) < 0.05);
    assert.ok(Math.abs(turn) < 1e-3);
    assert.equal(code, 9 + 64);
  }
});

test("freeway traffic runs on from one stretch to the next", () => {
  const flat = () => 7,
    [west, east] = [strip(9, 3, [[-400, 0], [-200, 0], [0, 0]], 700), strip(9, 3, [[0, 0], [400, 0]], (700 + 400) % 780.288)].map((part) => streams(part, 0, 0, flat)[0]);
  /** All vehicles at a time by lane, those with the largest x last. */
  const at = (seconds: number) => {
    const seen: { x: number; lane: number; looks: number }[] = [];
    for (const part of [west, east])
      drive(part, seconds, 0, 0, (x, y, z, turn, looks) => {
        assert.equal(z, 7);
        assert.ok(Math.abs(turn) < 1e-6);
        seen.push({ x, lane: Math.round(1 - y / 3.66), looks });
      });
    return seen;
  };
  const before = at(5000),
    after = at(5001);
  assert.ok(before.length > 15);
  for (const { x, lane, looks } of before) {
    const next = x + 31 - 1.7 * lane; // the left lane is the fastest
    if (next < 399) assert.ok(after.some((car) => car.lane === lane && Math.abs(car.x - next) < 0.05 && car.looks === looks), `${x} in lane ${lane}`);
  }
});

test("cars stand in the marked places, across the row", () => {
  const { places, stands } = lots(strip(2, 0, [[-200, 0], [200, 0]], 0, 0, 5), 0, 0, () => 3);
  const count = places.length / 5;
  assert.ok(count > 60 && count < 120);
  assert.equal(stands.reduce((sum, stand) => sum + stand.count, 0), count);
  for (let i = 0; i < places.length; i += 5) {
    assert.ok(Math.abs(places[i + 1] + 2.5) < 0.05 && places[i + 2] === 3);
    assert.ok(Math.abs(Math.abs(places[i + 3]) - Math.PI / 2) < 1e-3);
    assert.ok(places[i + 4] < 0, "its lights are off");
  }
  for (const { x, y, first, count } of stands) for (let i = first; i < first + count; i++) assert.ok(Math.abs(places[5 * i] - x) <= CELL / 2 && Math.abs(places[5 * i + 1] - y) <= CELL / 2);
});

test("wires hang between their poles", () => {
  const lines = hang(Float32Array.of(0, 0, 5, 300, 0, 25, 1));
  assert.equal(lines.length, 7 * 8 * 2 * 3);
  assert.ok(Math.abs(lines[2] - 25.4) < 1e-3 && Math.abs(lines[8 * 6 - 1] - 45.4) < 1e-3); // the hooks of the two pylons
  assert.ok(lines[4 * 6 - 1] < 35.4 - 4, "the middle sags");
});

test("barriers and signs become closed solids of the right size", () => {
  const board = { x: 0, y: 0, z: 10, turn: 0, exit: "12", text: ["Main Street"], wide: 16 },
    solid = solids({ walls: [Float32Array.of(0, 0, 5, 30, 0, 6)], boards: [board] }, CONCRETE, STEEL);
  assert.ok(solid.count > 20 && solid.indices().length === 6 * solid.count);
  const view = new DataView(solid.bytes);
  let high = 0;
  for (let k = 0; k < 4 * solid.count; k++) {
    const material = view.getUint8(k * MARK_STRIDE + 20);
    assert.ok(material === CONCRETE || material === STEEL);
    if (material === STEEL) high = Math.max(high, view.getFloat32(k * MARK_STRIDE + 8, true));
  }
  const { high: tall, over } = boardSize(board);
  assert.ok(Math.abs(high - 10 - over - tall) < 0.5);
  const box = new Solid();
  box.bar([0, 0, 0], [0, 4, 0], 1, 1, STEEL);
  assert.equal(box.count, 6);
});
