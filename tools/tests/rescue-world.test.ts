import test from "node:test";
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { createRequire } from "node:module";
import { Engine, Recorder } from "../../dashboard/live/recorder.ts";
import { config, template } from "../../dashboard/live/missions.ts";
import { objectivePlan } from "../../dashboard/live/commander.ts";
import { ellipse, rescueTracks } from "../../dashboard/live/rescue-world.ts";
import { worldPanel } from "../../dashboard/live/rescue-view.ts";
import type { Observation } from "../../dashboard/live/recorder.ts";
import type { FieldSite } from "../../dashboard/live/geography.ts";

const sample = (n: number, overrides: Partial<Observation> = {}) => ({
  sensor: "optical", id: 1, n, e: 20, hits: 4, last: 1, at: 1, cov: [1, 0, 1], ...overrides,
});
const frame = (t: number, rows: object[][], disconnected: number[] = []) => ({
  t,
  reports: rows.map((observations, i) => ({ observations, lost: disconnected.includes(i), seen: t })),
  agents: rows.map((observations) => ({ observations, alive: true })),
});
const recording = (...frames: object[]) => ({ layers: { rescue_drift: [0, 0] }, frames }) as unknown as Recorder;

test("Rescue fusion associates by geometry, protects neighbours and keeps correlated uncertainty", () => {
  const rec = recording(frame(1, [
    [sample(10), sample(12, { id: 2 }), sample(11.8, { sensor: "thermal" })],
    [sample(10.6), sample(90, { id: 2 })],
  ]));
  const tracks = rescueTracks(rec, 0);
  assert.equal(tracks.length, 3);
  assert.deepEqual(tracks.map((t) => t.sources.length), [2, 2, 1]);
  assert.ok(Math.abs(tracks[0].n - 10.3) < 1e-6);
  assert.ok(tracks[0].cov[0] >= 1);
  assert.equal(tracks[1].sources[1].sensor, "thermal");
  assert.equal(tracks[2].sources[0].agent, 1);
  assert.deepEqual(ellipse([4, 0, 1]), { major: 4, minor: 2, angle: 0 });
  assert.match(worldPanel(rec.frames[0], tracks, -1, 2), /thermal #1/);
});

test("Station ignores unsent observations, catches up on reconnect and reconstructs earlier playback", () => {
  const rec = recording(
    frame(1, [[sample(10)], []]),
    frame(5, [[sample(10)], [sample(10.3, { at: 5, last: 5 }), sample(300, { id: 2, at: 5, last: 5 })]], [1]),
    frame(9, [[sample(10)], [sample(10.3, { at: 9, last: 5 }), sample(300, { id: 2, at: 9, last: 5 })]]),
  );
  const before = rescueTracks(rec, 1);
  assert.equal(before.length, 1);
  assert.equal(before[0].sources.length, 1);
  assert.equal(rescueTracks(rec, 1, 1).length, 2);
  const after = rescueTracks(rec, 2);
  assert.equal(after.length, 2);
  assert.equal(after[0].sources.length, 2);
  assert.equal(after[1].sources[0].received, 9);
  assert.equal(after[1].age, 4);
  assert.deepEqual(rescueTracks(rec, 1), before);
  assert.deepEqual(rescueTracks(rec, 2), after);
});

test("Repeated cumulative reports age, grow, drift and never count as fresh hits", () => {
  const rec = recording(
    frame(1, [[sample(10)]]),
    frame(91, [[sample(37, { at: 91 })]]),
    frame(92, [[sample(37.3, { at: 92, last: 92, hits: 9 })]]),
  );
  rec.layers.rescue_drift = [0.3, 0.25];
  const [first] = rescueTracks(rec, 0);
  const [old] = rescueTracks(rec, 1);
  assert.equal(old.score, first.score / 2);
  assert.ok(old.cov[0] > first.cov[0]);
  assert.ok(Math.abs(old.n - 37) < 1e-6);
  assert.equal(old.history.length, 1);
  const [fresh] = rescueTracks(rec, 2);
  assert.equal(fresh.history.length, 2);
  assert.equal(fresh.sources.length, 1);
  assert.equal(fresh.age, 0);
  assert.equal(fresh.id, first.id);
});

const wasm = new URL("../../build-wasm/kestrel_live.js", import.meta.url);
test("Mountain rescue fuses real optical and thermal WASM outputs across aircraft", {
  skip: !existsSync(wasm),
}, async () => {
  const engine = new Engine(await createRequire(import.meta.url)("../../build-wasm/kestrel_live.js")());
  const presets = { sandbox: { title: "sandbox", text: "comm_drop=0.2\ncomm_range=1500\nfence_radius=1200\nduration=900" } };
  const plan = template("mountain", presets);
  const layers = engine.start(config(plan, presets, [], { ground: () => 0, baseHeight: 0 }), plan.seed);
  const rec = new Recorder(plan, layers, { ground: () => 0, baseHeight: 0 } as unknown as FieldSite);
  assert.equal(plan.count, 3);
  assert.deepEqual(layers.rescue_drift, [0, 0]);
  rec.push(engine.state());
  for (let i = 0; !rec.frames.at(-1)!.finished && i < 1200; i++) {
    engine.advance(0.5);
    rec.push(engine.state());
  }
  assert.ok(rec.frames.at(-1)!.finished);
  const tracks = rescueTracks(rec, rec.frames.length - 1);
  assert.ok(tracks.some((t) => new Set(t.sources.map((s) => s.agent)).size > 1));
  assert.ok(tracks.some((t) => new Set(t.sources.map((s) => s.sensor)).size === 2));
  assert.ok(tracks.every((t) => [t.n, t.e, ...t.cov, t.score].every(Number.isFinite)));
  assert.deepEqual(rescueTracks(rec, 0), []);
});

test("A V-BAT fleet banking over the search does not turn ten people into a hundred", {
  skip: !existsSync(wasm),
}, async () => {
  const engine = new Engine(await createRequire(import.meta.url)("../../build-wasm/kestrel_live.js")());
  const presets = { sandbox: { title: "sandbox", text: "comm_drop=0.2\ncomm_range=1500\nfence_radius=1200\nduration=900" } };
  const draft = { ...template("sandbox", presets), profile: "vbat", preset: false, count: 3 };
  const plan = objectivePlan(draft, { goal: "rescue", minutes: 12, reserve: 20, coverage: 90 }, 1);
  assert.equal(plan.count, 3);
  const layers = engine.start(config(plan, presets, [], { ground: () => 0, baseHeight: 0 }), 1);
  assert.equal(layers.airframe, "tailsitter");
  const rec = new Recorder(plan, layers, { ground: () => 0, baseHeight: 0 } as unknown as FieldSite);
  rec.push(engine.state());
  while (!rec.frames.at(-1)!.finished) {
    engine.advance(0.5);
    rec.push(engine.state());
  }
  const found = rescueTracks(rec, rec.frames.length - 1).length;
  assert.ok(found >= 7 && found <= 16, `${found} shared tracks for ten people`);
});
