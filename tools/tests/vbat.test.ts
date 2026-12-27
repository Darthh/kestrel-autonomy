import assert from "node:assert/strict";
import { readFileSync, statSync } from "node:fs";
import test from "node:test";
import { DRONE, KNOT, Patrol, TYPES, apart, bearing, compass, lead, position, wrap } from "../../dashboard/live/vbat-model.ts";
import type { Track } from "../../dashboard/live/vbat-model.ts";

const live = new URL("../../dashboard/live/", import.meta.url);
const run = (p: Patrol, seconds: number, until = () => false) => {
  for (let k = 0; k < seconds * 10 && !until(); k++) p.step(0.1);
  return p;
};
const airborne = (seed: number) => {
  const p = new Patrol(seed);
  run(p, 5);
  p.launch();
  return run(p, 40, () => p.phase === "flying");
};
const smuggling = (k: Track) => !!TYPES[k.vessel.kind].smuggler;

test("the V-BAT rises off the moving flight deck on its tail and is on the wing within half a minute", () => {
  const p = new Patrol(3);
  run(p, 20);
  assert.equal(p.phase, "deck");
  assert.ok(apart(p.drone, p.deck) < 0.01 && p.drone.pitch === Math.PI / 2 && p.cutter.x > 100);
  p.launch();
  run(p, 10);
  assert.ok(p.drone.z > 20 && p.drone.pitch > 1.5, "still upright");
  run(p, 20);
  assert.equal(p.phase, "flying");
  assert.ok(Math.abs(p.drone.speed - DRONE.cruise) < 1 && p.drone.pitch < 0.25);
  run(p, 180);
  assert.ok(Math.abs(p.drone.z - 600) < 5);
});

test("every patrol can be won with the tools on the screen: search, lock, identify, alert", () => {
  for (const seed of [1, 2, 3, 4, 5, 6, 7, 8, 21, 77, 1234, 99999]) {
    const p = airborne(seed);
    p.search(true);
    p.camera.infrared = true;
    p.camera.width = 0.03;
    for (let k = 0; k < 3 * 36000 && p.phase !== "over"; k++) {
      p.step(0.1);
      if (k % 50) continue;
      // Fly to what sends no AIS, look at it, tell the cutter, then keep the camera on the one a boat is after.
      const open = p.tracks.find((t) => t.status === "unknown" && t.known >= 1);
      if (open) p.alert(smuggling(open) ? "suspect" : "harmless", open);
      const hunted = p.tracks.filter((t) => t.status === "suspect"),
        dark = p.tracks.filter((t) => t.status === "unknown" && !t.vessel.name).sort((a, b) => apart(a, p.drone) - apart(b, p.drone));
      const far = dark[0] ?? (p.tracks.filter(smuggling).length === 2 ? hunted[0] : undefined),
        next = hunted.find((t) => p.t - t.seen > 20 && p.visible(t.vessel)) ?? dark[0] ?? hunted[0];
      if (next && p.camera.lock !== next) p.lock(next);
      if (far) p.selected = far;
      if (far && p.drone.auto !== "orbit") p.steer("orbit");
      else if (!far && p.drone.auto !== "search") p.search(true);
      for (const t of hunted) if (t.vessel.alarmed !== undefined && !t.reported) p.alert("running", t), p.alert("helicopter", t);
    }
    assert.equal(p.phase, "over", `patrol ${seed} ended`);
    assert.equal(p.smugglers.filter((v) => v.held !== undefined).length, 2, `patrol ${seed}: ${p.radio.slice(-6).map((l) => l.text).join(" | ")}`);
    assert.equal(p.tally.innocent, 0);
    assert.ok(p.t < 2.5 * 3600);
  }
});

