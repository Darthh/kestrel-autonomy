import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync, existsSync } from "node:fs";
import { createRequire } from "node:module";
import {
  changeSkill,
  config,
  elevations,
  estimate,
  missions,
  replaySpec,
  template,
  validate,
  version,
  zoneFits,
} from "../../dashboard/live/missions.ts";
import { briefDebrief, reportView, workload } from "../../dashboard/live/reports.ts";
import { clock, colors } from "../../dashboard/live/geography.ts";
import { guidePosition } from "../../dashboard/live/tutorial.ts";
import { changes, pickerWindow, pressWatch, refill } from "../../dashboard/live/motion.ts";
import { Coverage, Engine, Recorder, report, summary } from "../../dashboard/live/recorder.ts";
import {
  countries,
  hangarGroup,
  hangarOrder,
  hangarSorts,
  models,
  origins,
  pose,
  previewPoints,
  previewFrame,
  previewBasis,
  proxy,
  specs,
  studioAngles,
  unpack,
} from "../../dashboard/live/airframes.ts";
import { decode, pack } from "../glb.ts";
import type { AircraftPreset, HangarSort, MeshPart, Vec3 } from "../../dashboard/live/airframes.ts";
import type { FieldSite, Ground } from "../../dashboard/live/geography.ts";
import type { Plan } from "../../dashboard/live/missions.ts";
import type { CoverageStats, EngineEvent, FrameAgent, Layers, StateSample } from "../../dashboard/live/recorder.ts";

const base = new URL("../../", import.meta.url);
const file = (path: string) => readFileSync(new URL(path, base), "utf8");
const aircraft = (JSON.parse(file("dashboard/live/aircraft.json")) as { models: AircraftPreset[] }).models;
const sandbox =
  "agents=3\nsurvey=100 -300 600 300\nsurvey_spacing=100\ncomm_drop=0.2\ncomm_range=1500\nfence_radius=1200\nduration=900";
