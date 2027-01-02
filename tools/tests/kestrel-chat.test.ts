// The page's side of Kestrel: the loop that carries out tools, distances, and the search for places and buildings.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { Area } from "../../dashboard/live/beam-area.ts";
import { Blocks } from "../../dashboard/live/beam-model.ts";
import { called } from "../../dashboard/live/beam-kestrel.ts";
import { converse, measure } from "../../dashboard/live/kestrel.ts";
import { ahead, beachSpots, between, buildings, findPlaces, nearby, sightSpots, tourOf, turret } from "../../dashboard/live/kestrel-places.ts";
import type { LatLon, Places, Spot } from "../../dashboard/live/kestrel-places.ts";
import { KINDS, STEPS } from "../../dashboard/live/kestrel-tools.ts";

const live = new URL("../../dashboard/live/", import.meta.url);
const places = JSON.parse(readFileSync(new URL("assets/places.json", live), "utf8")) as Places;
const DOWNTOWN: LatLon = [32.7157, -117.1611];
type Asked = { sim: string; messages: { role: string; content: any }[] };

/** Ask with a Claude that gives these answers in turn. */
async function chat(replies: object[], run: (name: string, input: Record<string, unknown>) => unknown = () => ({})) {
  const sent: Asked[] = [],
    busy: string[] = [];
  const answer = await converse("kestrelbeam", [{ role: "user", content: "Hi" }, { role: "assistant", content: "Hello" }], "Go", { lat: 1 }, run, { busy: (text) => busy.push(text), counted: () => {} }, async (body) => {
    sent.push(structuredClone(body) as Asked);
    return (replies[sent.length - 1] ?? replies.at(-1)) as Awaited<ReturnType<Parameters<typeof converse>[6] & object>>;
  });
  return { answer, sent, busy };
}
const use = (name: string, input = {}, id = name) => ({ type: "tool_use", id, name, input });

test("tools run in order, and Claude hears what came of each", async () => {
  const ran: string[] = [];
  const thought = { type: "thinking", thinking: "", signature: "s" };
  const { answer, sent, busy } = await chat(
    [{ content: [thought, use("start_flight", { aircraft: "Mavic" }), use("fly_to", { lat: 1, lon: 2 })], stop: "tool_use" }, { content: [{ type: "text", text: " On our way. " }], stop: "end_turn" }],
    async (name) => {
      ran.push(name);
      if (name === "fly_to") throw new Error("No aircraft is up.");
      await new Promise((next) => setTimeout(next, 5));
      ran.push(name + " done");
    },
  );
  assert.equal(answer, "On our way.");
  assert.deepEqual(ran, ["start_flight", "start_flight done", "fly_to"]);
  assert.deepEqual(sent[0].messages.at(-1), { role: "user", content: '<flight_state>{"lat":1}</flight_state>\nGo' });
  assert.deepEqual(sent[1].messages[3].content[0], thought, "what Claude thought goes back unchanged");
  assert.deepEqual(sent[1].messages[4].content, [
    { type: "tool_result", tool_use_id: "start_flight", content: '{"done":true}' },
    { type: "tool_result", tool_use_id: "fly_to", content: "No aircraft is up.", is_error: true },
  ]);
  assert.deepEqual(busy, ["Preparing the aircraft", "Setting the course", "Thinking"]);
});

test("a chat ends when Claude declines, is cut off or never stops asking", async () => {
  const ran: string[] = [];
  const stopped = (stop: string) => chat([{ content: [use("land")], stop }], (name) => ran.push(name));
  assert.match((await stopped("refusal")).answer, /can’t help/);
  assert.match((await stopped("max_tokens")).answer, /no answer/);
  assert.equal(ran.length, 0, "half an answer flies nothing");
  const { answer, sent } = await chat([{ content: [use("measure")], stop: "tool_use" }]);
  assert.match(answer, /too many steps/);
  assert.equal(sent.length, STEPS);
});

test("distances agree with known ones, and tell the time and battery that they take", () => {
  const { metres, bearing } = between(DOWNTOWN, [34.0522, -118.2437]);
  assert.ok(Math.abs(metres - 179_400) < 1000 && Math.abs(bearing - 326) < 1.5, `${metres} m, ${bearing}°`);
  const here = { at: DOWNTOWN, cruise: 20, fuel: 0.5, lasts: 1800 },
    trip = measure(here, { lat: 32.8057, lon: -117.1611 }) as Record<string, number>;
  assert.ok(Math.abs(trip.distance_km - 10.01) < 0.02 && Math.abs(trip.minutes - 8.3) < 0.1 && Math.abs(trip.battery_or_fuel_needed_percent - 27.8) < 0.2 && trip.left_percent === 50, JSON.stringify(trip));
  assert.equal((measure({ ...here, lasts: Infinity }, { lat: 0, lon: 0 }) as Record<string, unknown>).battery_or_fuel, "never runs down here");
  assert.throws(() => measure(null, { lat: 1, lon: 1 }), /no aircraft/);
  for (const lat of [91, "1", undefined, NaN]) assert.throws(() => measure(here, { lat, lon: 0 }), /degrees/);
});

