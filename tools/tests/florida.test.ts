// Florida Sim's map: 280 x 336 km of mostly sea, of which only the tiles where people live have files of their own.
import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { Area, TILE } from "../../dashboard/live/beam-area.ts";
import { readBorders, whose } from "../../dashboard/live/beam-borders.ts";
import { CELL, lots } from "../../dashboard/live/beam-detail.ts";
import { LANDMARKS } from "../../dashboard/live/beam-labels.ts";
import { tours } from "../../dashboard/live/beam-tours.ts";
import { readLandmarks } from "../../dashboard/live/landmarks.ts";

const live = new URL("../../dashboard/live/", import.meta.url);
globalThis.fetch = (async (path: string) => new Response(readFileSync(new URL(path, live)))) as typeof fetch;
const area = await Area.read("florida"),
  there = (file: string) => existsSync(new URL(file, live)),
  tileAt = (x: number, y: number) => area.tile(Math.floor((x + area.meta.size[0] / 2) / TILE), Math.floor((area.meta.size[1] / 2 - y) / TILE)),
  RUNWAYS = { "Homestead Air Reserve Base": [25.48855, -80.38357], "Key West International Airport": [24.55612, -81.75955], "José Martí International Airport": [22.98914, -82.40908] } as const;

test("the map reaches from Homestead to Havana, some 330 km", () => {
  const [north, south] = [area.place(...RUNWAYS["Homestead Air Reserve Base"]), area.place(23.1352, -82.3598)];
  assert.ok(area.has(...north) && area.has(...south));
  const far = Math.hypot(north[0] - south[0], north[1] - south[1]);
  assert.ok(far > 320_000 && far < 335_000, `${far}`);
});

test("the map reaches Miami, the Dry Tortugas, Mariel and the south of Cuba's plain", () => {
  for (const [lat, lon] of [[25.7742, -80.1936], [24.6281, -82.8732], [22.9891, -82.7544], [22.7964, -81.5381]]) {
    const [x, y] = area.place(lat, lon);
    assert.ok(area.has(x, y) && area.kind(tileAt(x, y)) > 0, `${lat} ${lon}`);
    const back = area.where(x, y);
    assert.ok(Math.hypot(back[0] - lat, back[1] - lon) < 1e-7);
  }
  // Its projection is that of the first map, whose middle lay 16 km further east.
  const [x, y] = area.place(24.275, -81.365);
  assert.ok(Math.hypot(x - 16000, y) < 0.01, `${x} ${y}`);
});

test("every file that the page may ask for is there, and no others", () => {
  const wanted = new Set(["site.json", "height.i16", "water.png", "whole.webp", "whole-small.webp", "city.bin", "landmarks.bin", "borders.json"].map((name) => area.path + name));
  let sea = 0;
  for (let row = 0; row < area.rows; row++)
    for (let col = 0; col < area.cols; col++) {
      const kind = area.kind(area.tile(col, row));
      if (!kind) sea++;
      else wanted.add(area.file("mid", Math.floor(col / 4), Math.floor(row / 4)));
      if (kind === 1 || kind === 2) {
        for (const file of ["far", "block"] as const) wanted.add(area.file(file, col, row));
        wanted.add(area.file("detail", Math.floor(col / 2), Math.floor(row / 2)));
      }
      if (kind === 2) wanted.add(area.file("photo", col, row));
    }
  assert.ok(sea > 0.8 * area.cols * area.rows);
  assert.deepEqual([...wanted].filter((file) => !there(file)), []);
  assert.deepEqual(readdirSync(new URL(area.path, live)).filter((name) => !wanted.has(area.path + name)), []);
  // Cloudflare takes 20,000 files for the whole site, and none over 25 MiB.
  assert.ok(wanted.size < 7100, `${wanted.size}`);
  for (const file of wanted) assert.ok(readFileSync(new URL(file, live)).length < 25 * 2 ** 20, file);
});

test("parked cars belong to the square they stand in, also at the far ends of the map", async () => {
  const ends = [0, 0];
  for (let tile = 0; tile < area.cols * area.rows; tile++) {
    const [x, y] = area.middle(tile);
    if (Math.abs(y) < 125_000 || !area.built(tile)) continue;
    const { places, stands } = lots(await area.detail(tile), x, y, () => 0);
    for (const stand of stands) for (const [axis, middle] of [stand.x, stand.y].entries()) assert.ok(Math.abs(places[5 * stand.first + axis] - middle) <= CELL / 2 + 0.1, `${x} ${y}`);
    ends[Number(y > 0)] += stands.length;
  }
  assert.ok(ends[0] > 100 && ends[1] > 100, `${ends}`);
});