const presets = Object.fromEntries(
  [...new Set(Object.values(missions).map((m) => m.source))].map((name) => [
    name,
    {
      text:
        name === "sandbox"
          ? sandbox
          : file("scenarios/" + name + ".cfg")
              .split("\n")
              .filter((s) => !s.startsWith("expect_"))
              .join("\n"),
    },
  ])
);
const plan = template("wildfire", presets);
const site: Ground = { ground: (n, e) => 100 + n / 10 + e / 5, baseHeight: 100 };
test("Mission Bay starts with three V-BATs and seven longer, wider-spaced legs", () => {
  const p = template("sandbox", presets);
  assert.equal(p.site, "mission-bay");
  assert.equal(p.profile, "vbat");
  assert.equal(p.count, 3);
  assert.equal(p.preset, false);
  assert.deepEqual(p.area, [150, -450, 900, 450]);
  assert.equal(p.spacing, 150);
  assert.equal(estimate(p).lanes, 7);
  assert.match(config(p, presets, aircraft, site), /airframe = tailsitter\n/);
  const old = { ...p, area: [100, -300, 600, 300], spacing: 100 };
  assert.deepEqual(replaySpec({ version, plan: old }).plan, old);
  const linked = template(
    "sandbox",
    presets,
    aircraft.find((a) => a.id === "mq8c"),
    "hodges"
  );
  assert.equal(linked.site, "hodges");
  assert.equal(linked.profile, "mq8c");
});
test("Every aircraft flies its own survey at its cruise, sized to its speed and turns", () => {
  const field = 15600;
  const size: Record<string, number> = {};
  for (const a of aircraft) {
    const p = validate(template("sandbox", presets, a));
    assert.equal(p.profile, a.id);
    assert.equal(p.preset, true, a.id);
    const cfg = config(p, presets, aircraft, site);
    const speed = /wing_speed = ([\d.]+)/.exec(cfg) ?? /cruise_speed = ([\d.]+)/.exec(cfg);
    assert.equal(Number(speed![1]), a.cruise_ms, a.id);
    assert.ok(p.area.every((v) => Math.abs(v) <= field), a.id);
    const [s, w, n, e] = p.area;
    size[a.id] = (n - s) * (e - w);
    // The fence leaves room for a wing to loop onto a lane, and stands a turn off beyond that.
    const bank = Number(/wing_bank = ([\d.]+)/.exec(cfg)?.[1] ?? 35);
    const radius = /wing_speed/.test(cfg) ? a.cruise_ms ** 2 / (9.80665 * Math.tan((bank * Math.PI) / 180)) : 0;
    const fence = Number(/fence_radius = ([\d.]+)/.exec(cfg)![1]);
    assert.ok(fence >= Math.hypot(Math.max(-s, n), Math.max(-w, e)) + radius, a.id);
    // Wings fly high enough for the camera strip to span their lanes, so no gaps between them.
    if (radius) assert.ok(estimate(p, a).swath >= p.spacing, a.id);
    assert.ok(estimate(p, a).seconds < 3600, a.id);  // a jet climbs to 3 km on the wing, not in hover
  }
  assert.ok(size.mavic3 < size.tb2 && size.tb2 < size.mq9 && size.mq9 < size.x47b);
  // X-BAT's published Mach 0.80 cruise stays on display beside its preset.
  const xbat = aircraft.find((a) => a.id === "xbat")!;
  assert.equal(xbat.published!.cruise_mach, 0.8);
  assert.equal((xbat.published!.sources as string[])[0], "https://shield.ai/x-bat/");
  assert.equal(replaySpec({ version, plan: template("sandbox", presets, xbat) }).plan.profile, "xbat");
});
const state = (t: number, n: number, link = 1) => ({
  t,
  events: [] as EngineEvent[],
  lanes: [[0, -1]],
  agents: [
    {
      id: 0,
      e: [n, 0],
      p: [n + 1, 1, 40],
      v: [2, 2],
      alt: 40,
      velocity: [1, 0, 0],
      alive: 1,
      link,
      behavior: "Root > Mission > Survey",
      battery: 99,
      err: 1,
      sigma: 0.5,
      outcome: "flying",
    },
  ],
}) as StateSample;
test("Templates produce bounded configurations and preserve skin-independent settings", () => {
  for (const id of Object.keys(missions)) {
    const p = validate(template(id, presets));
    assert.match(config(p, presets, aircraft, site), new RegExp("name = " + id + "\\n"));
  }
  assert.equal(estimate(plan).lanes, 7);
  assert.match(
    config({ ...plan, fleet: ["bolt", "rq7b", "vbat"] }, presets, aircraft, site),
    /airframes = multirotor vtol tailsitter/
  );
  assert.deepEqual(
    aircraft.map((m) => m.id),
    Object.keys(models)
  );
  assert.equal(aircraft.length, 47);
  assert.throws(() => validate({ ...plan, profile: "scenario" }));
  assert.throws(() => validate({ ...plan, fleet: ["mq9", "mq8b"] }));
  assert.match(
    config(template("sea_search", presets), presets, aircraft, site),
    /skill_args = 600 300 60 12 0.3 0.25/
  );
  const { grid, step } = elevations(plan, site);
  assert.equal(grid.length, 65 ** 2);
  assert.equal(grid[32 * 65 + 32], 0);
  assert.equal(grid[32 * 65 + 33], step / 5);
  assert.throws(() => elevations(plan, { ground: () => null } as unknown as Ground));
  assert.throws(() => validate({ ...plan, area: [1, 2, 3, 4] }));
  assert.throws(() => validate({ ...plan, site: "../live" }));
  assert.throws(() => validate({ ...plan, id: ["wildfire"] } as unknown as Plan));
});
test("Replay instructions accept only bounded simulator actions in order", () => {
  const recording = {
    version,
    plan,
    t: 5,
    commands: [
      [0, "wind", 10, 235],
      [2, "outage", "link_losses", 30],
    ],
  };
  assert.deepEqual(replaySpec(recording).commands, recording.commands);
  for (const commands of [
    [[1, "constructor"]],
    [[0, "fail", 7]],
    [
      [2, "fail", 1],
      [1, "fail", 0],
    ],
    [[0, "outage", "link_losses", Infinity]],
  ]) {
    assert.throws(() => replaySpec({ ...recording, commands }));
  }
  // What the page lets one draw is what a shared link takes.
  for (const [n, e, r, fits] of [[24000, -24000, 15, true], [0, 0, 30000, true], [24001, 0, 50, false], [0, -24001, 50, false], [0, 0, 30001, false], [0, 0, 14, false], [NaN, 0, 50, false]] as const) {
    assert.equal(zoneFits(n, e, r), fits);
    const share = () => replaySpec({ ...recording, commands: [[0, "zone", "gps_jammers", n, e, r]] });
    if (fits) share();
    else assert.throws(share);
  }
});
test("Losing contact freezes reports, excludes coverage and preserves engineering truth", () => {
  const rec = new Recorder(plan, { agents: 1 } as Layers, site as FieldSite);
  rec.push(state(0, 130));
  rec.push(state(1, 300, 0));
  rec.push(state(2, 300));
  const stale = rec.frames[1].reports[0];
  assert.deepEqual(stale.p, [130, 0, 40]);
  assert.equal(stale.seen, 0);
  assert.equal(rec.frames[1].agents[0].p[0], 301);
  assert.deepEqual(
    rec.events.map((e) => e.kind),
    ["telemetry_lost", "telemetry_restored"]
  );
  const heat = new Coverage(rec);
  const before = heat.seek(0);
  assert.ok(before.seen > 0);
  assert.deepEqual(heat.seek(1), before);
  assert.ok(heat.seek(2).seen > before.seen);
  assert.deepEqual(heat.seek(0), before);
  assert.equal(rec.at(1.7), 1);
  assert.equal(report({ ...state(1, 100).agents[0], alive: 0 } as FrameAgent, stale, 1).outcome, "failed");
});
test("Personal hangar groups can be changed without affecting the model catalogue", () => {
  const before = Object.keys(models);
  assert.equal(hangarGroup("vbat"), "reusable");
  assert.equal(hangarGroup("mavic3"), "reusable");
  assert.equal(hangarGroup("evomax"), "reusable");
  assert.equal(hangarGroup("shahed136"), "single");
  assert.equal(hangarGroup("akinci"), "reusable");
  // Every aircraft starts in one of the two drone types: the 15 one-way designs in Single-use.
  const groups = Object.keys(models).map((id) => hangarGroup(id));
  assert.equal(groups.filter((g) => g === "single").length, 15);
  assert.equal(groups.filter((g) => g === "reusable").length, 32);
  assert.equal(hangarGroup("vbat", { vbat: "" }), "");
  assert.equal(hangarGroup("vbat", { vbat: "unknown" }), "reusable");
  assert.equal(hangarGroup("example", { example: "single" }), "single");
  assert.equal(hangarGroup("example"), "");
  assert.deepEqual(Object.keys(models), before);
});
test("Every aircraft, single-use or reusable, flies in plans with its own airframe class", () => {
  assert.equal(hangarGroup("lucas"), "single");
  const descriptions = new Set<string>();
  for (const id of Object.keys(models)) {
    const entry = aircraft.find((a) => a.id === id);
    assert.ok(entry?.summary?.trim() && !descriptions.has(entry.summary), "Each aircraft needs its own description");
    descriptions.add(entry!.summary);
    const p = validate({ ...template("sandbox", presets, entry), preset: false, count: 2, fleet: [id, "bolt"] });
    assert.equal(p.profile, id);
    assert.match(config(p, presets, aircraft, site), new RegExp("airframes = " + proxy[id] + " multirotor\\n"));
  }
});
test("The hangar dropdown fits whole rows below its field and keeps the selected option visible", () => {
  assert.deepEqual(pickerWindow(6, 1, 400, 35), { first: 0, count: 6 });
  assert.deepEqual(pickerWindow(42, 41, 490, 35), { first: 29, count: 13 });
  assert.deepEqual(pickerWindow(42, 21, 194, 35), { first: 19, count: 5 });
  assert.deepEqual(pickerWindow(42, 0, 194, 35), { first: 0, count: 5 });
  assert.deepEqual(pickerWindow(1, 0, 24, 35), { first: 0, count: 1 });
});
test("Hangar sorting starts with aircraft names and leaves the plan order intact", () => {
  const before = aircraft.map((entry) => entry.id);
  assert.deepEqual(Object.values(hangarSorts), [
    "Name", "Country", "Creation date", "Avg cost", "Max speed", "Max range", "Max height",
  ]);
  const names = hangarOrder(aircraft).map(({ id }) => models[id]);
  const natural = (a: string, b: string) => a.localeCompare(b, "en", { numeric: true, sensitivity: "base" });
  assert.deepEqual(names, Object.values(models).sort(natural));
  assert.ok(names.indexOf(models.mq9) < names.indexOf(models.mq28));
  const countryNames = hangarOrder(aircraft, "country").map(({ id }) => countries[origins[id]]);
  assert.deepEqual(countryNames, [...countryNames].sort((a, b) => a.localeCompare(b, "en")));
  const cameras = aircraft.filter(({ id }) => ["mavic3", "evomax"].includes(id));
  const values = (by: HangarSort, ascending?: boolean) => hangarOrder(cameras, by, ascending).map((row) => row.value);
  assert.deepEqual(values("date"), [2023, 2021]);
  assert.deepEqual(values("date", true), [2021, 2023]);
  assert.deepEqual(values("cost"), [10000, 2200]);
  assert.deepEqual(values("speed"), [80, 75]);
  assert.deepEqual(values("range"), [30, 20]);
  assert.deepEqual(values("height"), [7000, 6000]);
  const costs = hangarOrder(aircraft, "cost");
  assert.ok(costs.some(({ label, value }) => label === "~$6.8 million" && value === 6800000));
  for (const by of Object.keys(hangarSorts) as HangarSort[]) {
    const up = hangarOrder(aircraft, by, true);
    const down = hangarOrder(aircraft, by, false);
    assert.deepEqual(up.map((r) => r.value), down.reverse().map((r) => r.value));
    assert.deepEqual(up, hangarOrder([...aircraft].reverse(), by, true), "deterministic ties for " + by);
  }
  assert.deepEqual(aircraft.map((entry) => entry.id), before);
});
test("Hangar debut estimates are sourced and marked, and absent dates always sort last", () => {
  const dates = hangarOrder(aircraft, "date");
  for (const { id, debut } of aircraft as Required<AircraftPreset>[]) {
    assert.ok(Number.isInteger(debut.year) && debut.year > 1900, id);
    assert.ok(debut.basis, id);
    if (debut.estimated) assert.match(debut.source!, /^https:\/\//, id);
    assert.equal(dates.find((row) => row.id === id)!.label, (debut.estimated ? "~" : "") + debut.year);
  }
  const sample = [{ id: "mavic3" }, { id: "evomax", debut: { year: 2023 } }];
  for (const asc of [true, false]) assert.equal(hangarOrder(sample, "date", asc).at(-1)!.id, "mavic3");
});
test("Every hangar aircraft lists cost, speed, height and range", () => {
  assert.deepEqual(Object.keys(specs).sort(), Object.keys(models).sort());
  for (const [id, row] of Object.entries(specs)) {
    assert.equal(row.length, 4, id);
    const [cost, speed, height, range] = row;
    assert.match(cost, /^~?\$[\d,.]+( million)?$/, id);
    assert.match(speed, /^~?[\d,]+ km\/h$/, id);
    assert.match(height, /^~?[\d,]+ m$/, id);
    assert.match(range, /^~?[\d,]+ km$/, id);
  }
});
test("Pages carry no inline scripts and the dashboard has no hand-written JavaScript", () => {
  // Every script is TypeScript compiled into build-web/; only vendored libraries stay .js.
  const listed = (dir: string): string[] =>
    readdirSync(new URL(dir, base), { withFileTypes: true }).flatMap((e) =>
      e.isDirectory() ? (e.name === "vendor" ? [] : listed(dir + e.name + "/")) : [dir + e.name]
    );
  const files = listed("dashboard/");
  assert.deepEqual(files.filter((f) => /\.[cm]?js$/.test(f)), []);
  for (const page of files.filter((f) => f.endsWith(".html")))
    assert.doesNotMatch(file(page), /<script(?![^>]*\bsrc=)[^>]*>/, page + " has an inline script");
});
test("The offline hangar includes all aircraft and the station module graph", () => {
  const manifest = file("dashboard/live/offline.ts");
  assert.deepEqual(Object.keys(origins).sort(), Object.keys(models).sort());
  for (const code of new Set(Object.values(origins))) {
    const flag = "flag-" + code + ".svg";
    assert.ok(existsSync(new URL("dashboard/live/assets/vendor/" + flag, base)));
    assert.ok(manifest.includes(JSON.stringify(flag)), "Missing offline flag " + flag);
  }
  const modules = new Set(["station.js", "worker.js"]);
  for (const name of modules) {
    assert.ok(manifest.includes(JSON.stringify(name)), "Missing offline module " + name);
    // The manifest names the compiled .js files; the sources import each other as .ts.
    const source = file("dashboard/live/" + name.replace(/\.js$/, ".ts"));
    for (const [, dependency] of source.matchAll(/(?:from|import)\s+["']\.\/([^"']+)\.ts["']/g))
      modules.add(dependency + ".js");
  }
  for (const id of Object.keys(models)) {
    assert.ok(manifest.includes(JSON.stringify(id)), "Missing offline aircraft " + id);
    // The gallery shows a picture of each aircraft, so that it need not load every model.
    const picture = readFileSync(new URL("dashboard/live/assets/aircraft/thumb/" + id + ".webp", base));
    assert.ok(picture.subarray(8, 12).toString() === "WEBP" && picture.length < 40_000, "Gallery picture of " + id);
  }
});
test("Studio looks toward the nose of every +X-forward model, including X-BAT", () => {
  const [x, y, depth] = previewBasis(...studioAngles)(1, 0, 0);
  assert.ok(x < 0 && y < 0 && depth < 0);
});
test("Hangar framing contains the full sweep of offset rotors on each Blender axis", () => {
  const pivot = [0.32, -0.16, 0.45];
  for (const [axis, tip, sweep] of [
    ["X", [0, 1, 0], (c, s) => [0, c, s]],
    ["Y", [1, 0, 0], (c, s) => [c, -s, 0]],
    ["Z", [0, 0, 1], (c, s) => [s, 0, c]],
  ] as [string, number[], (c: number, s: number) => number[]][]) {
    const points = previewPoints([
      { name: "Rotor_" + axis + "_CW_0", pivot, vertices: [...tip, 0, 0, 0, 0, 0, 0, 0] },
    ]);
    for (const angles of [studioAngles, [0, Math.PI / 2], [Math.PI / 2, 0]] as [number, number][]) {
      const project = previewBasis(...angles);
      const aspect = 1120 / 660;
      const { offset, scale } = previewFrame(points, project, aspect);
      for (let i = 0; i < 96; i++) {
        const a = (i * Math.PI) / 48;
        const tipAt = sweep(Math.cos(a), Math.sin(a)).map((v, j) => v + pivot[j]) as Vec3;
        const [x, y] = project(...tipAt);
        assert.ok(Math.abs(x + offset[0]) * scale <= 0.86001);
        assert.ok(Math.abs(y + offset[1]) * scale * aspect <= 0.86001);
      }
    }
  }
});
test("A packed model comes back as Blender exported it", () => {
  for (const path of ["aircraft/mq9", "aircraft/f16-cockpit", "ships/nsc_758"]) {
    const was = decode(new Uint8Array(readFileSync(new URL("dashboard/live/assets/" + path + ".glb", base))).buffer, path.startsWith("ships"));
    const parts = unpack(new Uint8Array(pack(was)).buffer);
    const rest = (all: MeshPart[]) => all.map(({ vertices, pivot, axis, ...part }) => ({ ...part, turn: [...pivot, ...axis].map((v) => v + 0) })); // JSON has no -0
    assert.deepEqual(rest(parts), rest(was), path);
    parts.forEach(({ vertices }, n) => {
      const wide = vertices.reduce((most, v, i) => (i % 10 < 3 ? Math.max(most, Math.abs(v)) : most), 0);
      const off = Array(10).fill(0);
      vertices.forEach((v, i) => (off[i % 10] = Math.max(off[i % 10], Math.abs(v - was[n].vertices[i]))));
      assert.equal(vertices.length, was[n].vertices.length);
      assert.ok(Math.max(...off.slice(0, 3)) <= wide / 60000 && Math.max(...off.slice(3, 9)) < 0.0006 && off[9] === 0, path + " " + off);
    });
  }
});
const gearBays = ["mq9", "mq1b", "rq4b", "avenger", "x47b", "tb2", "akinci", "aksungur", "wingloong2", "hermes900", "mq28", "neuron", "fury", "roadrunner"];
const landingGear = [...gearBays, "ghostx", "vampire", "mq8b", "mq8c", "rq7b", "liutyi", "mohajer6", "ch95"];
test("Blender exports use finite geometry, separate rotor pivots and the NED body frame", () => {
  for (const id of Object.keys(models)) {
    const bytes = readFileSync(new URL("dashboard/live/assets/aircraft/" + id + ".glb", base));
    const parts = decode(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength));
    const gear = parts.find((b) => b.name === "Gear"),
      stowed = parts.find((b) => b.name === "Stowed");
    assert.equal(!!gear, landingGear.includes(id), id + " landing gear");
    assert.equal(!!stowed, gearBays.includes(id), id + " gear bay doors");
    if (gear) {
      // Nothing else may reach as low as the wheels or skids, or part of a leg stayed in the airframe.
      const lowest = (b: MeshPart) => b.vertices.reduce((low, v, i) => (i % 10 === 1 ? Math.min(low, v) : low), Infinity);
      for (const part of parts) if (part !== gear && !part.name.startsWith("Rotor_")) assert.ok(lowest(part) > lowest(gear), id);
    }
    assert.equal(
      parts.filter((b) => b !== gear && b !== stowed).length,
      {
        fury: 1, omen: 3, roadrunner: 1, anvil: 5, altius600: 2,
        vbat: 2, xbat: 1, bolt: 5, ghostx: 3, mq9: 2, mq1b: 2, mq8b: 3, rq4b: 1, rq7b: 2, mq8c: 3,
        lucas: 2, x47b: 1, neuron: 1, shahed238: 1, shahed136: 2, avenger: 1, akinci: 3, aksungur: 3,
        mavic3: 5, evomax: 5,
        lancet: 2, switchblade600: 2, hx2: 5, warmate: 2, hornet: 2, harop: 2, fp1: 2, liutyi: 2,
        gerbera: 2, molniya: 3, ram2x: 2, mq28: 1, fpv: 5, vampire: 7, orlan10: 2, leleka: 2, shark: 2,
        tb2: 2, mohajer6: 2, ch95: 2, wingloong2: 2, hermes900: 2,
      }[id]
    );
    assert.ok(parts.find((b) => b.name === "Body")!.indices.length > 3000);
    const points = previewPoints(parts);
    for (const angles of [studioAngles, [0, Math.PI / 2], [Math.PI / 2, 0], [1.1, -0.8]] as [number, number][]) {
      const project = previewBasis(...angles);
      const aspect = 1120 / 660;
      const { offset, scale } = previewFrame(points, project, aspect);
      let edge = 0;
      for (let i = 0; i < points.length; i += 3) {
        const [u, v] = project(points[i], points[i + 1], points[i + 2]);
        edge = Math.max(edge, Math.abs(u + offset[0]), aspect * Math.abs(v + offset[1]));
      }
      assert.ok(Math.abs(edge * scale - 0.86) < 1e-6, id + " should fit inside its preview");
    }
    // The finish has 1 added on coated paint and 2 on bare metal, which these aircraft have so far.
    const finishes = new Set(parts.flatMap((b) => [...b.vertices.filter((_, i) => i % 10 === 9)].map(Math.floor)));
    assert.deepEqual([...finishes].sort(), ["mq9", "vbat", "xbat", "fury", "omen", "roadrunner", "anvil", "altius600"].includes(id) ? [0, 1, 2] : [0], id + " finishes");
    for (const part of parts) {
      assert.ok(part.vertices.every(Number.isFinite));
      assert.ok(part.indices.every((x) => x < part.vertices.length / 10));
      if (part.name.startsWith("Rotor_")) assert.ok(Math.hypot(...part.pivot) > 0.1);
    }
  }
  const forward = pose([1, 0, 0, 0], 1, 0, 0);
  assert.equal(forward[0], 1);
  assert.equal(pose([1, 0, 0, 0], 0, 1, 0)[2], 1);
  assert.equal(pose([1, 0, 0, 0], 0, 0, 1)[1], 1);
  assert.ok(pose([Math.SQRT1_2, 0, Math.SQRT1_2, 0], 1, 0, 0)[2] > 0.99);
});
const wasm = new URL("build-wasm/kestrel_live.js", base);
test(
  "The actual WebAssembly simulation returns the two lost lanes, deck and sensor samples",
  { skip: !existsSync(wasm) },
  async () => {
    const engine = new Engine(await createRequire(import.meta.url)("../../build-wasm/kestrel_live.js")());
    engine.start("agents = 2\nduration = 10\n", 1);
    engine.advance(0.5);
    engine.command("wind", 9, 200);
    const at = engine.time(), expected = engine.read("export");
    engine.advance(0.5);
    engine.command("fail", 1);
    assert.equal(engine.exportAt(at), expected);
    assert.notEqual(engine.read("export"), expected);
    const flat: Ground = { ground: () => 0, baseHeight: 0 };
    for (const model of aircraft) {
      const p = template("sandbox", presets, model);
      engine.start(config({ ...p, grid: true }, presets, aircraft, flat), p.seed);
      engine.advance(1);
      assert.equal(engine.state().agents.length, p.count);
    }
    for (const id of Object.keys(missions)) {
      const p = template(id, presets);
      const layers = engine.start(config(p, presets, aircraft, flat), p.seed);
      assert.equal(layers.agents, p.count);
      assert.equal(engine.state().agents[0].gyro.length, 3);
      if (!["sandbox", "wildfire", "sea_search"].includes(id)) continue;
      const rec = new Recorder(p, layers, site as FieldSite);
      rec.push(engine.state());
      while (!rec.frames.at(-1)!.finished && rec.frames.length < 2400) {
        engine.advance(0.5);
        rec.push(engine.state());
      }
      const data = summary(rec);
      assert.ok(data.finished);
      if (id === "sandbox") {
        assert.deepEqual(
          layers.lanes,
          Array.from({ length: 7 }, (_, i) => [150, -450 + 150 * i, 900, -450 + 150 * i])
        );
        assert.equal(data.done, 7);
        assert.equal(data.completed, 3);
        const partial = rec.frames.findIndex((f) => f.lanes.some((l) => l[1] >= 0));
        assert.ok(partial > 0);
        assert.equal(summary(rec, partial).surveyed, null);
        const firstComplete = rec.frames.find((f) => f.lanes.every((l) => l[1] >= 0))!;
        assert.ok(data.surveyed! > 0 && Math.abs(firstComplete.t - data.surveyed!) <= 0.51);
        assert.equal(data.surveyed, firstComplete.surveyed);
      } else if (id === "wildfire") {
        assert.equal(data.reassignments, 2);
        assert.equal(data.done, 7);
        assert.ok(rec.frames[116].reports[1].lost);
        assert.equal(data.completed, 2);
      } else {
        assert.equal(data.total, 0);
        assert.ok(data.agents[0].deck!.onDeck);
        assert.ok(rec.frames.at(-1)!.agents[0].observations!.length > 0);
      }
    }
  }
);