test("a suspect reported while both boats are on wrong trips gets the first one that is free", () => {
  const p = airborne(5);
  p.camera.infrared = true;
  const [liner, panga, skiff] = ["longliner", "panga", "skiff"].map((kind) => {
    const v = p.vessels.find((own) => own.kind === kind)!;
    Object.assign(p.drone, { x: v.x + 1500, y: v.y, z: 900, wantZ: 900 });
    run(p, 60, () => !!p.trackOf(v));
    p.alert("suspect", p.trackOf(v)!);
    return p.trackOf(v)!;
  });
  p.alert("helicopter", liner);
  assert.ok(!p.units.some((u) => u.goal === skiff));
  p.lock(skiff);
  p.steer("orbit");
  run(p, 5400, () => p.units.some((u) => u.goal === skiff));
  assert.ok(p.units.some((u) => u.id !== "helo" && u.goal === skiff));
  run(p, 5400, () => p.tally.innocent === 2);
  run(p, 600);
  assert.equal(p.tally.innocent, 2, "each innocent boat counts once, though the helicopter and a boat went to one of them");
  assert.deepEqual([liner.status, panga.status], ["cleared", "cleared"]);
});

test("a boarding ends when the helicopter stops a skiff the boat has been beside for half a minute", () => {
  const p = airborne(3),
    v = p.smugglers.find((s) => s.kind === "skiff")!;
  p["fix"](v, "Test");
  const track = p.tracks.find((t) => t.vessel === v)!,
    boat = p.units.find((u) => u.id !== "helo")!;
  Object.assign(track, { status: "suspect" });
  Object.assign(boat, { x: v.x, y: v.y, state: "alongside", since: 0, goal: track });
  run(p, 30);
  assert.ok(v.speed > 8 && v.held === undefined, "it still runs");
  v.disabled = true;
  run(p, 60);
  assert.ok(v.held !== undefined, "held");
});

test("a wrong alert costs a trip, and a boat without a fresh position asks for a ping", () => {
  const p = airborne(2);
  const fisher = p.vessels.find((v) => v.kind === "longliner")!;
  p.alert("suspect", p.trackOf(fisher)!);
  assert.equal(p.units.filter((u) => u.state === "going").length, 1);
  run(p, 5400, () => p.tally.innocent > 0);
  assert.equal(p.tally.innocent, 1);
  assert.equal(p.trackOf(fisher)!.status, "cleared");

  const q = airborne(4);
  q.camera.infrared = true;
  const skiff = q.vessels.find((v) => v.kind === "skiff")!;
  Object.assign(q.drone, { x: skiff.x + 2000, y: skiff.y, z: 900, wantZ: 900 });
  run(q, 4);
  const track = q.trackOf(skiff)!;
  q.alert("suspect", track);
  // The drone leaves, and the skiff turns away unseen.
  Object.assign(q.drone, { x: skiff.x + 40000, y: skiff.y });
  skiff.course = wrap(skiff.course + 1.5);
  run(q, 3600, () => q.radio.some((l) => l.text.includes("Ping it again")));
  assert.ok(q.radio.some((l) => l.text.includes("Ping it again")));
  Object.assign(q.drone, { x: skiff.x + 1500, y: skiff.y });
  q.lock(track);
  run(q, 1);
  assert.equal(q.ping()!.label, track.id);
  run(q, 1);
  assert.ok(!q.units.some((u) => u.asked));
});

test("infrared finds a dark hull that the daylight camera misses, and flying too low is heard", () => {
  const p = airborne(5),
    lpv = p.vessels.find((v) => v.kind === "lpv")!;
  Object.assign(p.drone, { x: lpv.x + 5000, y: lpv.y, z: 900, wantZ: 900 });
  assert.equal(p.visible(lpv), false);
  p.camera.infrared = true;
  assert.equal(p.visible(lpv), true);
  assert.equal(p.trackOf(lpv), undefined);
  Object.assign(p.camera, { on: true, az: bearing(p.drone, lpv), el: -Math.atan2(900, 5000), width: 0.03 });
  run(p, 4);
  const track = p.trackOf(lpv)!;
  assert.equal(track.source, "Camera");
  assert.equal(track.known, 1);
  assert.equal(lpv.alarmed, undefined);
  Object.assign(p.drone, { x: lpv.x, y: lpv.y, z: 300, wantZ: 300 });
  run(p, 1);
  assert.ok(lpv.alarmed !== undefined && p.tally.heard === 1);
});

