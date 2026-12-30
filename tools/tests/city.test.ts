import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { CityView, CityWorld, cityWorld } from "../../dashboard/live/city-view.ts";
import { FieldSite } from "../../dashboard/live/geography.ts";
import { CLEARANCE, config, template, validate } from "../../dashboard/live/missions.ts";
import { checklist } from "../../dashboard/live/views.ts";
import { Engine, Recorder, summary } from "../../dashboard/live/recorder.ts";
import type { Vec3 } from "../../dashboard/live/beam-model.ts";
import { engine as reader, needsEngine } from "./engine.ts";

const live = new URL("../../dashboard/live/", import.meta.url);
globalThis.fetch = (async (path: string) => new Response(readFileSync(new URL(path, live)))) as typeof fetch;
const presets = {
  sandbox: { title: "sandbox", text: "agents=3\nsurvey=100 -300 600 300\ncomm_drop=0.2\ncomm_range=1500\nfence_radius=1200\nduration=900\n" },
};
const sites = !reader ? [] : await Promise.all(["mission-bay", "san-diego", "pacific-beach", "la-jolla", "miramar", "oceanside"].map((key) => FieldSite.load(key, reader)));
const [bay, downtown] = sites;
const [bayPlan, downtownPlan] = ["mission-bay", "san-diego"].map((site) => template("sandbox", presets, null, site));

test("each city puts its landmarks at their real distance from the launch point", needsEngine, () => {
  // One America Plaza, the city's tallest building, is 152 m and stands 32.7156 N, 117.1690 W.
  const [n, e] = downtown.local(32.7156, -117.169);
  const tallest = downtown.city!.near([n, e, n, e], 120)[0];
  assert.ok(tallest.top - downtown.baseHeight > 140 && tallest.top - downtown.baseHeight < 170, String(tallest.top));
  // The SeaWorld SkyTower is 98 m, at 32.7655 N, 117.2272 W.
  const [sn, se] = bay.local(32.7655, -117.2272);
  const sky = bay.city!.near([sn, se, sn, se], 150)[0];
  assert.ok(sky.top - bay.baseHeight > 75 && sky.top - bay.baseHeight < 125, String(sky.top));
  for (const site of sites) {
    assert.ok(site.city!.parts.every((p) => p.ring.length >= 3 && p.top > p.base));
    // Every corner of the widest part finds it, not only the first.
    const span = (p: { ring: number[][] }) => Math.max(...p.ring.map((c) => c[0])) - Math.min(...p.ring.map((c) => c[0]));
    const wide = site.city!.parts.reduce((a, b) => (span(b) > span(a) ? b : a));
    for (const [x, y] of wide.ring) {
      const [n, e] = [y - site.city!.north, x - site.city!.east];
      assert.ok(site.city!.near([n, e, n, e], 1).includes(wide));
    }
    assert.ok(site.city!.near([-20, -20, 20, 20], 15).every((p) => p.top - site.baseHeight < 3), `${site.key}'s pad is clear`);
    assert.ok(site.gridReach > 7000, `${site.key} has room to fly: ${site.gridReach} m`);
  }
});

test("a browser without WebGL 2 is asked for it once, not in every picture", () => {
  const real = globalThis.document;
  let asked = 0;
  globalThis.document = { createElement: () => ({ addEventListener() {}, getContext: () => (asked++, null) }) } as any;
  try {
    for (let i = 0; i < 3; i++) assert.equal(cityWorld({ city: { window: { area: "san-diego" } } } as any, () => {}), undefined);
  } finally {
    globalThis.document = real;
  }
  assert.equal(asked, 1);
});

test("the landmark models stand where they do in the world, as high as they are", needsEngine, () => {
  // Published heights and positions, not the models' own: name, latitude, longitude, height above the ground there.
  const known: [string, number, number, number][] = [
    ["la-jolla", 32.8664, -117.2284, 58], // the San Diego California Temple's spires
    ["la-jolla", 32.8811, -117.2376, 36], // Geisel Library
    ["la-jolla", 32.8399, -117.2447, 13], // the cross on Mount Soledad
    ["oceanside", 33.2324, -117.3194, 25], // Mission San Luis Rey's bell tower
    ["mission-bay", 32.772, -117.1905, 43], // the Immaculata's
    ["san-diego", 32.7315, -117.1522, 60], // the California Tower
  ];
  for (const [key, lat, lon, high] of known) {
    const site = sites.find((s) => s.key === key)!;
    const [n, e] = site.local(lat, lon);
    const tallest = site.city!.near([n, e, n, e], 45)[0];
    const above = tallest.top - site.ground(n, e)!;
    assert.ok(Math.abs(above - high) < 0.15 * high + 2, `${key} ${lat}: ${above.toFixed(1)} m, not ${high} m`);
  }
});

