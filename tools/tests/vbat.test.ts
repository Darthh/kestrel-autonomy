// What the page of V-BAT Sim gets from the engine. The patrol itself is tested in tests/test_patrol.cpp.
import assert from "node:assert/strict";
import { readFileSync, statSync } from "node:fs";
import test from "node:test";
import { ALERTS, BOX, CELL, ESCORTS, Patrol, SHIP_BEAM, SHIP_LENGTH, apart, fleet } from "../../dashboard/live/vbat-model.ts";
import { decode } from "../../dashboard/live/airframes.ts";
import { engine, needsEngine } from "./engine.ts";

const live = new URL("../../dashboard/live/", import.meta.url);
const idle = { turn: 0, climb: 0, throttle: 0 };

test("the page reads a patrol from the engine and gives it orders", needsEngine, () => {
  const p = new Patrol(engine, 5);
  assert.deepEqual([p.phase, p.vessels.length, p.units.length, p.tracks.length, p.covered.length], ["deck", 6, 3, 0, (BOX / CELL) ** 2]);
  p.call("launch");
  p.step(0.1, 400, idle);
  assert.equal(p.phase, "flying");
  assert.ok(p.drone.fuel < 12 * 3600 && p.advice.length > 0);
  // The radio comes line by line, and each only once.
  assert.equal(p.radio[0].text, "Green deck. V-BAT is cleared to launch.");
  assert.equal(new Set(p.radio.map((l) => l.t + l.text)).size, p.radio.length);
  const [first] = p.tracks;
  assert.equal(first.vessel, p.vessels.find((v) => v.name === first.vessel.name));
  p.call("select", 0);
  p.call("track");
  assert.ok(p.selected === first && p.camera.lock === first && p.camera.on);
  p.step(0.1, 10, idle);
  assert.ok(p.tracks[0] === first && p.camera.lock === first, "a contact stays the same object");
  assert.ok(first.visible && first.span > 0 && apart(first.now, first.vessel) < 20);
  assert.match(p.camera.place, /^\d\d°\d\d\.\d′[NS] \d{3}°\d\d\.\d′[EW]$/);
  assert.equal(p.call("ping"), 1);
  assert.deepEqual([p.pings.length, p.pings[0].n], [1, 1]);
  ALERTS.forEach((text, i) => {
    const lines = p.radio.length;
    p.call("alert", i);
    assert.equal(p.radio[lines].text, `Alert on ${first.id}: ${text.toLowerCase()}.`);
  });
  assert.equal(p.alerts, ALERTS.length);
  assert.ok(p.units.some((u) => u.state !== "aboard") === p.units.some((u) => u.goal));
  p.call("look", 0.2, 0);
  assert.equal(p.camera.lock, undefined);
  p.call("search");
  p.step(0.1, 100, idle);
  assert.ok(p.searching && p.share > 0 && p.covered.includes("1") && p.drone.auto === "search");
});

test("the three cutters hold V formation off the guide's track", () => {
  const cutter = { x: 1200, y: -400, heading: 0.7, speed: 7.8 },
    ships = fleet(cutter),
    [stone, ...escorts] = ships;
  assert.deepEqual(ships.map((s) => [s.model, s.name, s.hull]), [
    ["nsc758", "Stone", "WMSL-758"],
    ...ESCORTS.map((e) => [e.model, e.name, e.hull]),
  ]);
  assert.ok(stone.lead && [stone.x, stone.y, stone.heading, stone.speed].every((v, i) => v === [cutter.x, cutter.y, cutter.heading, cutter.speed][i]));
  const forward = [Math.sin(cutter.heading), Math.cos(cutter.heading)],
    starboard = [Math.cos(cutter.heading), -Math.sin(cutter.heading)];
  for (const e of escorts) {
    const dx = e.x - cutter.x, dy = e.y - cutter.y;
    assert.ok(!e.lead && e.heading === cutter.heading && e.speed === cutter.speed);
    assert.ok(Math.abs(e.length - SHIP_LENGTH) < 1e-9 && e.beam === SHIP_BEAM);
    assert.ok(Math.abs(dx * forward[0] + dy * forward[1] + e.trail) < 1e-9, "trails the guide");
    assert.ok(Math.abs(dx * starboard[0] + dy * starboard[1] - e.lateral) < 1e-9, "holds her station to one quarter");
  }
  assert.ok(escorts[0].lateral > 0 && escorts[1].lateral === -escorts[0].lateral, "one escort to each quarter");
});

test("the cutter assets decode for the ship shader, with lamps marked as self-lit", () => {
  for (const hull of [758, 750, 751]) {
    const name = `assets/ships/nsc_${hull}.glb`, file = readFileSync(new URL(name, live)),
      parts = decode(file.buffer.slice(file.byteOffset, file.byteOffset + file.byteLength) as ArrayBuffer, true);
    assert.deepEqual(parts.map((p) => p.name), ["Body"], name);
    let lamps = 0;
    for (const part of parts) {
      assert.ok(part.vertices.length > 30000, name);
      let minX = Infinity, maxX = -Infinity;
      for (let i = 0; i < part.vertices.length; i += 10) {
        minX = Math.min(minX, part.vertices[i]);
        maxX = Math.max(maxX, part.vertices[i]);
        const finish = part.vertices[i + 9];
        if (finish === 6.5) lamps++;
        else assert.ok(finish >= 0 && finish < 6, `${name} finish ${finish}`);
      }
      assert.ok(maxX - minX > 120 && maxX - minX < 132, `${name} length ${maxX - minX}`);
    }
    assert.ok(lamps > 50, `${name} lamps ${lamps}`);
  }
});

test("the page has every element its script asks for, and its files are saved for offline use", () => {
  const page = readFileSync(new URL("vbat.html", live), "utf8"),
    script = readFileSync(new URL("vbat.ts", live), "utf8"),
    offline = readFileSync(new URL("offline.ts", live), "utf8");
  for (const [, id] of script.matchAll(/\$(?:<\w+>)?\("([\w-]+)"\)/g)) assert.ok(page.includes(`id="${id}"`), id);
  assert.ok(page.includes("kestrel_live.js"));
  for (const name of ["vbat.html", "vbat.css", "vbat.js", "vbat-model.js", "vbat-scene.js", "compass.js", "explosion.js", "touchdown.js"]) {
    assert.ok(offline.includes(JSON.stringify(name)), name);
    assert.ok(statSync(new URL(name.replace(".js", ".ts"), live)).size > 0);
  }
  for (const hull of [758, 750, 751]) {
    const name = `assets/ships/nsc_${hull}.glb`;
    assert.ok(offline.includes(JSON.stringify(name)), name);
    assert.ok(statSync(new URL(name, live)).size > 1_000_000, name);
  }
});