test("The planner rejects flights longer than the recorder and clears presets for skills", () => {
  const rotor = aircraft.find((a) => a.id === "mavic3");
  const long = { ...template("sandbox", presets, rotor), count: 1, alt: 6000 };
  assert.throws(() => validate(long), /two hours/);
  assert.throws(() => config(long, presets, aircraft, site), /two hours/);
  const fast = template("sandbox", presets, aircraft.find((a) => a.id === "xbat"));
  for (const skill of ["orbit", "expanding_square"] as const) {
    const p = changeSkill(fast, skill, presets);
    assert.deepEqual(p.area, template("sandbox", presets).area);
    assert.equal(p.preset, false);
    assert.equal(p.alt, 40);
    assert.equal(p.count, 1);
    assert.doesNotMatch(config(p, presets, aircraft, site), /wing_speed|battery_drain_wing/);
    assert.throws(() => validate({ ...p, preset: true }), /survey/);
  }
});

test("Lost aircraft transfers and the model schedule render in both reports", (t) => {
  const old = globalThis.window;
  globalThis.window = { KESTREL_BUILD: "test" } as Window & typeof globalThis;
  t.after(() => {
    if (old === undefined) delete (globalThis as Partial<typeof globalThis>).window;
    else globalThis.window = old;
  });
  const model = aircraft.find((a) => a.id === "xbat");
  const p = template("sandbox", presets, model);
  const seconds = estimate(p, model).seconds;
  assert.notEqual(seconds, estimate(p).seconds);
  const c = { pct: 100, total: 1, seen: 1, overlap: 0, stale: 0 } as CoverageStats;
  for (const kind of ["shot_down", "agent_failed", "crashed", null]) {
    const rec = new Recorder(p, { agents: 2 } as Layers, site as FieldSite, seconds);
    for (const time of [0, 5, 8]) {
      const f = state(time, 100);
      f.agents.push({ ...f.agents[0], id: 1 });
      f.agents[0].alive = time ? 0 : 1;
      if (time === 5 && kind) f.events.push([time, 0, kind, ""]);
      f.lanes = [[time === 8 ? 1 : 0, -1]];
      rec.push(f);
    }
    assert.equal(summary(rec).reassignments, 1);
    const brief = briefDebrief(rec, 2, c, [{ t: 5, label: "Handoff", selected: 1 }], []);
    // The flight recorder's buttons come below the debrief's own, each once.
    const order = ["report", "first", "latest", "debug", "annotate", "observations", "export", "csv", "surface"].map((id) => brief.split(`data-act="${id}"`));
    assert.ok(order.every((parts) => parts.length === 2), "each button once");
    assert.ok(order.every(([before], i) => !i || before.length > order[i - 1][0].length), "in this order");
    assert.match(brief, /data-time="5"[^]*Handoff/);
    const report = reportView(rec, 2, c, [], [], [], new Set());
    for (const view of [brief, report]) {
      assert.match(view, /reassigned 1 lane/);
      if (kind) assert.match(view, /3\.0 s after the loss/);
    }
    assert.ok(report.includes(clock(seconds) + " / " + clock(8)));
    assert.match(workload(rec, 2, 0, c), /Est. time left/);
  }
});

