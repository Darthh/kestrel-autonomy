import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { Area } from "../../dashboard/live/beam-area.ts";
import { readLandmarks } from "../../dashboard/live/landmarks.ts";

const live = new URL("../../dashboard/live/", import.meta.url);
globalThis.fetch = (async (path: string) => new Response(readFileSync(new URL(path, live)))) as typeof fetch;
const bytes = (name: string) => new Uint8Array(readFileSync(new URL("../../dashboard/live/assets/beam/" + name, import.meta.url))).buffer;
const NEAR = 0.5; // metres between two pieces that still count as touching
/** Low and high corner of a box. */
type Box = [number, number, number, number, number, number];
const empty = (): Box => [1e9, 1e9, 1e9, -1e9, -1e9, -1e9];
const grow = (box: Box, p: number[]) => p.forEach((v, i) => ((box[i] = Math.min(box[i], v)), (box[i + 3] = Math.max(box[i + 3], v))));

/** The pieces over 2 m of an area's buildings that no chain of touching pieces connects to the ground, judged by their boxes. */
async function floating(area: string) {
  const ground = await Area.read(area);
  const { models } = await readLandmarks(bytes(area + "/landmarks.bin"));
  const found: string[] = [];
  let pieces = 0;
  for (const { entry, own, parts } of models) {
    if (entry.kind !== "building") continue;
    // Quads that share a corner are one piece.
    const above = new Map<string, string>();
    const root = (key: string) => {
      let top = key;
      while (above.get(top) !== top) top = above.get(top)!;
      above.set(key, top);
      return top;
    };
    const corners = Array.from({ length: own.corners.length / 3 }, (_, i) => [...own.corners.subarray(3 * i, 3 * i + 3)]);
    const keys = corners.map((p) => p.map((v) => Math.round(v * 50)).join());
    for (const key of keys) above.set(key, key);
    keys.forEach((key, i) => above.set(root(key), root(keys[i - (i % 4)])));
    const joined = new Map<string, Box>();
    corners.forEach((p, i) => {
      const key = root(keys[i]);
      if (!joined.has(key)) joined.set(key, empty());
      grow(joined.get(key)!, p);
    });
    const boxes = [...joined.values()];
    for (const [part, x, y, z, turn, scale] of entry.placed) {
      const shape = parts[part].corners,
        box = empty(),
        [c, s] = [Math.cos((turn * Math.PI) / 180) * scale, Math.sin((turn * Math.PI) / 180) * scale];
      for (let i = 0; i < shape.length; i += 3) grow(box, [shape[i] * c - shape[i + 1] * s + x, shape[i] * s + shape[i + 1] * c + y, shape[i + 2] * scale + z]);
      boxes.push(box);
    }
    const [east, north, up] = entry.middle;
    // Its own tiles' ground, which is finer than the area's.
    const [col, row] = [Math.floor((east + ground.meta.size[0] / 2) / 1000), Math.floor((ground.meta.size[1] / 2 - north) / 1000)];
    for (const tile of [-1, 0, 1].flatMap((dy) => [-1, 0, 1].map((dx) => ground.tile(Math.min(ground.cols - 1, Math.max(0, col + dx)), Math.min(ground.rows - 1, Math.max(0, row + dy)))))) if (ground.built(tile) && !ground.fine.has(tile)) await ground.block(tile);
    const held = boxes.map((b) => {
      const spots = [0.05, 0.5, 0.95].flatMap((u) => [0.05, 0.5, 0.95].map((v) => ground.height(east + b[0] + (b[3] - b[0]) * u, north + b[1] + (b[4] - b[1]) * v)));
      return up + b[2] < Math.max(...spots) + 2;
    });
    if (entry.name === "Fleet Science Center roofs") continue; // they stand on the surveyed building
    if (entry.name === "Torrey Pines Gliderport") continue; // its paragliders fly
    if (entry.name === "Fat Albert") continue; // a balloon
    if (/^(Mosques|Wind towers) /.test(entry.name)) continue; // domes and towers on the mapped buildings
    if (entry.name === "Burj Khalifa upper" || entry.name === "The Link") continue; // one stands on the lower half, and the other on two towers
    const queue = boxes.filter((_, i) => held[i]);
    for (let a = queue.pop(); a; a = queue.pop())
      boxes.forEach((b, i) => {
        if (held[i] || ![0, 1, 2].every((k) => a[k] - NEAR < b[k + 3] && b[k] - NEAR < a[k + 3])) return;
        held[i] = true;
        queue.push(b);
      });
    pieces += boxes.length;
    boxes.forEach((b, i) => {
      if (!held[i] && Math.max(b[3] - b[0], b[4] - b[1], b[5] - b[2]) > 2) found.push(`${area}: ${entry.name}, ${(up + b[2]).toFixed(1)} m up`);
    });
  }
  assert.ok(pieces > 0, area);
  return found;
}

for (const area of ["san-diego", "north-county", "florida", "hormuz"])
  test(`no piece of a landmark floats in ${area}`, async () => assert.deepEqual(await floating(area), []));