test("the simulator gets the buildings round the plan, from the launch point's ground", needsEngine, () => {
  const text = config(downtownPlan, presets, [], downtown);
  const key = (name: string) => text.match(new RegExp(`^${name} = (.*)$`, "m"))![1];
  const numbers = key("buildings").split(" ").map(Number);
  let parts = 0, highest = 0;
  for (let i = 0; i < numbers.length; parts++) {
    const [base, top, corners] = numbers.slice(i, i + 3);
    assert.ok(top > base && corners >= 3);
    highest = Math.max(highest, top);
    i += 3 + 2 * corners;
    assert.ok(i <= numbers.length);
  }
  assert.ok(parts > 300 && highest > 130, `${parts} parts, ${highest} m`);
  assert.equal(key("radio_terrain"), "1");
  // A mast at the launch point and relays on roofs well above the streets, apart from each other.
  const antennas = key("antennas").split(" ").map(Number);
  assert.deepEqual(antennas.slice(0, 3), [0, 0, 10]);
  const roofs = Array.from({ length: antennas.length / 3 - 1 }, (_, i) => antennas.slice(3 * i + 3, 3 * i + 6));
  assert.ok(roofs.length >= 3 && roofs.length <= 7 && roofs.every((r) => r[2] > 35), JSON.stringify(roofs));
  assert.ok(roofs.every((a, i) => roofs.slice(i + 1).every((b) => Math.hypot(a[0] - b[0], a[1] - b[1]) > 299)));
  const flat = config({ ...downtownPlan, grid: false }, presets, [], downtown);
  assert.ok(!flat.includes("buildings") && !flat.includes("antennas"));
});

test("city sites plan over the real world by default and other sites do not", needsEngine, () => {
  assert.ok(bayPlan.grid && downtownPlan.grid);
  assert.ok(downtownPlan.alt > bayPlan.alt);
  assert.equal(template("sandbox", presets, null, "hodges").grid, false);
  validate(downtownPlan, null, downtown);
  assert.match(checklist(downtownPlan, null, downtown), new RegExp(`building parts come within ${CLEARANCE} m of the planned altitude or higher`));
  assert.doesNotMatch(checklist(bayPlan, null, bay), /building part/);
});

test("the 3D map's camera and its labels agree", needsEngine, () => {
  const world = Object.assign(Object.create(CityWorld.prototype), { site: downtown }) as CityWorld;
  const view = new CityView(world);
  view.camera(300, 200, 0.5, 1000, 600);
  const close = (got: number[], want: number[], within: number) => got.forEach((v, i) => assert.ok(Math.abs(v - want[i]) < within, `${got} against ${want}`));
  close(view.project(300, 200, view.z), [500, 300], 1e-6);
  // At the centre a metre covers the pixels the map's zoom asks for.
  const right = view.shot.right as Vec3;
  const [x] = view.project(300 + right[1], 200 + right[0], view.z);
  assert.ok(Math.abs(x - 500 - 0.5) < 1e-3);
  assert.ok(view.project(300, 200, view.z + 100)[1] < 300, "up is up");
  Object.assign(view, { bearing: 0, pitch: 0 }).camera(300, 200, 0.5, 1000, 600); // straight down, north up
  close(view.project(301, 200, view.z), [500, 299.5], 1e-3);
});