test("places are found by part of their name whatever its accents, the nearest first", () => {
  const spots: Spot[] = [{ name: "José Martí International Airport", kind: "airfield", at: [22.989, -82.409] }, { name: "Key West International Airport", kind: "airfield", at: [24.556, -81.76] }, { name: "Key West", kind: "town", at: [24.5579, -81.79] }];
  assert.deepEqual(findPlaces(spots, [23, -82.4], { search: "jose marti" }).found.map((s) => s.name), ["José Martí International Airport"]);
  assert.deepEqual(findPlaces(spots, [24.6, -81.7], { kind: "airfield" }).found.map((s) => s.name), ["Key West International Airport", "José Martí International Airport"]);
  const none = findPlaces(spots, [24.5, -81.8], { search: "ballpark" });
  assert.deepEqual([none.found, none.known_places], [[], ["Key West"]], "what is there instead, to recognize the right one in");
  assert.match(nearby(spots, [24.5669, -81.79])!, /^1(\.0)? km from Key West$/);
  const beaches = beachSpots([[24.5455, -81.79], [24.5456, -81.7901], [24.553, -81.762]], spots);
  assert.deepEqual(beaches.map((s) => s.name), ["Beach near Key West", "Beach near Key West International Airport"], "one for each stretch");
});

test("a place with a lighthouse, a stadium or a pier is found by what it has", () => {
  const sights = sightSpots(places);
  assert.deepEqual(Object.keys(places.sights).filter((kind) => !KINDS.includes(kind)), []);
  assert.deepEqual(KINDS.slice(4), Object.keys(places.sights), "in the same order in both files");
  assert.ok(sights.length > 4000 && sights.every(({ name, at: [lat, lon] }) => name && lat > 22 && lat < 34 && ((lon < -80 && lon > -118) || (lon > 54 && lon < 58))));
  assert.equal(findPlaces([...sights, { name: "Key West Lighthouse", kind: "landmark", at: [24.5505, -81.8007] }], [24.55, -81.8], { kind: "lighthouse" }).found[0].name, "Key West Lighthouse");
  assert.match(findPlaces(sights, DOWNTOWN, { kind: "stadium" }).found[0].name, /Petco Park/);
  assert.match(findPlaces(sights, DOWNTOWN, { search: "coronado", kind: "bridge" }).found[0].name, /Coronado Bridge/);
});

test("'that' is what lies before the nose, and a round trip passes each sight once", () => {
  const spot = (name: string, lat: number, lon: number): Spot => ({ name, kind: "landmark", at: [lat, lon] });
  const spots = [spot("Tower", 32.01, -117), spot("Far tower", 32.02, -117.001), spot("Behind", 31.99, -117), spot("Beside", 32, -116.98), spot("Beyond", 32.3, -117)];
  assert.deepEqual(ahead(spots, [32, -117], 0, 5).map((s) => s.name), ["Tower", "Far tower"]);
  assert.deepEqual(ahead(spots, [32, -117], 180, 5).map((s) => s.name), ["Behind"]);
  assert.deepEqual(ahead(spots, [32, -117], 350, 5).map((s) => s.name), ["Tower", "Far tower"], "across north");
  const tour = tourOf([...spots, spot("Next to the tower", 32.0101, -117)], [32, -117], 5000, 500);
  assert.deepEqual(new Set(tour.map((s) => s.name)), new Set(["Tower", "Far tower", "Beside", "Behind"]));
  assert.equal(tourOf(spots, [40, 0], 5000, 500).length, 0);
});

test("aircraft go by their usual names", () => {
  for (const [name, id] of [["Mavic 3", "mavic3"], ["reaper", "mq9"], ["MQ-9", "mq9"], ["F-16", "f16"], ["f35", "f35"], ["Global Hawk", "rq4b"]]) assert.equal(called(name), id, name);
  for (const name of ["", "-", "Zeppelin"]) assert.equal(called(name), undefined, name);
});

test("on the real map, the nearest 5-story building by a beach is one", async () => {
  globalThis.fetch = (async (path: string) => new Response(readFileSync(new URL(path, live)))) as typeof fetch;
  const area = await Area.read("san-diego"),
    beaches = places.beaches.filter((at) => area.has(...area.place(...at))).map((at) => area.place(...at)),
    [x, y] = area.place(...DOWNTOWN);
  const all = (await area.districts()).flatMap(({ x, y, span, city }) => buildings(city, new Blocks(city, span)).map((b) => ({ ...b, x: b.x + x, y: b.y + y })));
  assert.ok(all.length > 1500 && all.every((b) => b.area >= 60 && b.height > 3), `${all.length}`);
  assert.ok(all.every((b) => b.floors < 50), "nothing here is taller than 152 m");
  const by = all.filter((b) => b.floors === 5 && beaches.some(([u, v]) => Math.hypot(u - b.x, v - b.y) < 300)).sort((a, b) => Math.hypot(a.x - x, a.y - y) - Math.hypot(b.x - x, b.y - y))[0];
  assert.ok(by.height > 14 && by.height < 17.7);
  assert.ok(between(DOWNTOWN, area.where(by.x, by.y)).metres < 6000);
});

test("a lift tower on a wide hotel is not a building of its own, and a slender house is", () => {
  const lift = { x: 0, y: 0, top: 16, height: 16, floors: 5, area: 100 };
  assert.equal(turret(lift, () => [[0, 7]]), true);
  assert.equal(turret(lift, () => []), false);
  assert.equal(turret(lift, () => [[0, 15]]), false, "the rest of the house is as tall");
  assert.equal(turret(lift, (x) => (x > 5 ? [[0, 7]] : [])), false, "a low house next door");
  assert.equal(turret({ ...lift, area: 900 }, () => [[0, 7]]), false);
});

test("every runway lies on one of the maps and has two ends apart", () => {
  assert.equal(new Set(places.airports.map((a) => a.name)).size, places.airports.length);
  for (const { name, runways } of places.airports) {
    assert.ok(runways.length, name);
    for (const [a, b, c, d] of runways) assert.ok(between([a, b], [c, d]).metres > 600 && between([a, b], [c, d]).metres < 4500, name);
  }
  assert.ok(places.beaches.length > 1000);
});