test("The lane of a seventh aircraft has a color, and an unassigned one none", () => {
  const rec = new Recorder(plan, { agents: 1 } as Layers, site as FieldSite);
  const f = state(0, 1);
  f.lanes = [[6, -1], [-1, -1]];
  rec.push(f);
  const strip = workload(rec, 0, 0, { pct: 0, total: 1, seen: 0, overlap: 0, stale: 0 } as CoverageStats);
  assert.ok(strip.includes("background:" + colors[0]));
  assert.equal(strip.split("background:var(--edge)").length, 2);
});

test("Cached debrief agrees with a fresh calculation on replay and after a command", () => {
  const rec = new Recorder(plan, { agents: 1 } as Layers, site as FieldSite);
  rec.push(state(0, 1));
  const start = summary(rec);
  rec.push(state(1, 2, 0));
  rec.push(state(2, 3));
  const end = summary(rec);
  assert.equal(summary(rec), end);
  assert.equal(end.agents[0].availability, 2 / 3);
  assert.deepEqual(summary(rec, 0), start);
  assert.deepEqual(summary(rec), end);
  rec.action(2, "wind", [10, 235]);
  assert.equal(summary(rec).events.at(-1)!.kind, "instructor");
  assert.equal(end.events.length, 2);
});

test("Tutorial follows the preflight button as it scrolls into the Plan panel", () => {
  const card = { width: 310, height: 132 };
  const rail = { top: 150, bottom: 750 };
  const positionAt = (top: number) => guidePosition(
    { left: 1050, top, width: 160, height: 36, bottom: top + 36 }, rail, card, 1440, 900
  );
  const below = positionAt(980);
  assert.equal(below.edge, 1);
  assert.ok(below.angle > 0 && below.y <= rail.bottom);
  const visible = positionAt(660);
  assert.equal(visible.edge, 0);
  assert.equal(visible.angle, 0);
  assert.equal(visible.y, 678);
  assert.ok(visible.left + card.width < visible.x && visible.x < 1050);
  assert.equal(positionAt(70).edge, -1);
});