const wasm = new URL("../../build-wasm/kestrel_live.js", import.meta.url);
test("surveys above and between downtown's towers finish, and one that ignores them at 40 m does not", { skip: !existsSync(wasm) }, async () => {
  const engine = new Engine(await createRequire(import.meta.url)("../../build-wasm/kestrel_live.js")());
  const fly = (plan: typeof downtownPlan, extra = "") => {
    const rec = new Recorder(plan, engine.start(config(plan, presets, [], downtown) + extra, plan.seed), downtown);
    rec.push(engine.state());
    while (!rec.frames.at(-1)!.finished) {
      engine.advance(1);
      rec.push(engine.state());
    }
    return rec;
  };
  const survey = summary(fly(downtownPlan));
  assert.equal(survey.done, 7);
  assert.equal(survey.completed, 3);
  // Quads at 40 m, below most roofs: they route through the streets, and the route is there to draw.
  const street = fly({ ...downtownPlan, profile: "ghostx", alt: 40 });
  assert.equal(summary(street).done, 7);
  assert.equal(summary(street).completed, 3);
  const routes = street.frames.flatMap((f) => f.agents.flatMap((a) => (a.route ? [a.route] : [])));
  assert.ok(routes.length > 5 && routes.every((r) => r.length >= 2 && r.every((p) => p.length === 3 && p.every(Number.isFinite))));
  const follow = { ...downtownPlan, follow: true, alt: 100 };
  assert.match(config(follow, presets, [], downtown), /terrain_follow = 1/);
  assert.match(checklist(follow, null, downtown), /100 m above the ground below/);
  assert.equal(summary(fly(follow)).done, 7);
  const low = fly({ ...downtownPlan, alt: 40 }, "path_planning = 0\nsafety_monitor = 0\n").frames.at(-1)!;
  assert.ok(low.agents.some((a) => a.outcome === "crashed"));
});

test("the shoreline survey finishes from every launch point in the cities", { skip: !existsSync(wasm) }, async () => {
  const engine = new Engine(await createRequire(import.meta.url)("../../build-wasm/kestrel_live.js")());
  for (const site of sites.slice(2)) {
    const plan = template("sandbox", presets, null, site.key);
    validate(plan, null, site);
    const rec = new Recorder(plan, engine.start(config(plan, presets, [], site), plan.seed), site);
    rec.push(engine.state());
    while (!rec.frames.at(-1)!.finished) {
      engine.advance(1);
      rec.push(engine.state());
    }
    const { done, completed } = summary(rec);
    assert.deepEqual([site.key, done, completed], [site.key, 7, 3]);
  }
});

test("a survey that follows the ground keeps its height over real hills", { skip: !existsSync(wasm) }, async () => {
  const engine = new Engine(await createRequire(import.meta.url)("../../build-wasm/kestrel_live.js")());
  const site = await FieldSite.load("hodges", reader);
  const plan = { ...template("sandbox", presets, null, "hodges"), grid: true, follow: true, alt: 60, profile: "ghostx" };
  const rec = new Recorder(plan, engine.start(config(plan, presets, [], site), plan.seed), site);
  rec.push(engine.state());
  const heights: number[] = [];
  const ground: number[] = [];
  while (!rec.frames.at(-1)!.finished) {
    engine.advance(1);
    rec.push(engine.state());
    for (const a of rec.frames.at(-1)!.agents) {
      if (!a.behavior.endsWith("Survey")) continue;
      ground.push(site.ground(a.p[0], a.p[1])! - site.baseHeight);
      heights.push(a.p[2] - ground.at(-1)!);
    }
  }
  assert.equal(summary(rec).completed, 3);
  heights.sort((x, y) => x - y);
  assert.ok(Math.max(...ground) - Math.min(...ground) > 100, "the hills are real");
  const at = (share: number) => heights[Math.floor(share * (heights.length - 1))];
  assert.ok(at(0) > 50 && at(0.5) < 75 && at(0.9) < 95, `${at(0)} to ${at(0.5)}, ${at(0.9)} and ${at(1)} m above the ground`);
});

test("twenty-four quads share the rows, and as many wings are refused", { skip: !existsSync(wasm) }, async () => {
  const engine = new Engine(await createRequire(import.meta.url)("../../build-wasm/kestrel_live.js")());
  const plan = { ...bayPlan, count: 24, profile: "ghostx" };
  validate(plan, null, bay);
  assert.throws(() => validate({ ...plan, profile: "vbat" }, null, bay), /must all be rotorcraft/);
  assert.throws(() => validate({ ...plan, count: 25 }, null, bay));
  assert.doesNotMatch(config({ ...plan, count: 6 }, presets, [], bay), /lane_length/);
  const rec = new Recorder(plan, engine.start(config(plan, presets, [], bay), plan.seed), bay);
  assert.ok(rec.layers.lanes.length >= 36);
  rec.push(engine.state());
  while (!rec.frames.at(-1)!.finished) {
    engine.advance(1);
    rec.push(engine.state());
  }
  const flown = summary(rec);
  assert.equal(flown.done, rec.layers.lanes.length);
  assert.equal(flown.completed, 24);
});