test("runways lie on level, dry ground, and the strait is water", async () => {
  for (const [name, [lat, lon]] of Object.entries(RUNWAYS)) {
    const [x, y] = area.place(lat, lon),
      coarse = area.height(x, y);
    assert.equal(area.wet(x, y), undefined, "not loaded yet");
    await area.block(tileAt(x, y));
    assert.equal(area.wet(x, y), false, name);
    assert.ok(Math.abs(area.height(x, y) - coarse) < 4, `${name}: ${area.height(x, y)} m, and ${coarse} m from afar`);
    for (const d of [-150, 150]) assert.ok(Math.abs(area.height(x + d, y) - area.height(x, y)) < 4, name);
  }
  assert.equal(area.height(0, -40_000), 0);
  const [x, y] = area.place(24.5585, -81.8125); // the harbour of Key West
  await area.block(tileAt(x, y));
  assert.equal(area.wet(x, y), true);
  area.leave(tileAt(x, y));
  assert.equal(area.wet(x, y), undefined);
});

test("each town is dressed in its own way", async () => {
  const props = (await readLandmarks(new Uint8Array(readFileSync(new URL("assets/beam/props.bin", live))).buffer)).models.map(({ entry }) => entry.name),
    CUBAN = ["balcony", "arcade", "watertank", "cistern", "stairhut", "laundry"],
    FLORIDIAN = ["porch", "picket", "mailbox", "condenser", "dumpster", "shrub"];
  for (const [lat, lon, there, not] of [[23.1383, -82.356, CUBAN, FLORIDIAN], [24.5535, -81.798, ["porch", "picket", "condenser", "shrub"], CUBAN], [25.4725, -80.487, FLORIDIAN.filter((name) => name !== "picket"), CUBAN]] as const) {
    const [x, y] = area.place(lat, lon),
      tile = tileAt(x, y),
      { stands, things } = await area.detail(tile);
    const count = (name: string) => stands.filter(({ prop }) => props[prop] === name).reduce((sum, stand) => sum + stand.count, 0);
    for (const name of there) assert.ok(count(name) > 10, `${count(name)} ${name} at ${lat}, ${lon}`);
    for (const name of not) assert.equal(count(name), 0, `${name} at ${lat}, ${lon}`);
    const [east, north] = area.middle(tile);
    for (let i = 0; i < things.length; i += 5) assert.ok(Math.abs(things[i] - east) <= 500.1 && Math.abs(things[i + 1] - north) <= 500.1 && things[i + 4] > 0);
  }
});

test("Havana's houses are as high as they were measured, not all alike", async () => {
  const [x, y] = area.place(23.1366, -82.352),
    { prisms } = (await area.block(tileAt(x, y))).part.city,
    heights = new Map<number, number>();
  for (let i = 0; i < prisms.length; i += 4) heights.set(prisms[i + 3] - prisms[i + 2], (heights.get(prisms[i + 3] - prisms[i + 2]) ?? 0) + 1);
  assert.ok(Math.max(...heights.values()) < 0.1 * (prisms.length / 4), `${heights.size} heights`);
});

test("the large map knows whose waters lie where", async () => {
  const borders = await readBorders(area.path),
    at = (lat: number, lon: number, wet = true) => whose(borders, ...area.place(lat, lon), wet);
  assert.equal(at(24.45, -81.8)?.text, "US territorial waters");
  assert.equal(at(23.25, -82.3)?.text, "Cuban territorial waters");
  assert.equal(at(23.95, -80.4)?.text, "Bahamian territorial waters");
  assert.deepEqual(at(24.0, -81.9), { international: true, text: "International waters (US economic zone)" });
  assert.deepEqual(at(23.6, -82.0), { international: true, text: "International waters (Cuban economic zone)" });
  assert.equal(at(23.135, -82.36, false), null, "Havana is land");
  assert.equal(at(23.133, -82.335)?.international ?? false, false, "its harbour is not international");
  // 12 nautical miles are 22.2 km, measured here from Key West's south shore and Havana's Malecon.
  for (const [lat, lon, way] of [[24.546, -81.8, -1], [23.147, -82.37, 1]] as const) {
    const far = (km: number) => at(lat + (way * km) / 110.8, lon)?.international;
    assert.ok(!far(18) && far(26), `${lat}`);
  }
  assert.ok(borders.lines.some(({ between }) => between.join() === "Cuba,United States"));
});

test("one AI pilot flies round Key West and the other round Havana", () => {
  const spot = (name: string) => {
    const place = area.place(...LANDMARKS.find((l) => l.name === name)!.at);
    return area.has(...place) ? place : null;
  };
  const pilots = tours(spot, Date.UTC(2026, 11, 30));
  assert.deepEqual(pilots.map(({ stops }) => Math.sign(stops[0][1])), [1, -1]);
});