test("Tutorial text leaves the aircraft selector and its arrow clear on phones", () => {
  for (const [width, height] of [[320, 640], [390, 844], [667, 375], [844, 390]]) {
    const target = { left: 22, top: height / 2 - 16, bottom: height / 2 + 16, width: width - 44, height: 32 };
    const card = { width: Math.min(310, width - 24), height: 132 };
    const pos = guidePosition(target, { top: -180, bottom: 1600 }, card, width, height);
    assert.ok(pos.left >= 0 && pos.left + card.width <= width);
    assert.ok(pos.top >= target.bottom && pos.top + card.height <= height);
    assert.equal(pos.angle, -90);
    assert.ok(pos.x >= target.left && pos.x <= target.left + target.width);
    assert.ok(pos.top >= pos.y + 88 || pos.left > pos.x + 24);
  }
});

test("a list is not redrawn while one of its buttons is held down", () => {
  const page = new EventTarget();
  let now = 0;
  const pressed = pressWatch(page, () => now);
  const send = (type: string, on = "button") =>
    page.dispatchEvent(Object.defineProperty(new Event(type), "target", { value: { closest: (names: string) => names.split(",").includes(on) || null } }));
  assert.equal(pressed(), false);
  send("pointerdown");
  assert.equal(pressed(), true);
  send("pointerup");
  assert.equal(pressed(), false);
  send("pointerdown", "canvas"); // the map may be dragged while it plays
  assert.equal(pressed(), false);
  send("pointerdown");
  now = 1500; // let go outside the window, say
  assert.equal(pressed(), false);
});

