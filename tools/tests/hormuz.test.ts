// Hormuz Sim's map: 304 x 304 km from Bandar Abbas to Dubai.
import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { Area, TILE } from "../../dashboard/live/beam-area.ts";
import { readBorders, whose } from "../../dashboard/live/beam-borders.ts";
import { LANDMARKS } from "../../dashboard/live/beam-labels.ts";
import { LARGE } from "../../dashboard/live/beam-large.ts";
import { tours } from "../../dashboard/live/beam-tours.ts";
import { readLandmarks } from "../../dashboard/live/landmarks.ts";

const live = new URL("../../dashboard/live/", import.meta.url);
globalThis.fetch = (async (path: string) => new Response(readFileSync(new URL(path, live)))) as typeof fetch;
const area = await Area.read("hormuz"),
  there = (file: string) => existsSync(new URL(file, live)),
  tileAt = (x: number, y: number) => area.tile(Math.floor((x + area.meta.size[0] / 2) / TILE), Math.floor((area.meta.size[1] / 2 - y) / TILE)),
  props = (await readLandmarks(new Uint8Array(readFileSync(new URL("assets/beam/props.bin", live))).buffer)),
  models = await readLandmarks(new Uint8Array(readFileSync(new URL("assets/beam/hormuz/landmarks.bin", live))).buffer);

test("the map reaches from Bandar Abbas to Dubai, some 240 km, and from Siri Island to Minab", () => {
  const [north, south] = [area.place(27.1832, 56.2666), area.place(25.1972, 55.2742)];
  const far = Math.hypot(north[0] - south[0], north[1] - south[1]);
  assert.ok(far > 235_000 && far < 245_000, `${far}`);
  for (const [lat, lon] of [[27.18, 56.27], [25.2, 55.27], [25.9, 54.54], [27.13, 57.08], [24.8, 56.13]]) {
    const [x, y] = area.place(lat, lon);
    assert.ok(area.has(x, y) && area.kind(tileAt(x, y)) > 0, `${lat} ${lon}`);
  }
});

test("every file that the page may ask for is there, and no others", () => {
  const wanted = new Set(["site.json", "height.bin", "water.png", "whole.webp", "whole-small.webp", "city.bin", "landmarks.bin", "borders.json", "fleet.bin"].map((name) => area.path + name));
  for (let row = 0; row < area.rows; row++)
    for (let col = 0; col < area.cols; col++) {
      const kind = area.kind(area.tile(col, row));
      if (kind) wanted.add(area.file("mid", Math.floor(col / 4), Math.floor(row / 4)));
      if (kind === 1 || kind === 2) {
        for (const file of ["far", "block"] as const) wanted.add(area.file(file, col, row));
        wanted.add(area.file("detail", Math.floor(col / 2), Math.floor(row / 2)));
      }
      if (kind === 2) wanted.add(area.file("photo", col, row));
    }
  assert.deepEqual([...wanted].filter((file) => !there(file)), []);
  assert.deepEqual(readdirSync(new URL(area.path, live)).filter((name) => !wanted.has(area.path + name)), []);
  for (const file of wanted) assert.ok(readFileSync(new URL(file, live)).length < 25 * 2 ** 20, file);
});

test("the mountains are as high as they are, the plain is level and the strait is water", async () => {
  const at = (lat: number, lon: number) => area.height(...area.place(lat, lon));
  let top = 0;
  for (let d = -40; d <= 40; d++) for (let e = -40; e <= 40; e++) top = Math.max(top, at(25.95 + d / 1000, 56.16 + e / 1000));
  assert.ok(top > 1700 && top < 1950, `Jebel Jais: ${top} m`);
  assert.equal(at(26.45, 56.75), 0);
  const [spot, heading] = [LARGE.hormuz.spawn!.at, (LARGE.hormuz.spawn!.heading * Math.PI) / 180],
    [x, y] = area.place(...spot);
  await area.block(tileAt(x, y));
  assert.equal(area.wet(x, y), false);
  // Along the whole runway.
  const heights = Array.from({ length: 40 }, (_, k) => area.height(x + 100 * k * Math.sin(heading), y + 100 * k * Math.cos(heading)));
  assert.ok(Math.max(...heights) < 25 && Math.max(...heights) - Math.min(...heights) < 16, `${heights.map(Math.round)}`);
});

test("Dubai has its landmarks, at their heights", () => {
  const top = (name: string) => {
    const found = models.models.filter(({ entry }) => entry.name.startsWith(name));
    assert.ok(found.length, name);
    return found;
  };
  for (const name of ["Burj Khalifa", "Burj Al Arab", "Dubai Frame", "Museum of the Future", "Ain Dubai", "Atlantis, The Palm", "Cayan Tower", "Concourse A", "Airliners", "Port cranes", "Dhows on the Creek", "Mosques", "Portuguese Castle", "Atlantis The Royal", "Address Downtown", "The Opus", "Wind towers of Madinat Jumeirah", "Metro station", "Central Souq", "Tower at", "bulk"]) top(name);
  // The middle of its upper half lies halfway between 405 m and the tip at 828 m.
  const [upper] = top("Burj Khalifa upper");
  assert.ok(Math.abs(upper.entry.middle[2] - (405 + 828) / 2) < 12, `${upper.entry.middle}`);
});

test("the props' paints are the same on this map", () => {
  assert.deepEqual(models.materials.slice(0, props.materials.length), props.materials);
});

test("towns are dressed as towns of the Gulf", async () => {
  const names = props.models.map(({ entry }) => entry.name);
  for (const [lat, lon] of [[25.2660, 55.3120], [27.1880, 56.2800]]) {
    const { stands } = await area.detail(tileAt(...area.place(lat, lon)));
    const count = (name: string) => stands.filter(({ prop }) => names[prop] === name).reduce((sum, stand) => sum + stand.count, 0);
    for (const name of ["stairhut", "cistern", "rooftop"]) assert.ok(count(name) > 10, `${count(name)} ${name} at ${lat}, ${lon}`);
    for (const name of ["arcade", "laundry", "porch", "picket"]) assert.equal(count(name), 0, `${name} at ${lat}, ${lon}`);
  }
});

test("the large map knows whose waters lie where, and which are disputed", async () => {
  const borders = await readBorders(area.path),
    at = (lat: number, lon: number, wet = true) => whose(borders, ...area.place(lat, lon), wet);
  assert.equal(at(25.3, 55.2)?.text, "UAE territorial waters");
  assert.equal(at(26.45, 56.55)?.text, "Omani territorial waters");
  assert.equal(at(26.95, 56.6)?.text, "Iranian territorial waters");
  assert.equal(at(26.95, 55.9)?.text, "Iranian territorial waters", "behind Qeshm");
  assert.equal(at(26.0, 55.1)?.text, "Disputed territorial waters");
  assert.equal(at(25.0, 57.0)?.international, true);
  assert.equal(at(25.2, 55.3, false), null, "Dubai is land");
  assert.ok(borders.lines.some(({ between }) => between.join() === "Iran,Oman"));
});

test("both AI pilots fly over Dubai", () => {
  const spot = (name: string) => {
    const place = area.place(...LANDMARKS.find((l) => l.name === name)!.at);
    return area.has(...place) ? place : null;
  };
  for (const { stops } of tours(spot, Date.UTC(2027, 0, 2))) for (const [x, y] of stops) assert.ok(Math.hypot(x + 67110, y + 92092) < 25_000, `${x} ${y}`);
});