test("the V-BAT lands on the moving flight deck from anywhere, is refuelled and takes off again", () => {
  for (const seed of [1, 2, 3, 4, 5, 6]) {
    const p = airborne(seed);
    // Some way off, to all sides, high and low, with the cutter on another course each time.
    Object.assign(p.drone, { heading: seed, wantZ: [200, 600, 1500][seed % 3] });
    p.cutter.heading = seed * 2;
    run(p, 60 * seed);
    p.land();
    assert.equal(p.drone.auto, "land");
    let hardest = 0,
      before = p.drone.z;
    run(p, 1500, () => {
      if (p.phase === "landing") hardest = p.drone.z - p.deck.z < 0.5 ? (before - p.drone.z) / 0.1 : 0;
      before = p.drone.z;
      return p.phase === "deck" || p.phase === "crashed";
    });
    assert.equal(p.phase, "deck", `patrol ${seed}: ${p.wreck.why || p.phase}`);
    assert.ok(hardest > 0 && hardest < 1.6, `patrol ${seed} came down at ${hardest.toFixed(1)} m/s`);
    assert.ok(apart(p.drone, p.deck) < 0.01 && p.drone.pitch === Math.PI / 2 && p.drone.airborne === 0);
    p.launch();
    run(p, 40, () => p.phase === "flying");
    assert.equal(p.phase, "flying");
  }
});

test("a V-BAT in the sea is a crash, and the patrol goes on until the next one is up", () => {
  const p = airborne(4);
  const down = (seconds: number, until: () => boolean) => {
    for (let k = 0; k < seconds * 10 && !until(); k++) p.step(0.1, { turn: 0, climb: -1, throttle: 0 });
  };
  p.drone.wantZ = p.drone.z = 400;
  // The key alone stops at the floor for as long as the drone is above it.
  down(20, () => false);
  assert.ok(p.drone.wantZ === DRONE.floor && p.phase === "flying");
  down(200, () => p.phase === "crashed");
  assert.equal(p.wreck.why, "Lost in the water");
  const at = p.t,
    boats = p.vessels.map((v) => v.x);
  run(p, 4.8);
  assert.equal(p.phase, "crashed");
  assert.ok(p.vessels.every((v, i) => v.x !== boats[i]), "the boats sail on");
  run(p, 0.4);
  assert.equal(p.phase, "launch");
  assert.ok(p.t - at < 5.5 && apart(p.drone, p.deck) < 1);
  run(p, 40);
  assert.equal(p.phase, "flying");
  // And a ship is no better.
  Object.assign(p.drone, { x: p.cutter.x, y: p.cutter.y, z: 12, wantZ: 12 });
  p.step(0.1);
  assert.equal(p.wreck.why, "Hit the cutter");
});

test("boats steer ahead of what they chase, and positions read as degrees and minutes", () => {
  const to = { x: 0, y: 10000, heading: Math.PI / 2, speed: 10 },
    at = lead({ x: 0, y: 0 }, to, 20);
  const time = at.x / 10;
  assert.ok(Math.abs(Math.hypot(at.x, at.y) - 20 * time) < 1);
  assert.deepEqual(lead({ x: 0, y: 0 }, { ...to, heading: 0, speed: 30 }, 20), { ...to, heading: 0, speed: 30 });
  assert.equal(position({ x: 0, y: 0 }), "01°31.2′N 091°02.4′W");
  assert.equal(compass(-Math.PI / 2), "270°");
  assert.equal(compass(2 * Math.PI - 0.001), "000°");
  assert.ok(Math.abs(TYPES.skiff.run / KNOT - 34) < 1e-9);
});

test("the page has every element its script asks for, and its files are saved for offline use", () => {
  const page = readFileSync(new URL("vbat.html", live), "utf8"),
    script = readFileSync(new URL("vbat.ts", live), "utf8"),
    offline = readFileSync(new URL("offline.ts", live), "utf8");
  for (const [, id] of script.matchAll(/\$(?:<\w+>)?\("([\w-]+)"\)/g)) assert.ok(page.includes(`id="${id}"`), id);
  for (const name of ["vbat.html", "vbat.css", "vbat.js", "vbat-model.js", "vbat-scene.js", "compass.js", "explosion.js", "touchdown.js"]) {
    assert.ok(offline.includes(JSON.stringify(name)), name);
    assert.ok(statSync(new URL(name.replace(".js", ".ts"), live)).size > 0);
  }
});