test("a picture is drawn when something in it has changed, and again once it was forgotten", () => {
  const changed = changes(),
    camera = {};
  assert.deepEqual([changed(camera, 1), changed(camera, 1), changed(camera, 2), changed({}, 2)], [true, false, true, true]);
  assert.equal(changed(camera, 2), true);
  changed(); // the page was out of sight
  assert.equal(changed(camera, 2), true);
});

test("a list drawn anew keeps the keyboard on the same row, wherever that is now", () => {
  const real = globalThis.document,
    page = { activeElement: null as unknown };
  const row = (dataset: object) => {
    const e = { dataset, focus: () => (page.activeElement = e) };
    return e;
  };
  let rows = [row({ event: "3" }), row({ event: "2" })];
  const list = { contains: (e: unknown) => rows.includes(e as any), querySelectorAll: () => rows, replaceChildren: (...next: typeof rows) => (rows = next) };
  const fill = (...next: typeof rows) => (refill(list as any, next as any), page.activeElement);
  try {
    globalThis.document = page as any;
    rows[1].focus();
    const next = [row({}), row({ event: "4" }), row({ event: "3" }), row({ event: "2" })];
    assert.equal(fill(...next), next[3]);
    const elsewhere = row({ event: "4" });
    elsewhere.focus();
    assert.equal(fill(row({ event: "4" })), elsewhere); // the keyboard was not in the list
  } finally {
    globalThis.document = real;
  }
});

test("a finger can draw on the station's map", () => {
  // Leaflet lets it scroll the page as soon as dragging the map is off, and the browser then cancels the drawing.
  const css = readFileSync(new URL("../../dashboard/live/station.css", import.meta.url), "utf8");
  assert.match(css, /#geo-map\.drawing \{[^}]*touch-action:none/);
});
