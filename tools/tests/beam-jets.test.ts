import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { models, previewPoints } from "../../dashboard/live/airframes.ts";
import { engine } from "../../dashboard/live/beam-audio.ts";
import { Flight, opening } from "../../dashboard/live/beam-flight.ts";
import type { Input, World } from "../../dashboard/live/beam-flight.ts";
import { deflection } from "../../dashboard/live/beam-surfaces.ts";
import { fastest, jets, limit, names, sound } from "../../dashboard/live/jets.ts";
import { decode } from "../glb.ts";

/** Flat ground as wide as an area of KestrelBeam. */
const world: World = { half: [28000, 21500], ground: () => 10, parts: () => [] };
const fly = (flight: Flight, input: Partial<Input>, seconds: number) => {
  for (let t = 0; t < seconds * 60; t++) flight.step({ forward: 0, right: 0, turn: 0, lift: 0, ...input }, 1 / 60);
  return flight;
};
const near = (a: number, b: number, share: number, what: string) => assert.ok(Math.abs(a - b) < share * b, `${what}: ${a}, not ${b}`);

test("the fighter jets are KestrelBeam's alone", () => {
  for (const id of Object.keys(jets)) {
    assert.ok(!Object.hasOwn(models, id) && names[id] === jets[id].name && /^[a-z0-9]{2,20}$/.test(id), id);
    assert.equal(engine(new Flight(id, world, [0, 0], 0)), "jet");
  }
});

test("a jet reaches its real top speeds, low down and high up, and takes its time", () => {
  for (const [id, jet] of Object.entries(jets)) {
    const flight = new Flight(id, { ...world, half: [1e6, 1e6] }, [0, 0], 0); // no edge to turn at
    const before = flight.speed;
    fly(flight, { forward: 1 }, 5);
    assert.ok(flight.speed < before + 5.1 * 9.81, `${id} speeds up at 1 g at most`);
    fly(flight, { forward: 1 }, 40);
    near(flight.speed * 3.6, fastest(jet, flight.p[2]) * 3.6, 0.01, id);
    near(flight.speed * 3.6, jet.low, 0.02, `${id} low down`);
    flight.p[2] = 11500;
    fly(flight, { forward: 1 }, 60);
    near(flight.speed * 3.6, jet.high, 0.01, `${id} high up`);
    near(limit(id) * 3.6, jet.high, 1e-9, `${id} at most`);
    fly(flight, { lift: 1 }, 120);
    near(flight.p[2], jet.ceiling, 0.001, `${id} stops at its ceiling`);
  }
  near(sound(0) * 3.6, 1225, 0.002, "Mach 1 at sea level");
  near(sound(11000) * 3.6, 1062, 0.002, "Mach 1 at 11 km");
});

test("a jet turns as tightly as its load limit allows, and wider when it is slow", () => {
  for (const [id, jet] of Object.entries(jets)) {
    const flight = fly(new Flight(id, world, [0, 0], 0), { forward: 1 }, 20);
    fly(flight, { forward: 1, right: 1 }, 3);
    const yaw = flight.yaw, { speed } = flight;
    fly(flight, { forward: 1, right: 1 }, 1);
    near(((flight.yaw - yaw) * speed) / 9.81, Math.sqrt(jet.g ** 2 - 1), 0.05, `${id} in g`);
    const slow = fly(new Flight(id, world, [0, 0], 0), { forward: -1 }, 40);
    fly(slow, { right: 1 }, 3);
    assert.ok(1 / Math.cos(slow.roll) < 1.6 && slow.speed * 3.6 < jet.slow * 1.05, id);
  }
});

test("the fastest aircraft come round before they leave the map, at any height", () => {
  for (const id of ["xbat", "rq4b", ...Object.keys(jets)])
    for (const height of [200, 12000])
      for (const yaw of [0, 0.8, 2.1, 2.6, 4.9]) {
        const flight = new Flight(id, world, [0, 0], yaw);
        flight.p[2] = height;
        let out = -Infinity;
        for (let k = 0; k < 240; k++) {
          fly(flight, { forward: 1, right: k % 90 < 20 ? 0.3 : 0 }, 1);
          out = Math.max(out, Math.abs(flight.p[0]) - world.half[0], Math.abs(flight.p[1]) - world.half[1]);
        }
        assert.ok(!flight.crashed && out < 100, `${id} at ${height} m went ${out} m beyond the edge`);
      }
});

const posed = (flight: Flight, name: string) => deflection(name, flight.hands!.controls);

test("the surfaces of a jet move the way they do on the real one", () => {
  const wide = { ...world, half: [1e6, 1e6] as [number, number] };
  for (const id of Object.keys(jets)) {
    const flight = fly(new Flight(id, wide, [0, 0], 0), {}, 3);
    for (const name of ["Hinge_flaperon_L", "Hinge_tail_L", "Hinge_rudder_C", "Hinge_slat_L", "Hinge_brake_C"]) assert.ok(Math.abs(posed(flight, name)) < 0.06, `${id}: ${name} rests in level flight`);
    // Rolling to the right the left rear edge goes down and the right one up, and the tail helps.
    fly(flight, { right: 1 }, 0.2);
    for (const kind of ["flaperon", "aileron", "tail"]) assert.ok(posed(flight, `Hinge_${kind}_L`) > posed(flight, `Hinge_${kind}_R`) + 0.1, `${id}: ${kind}`);
    assert.ok(posed(flight, "Hinge_rudder_L") > 0.02 && posed(flight, "Hinge_head_C") < 0, "it looks where it turns");
    // Once it is in the turn the ailerons come back and the tail pulls.
    fly(flight, { right: 1 }, 3);
    assert.ok(Math.abs(posed(flight, "Hinge_aileron_L")) < 0.15 && posed(flight, "Hinge_tail_L") < -0.1 && posed(flight, "Hinge_tail_R") < -0.1, id);
    fly(flight, { lift: 1 }, 0.6);
    assert.ok(posed(flight, "Hinge_tail_L") < -0.08, "up: the tail's rear edge rises");
    fly(flight, {}, 3);
    fly(flight, { lift: -1 }, 0.6);
    assert.ok(posed(flight, "Hinge_tail_L") > 0.08, "down: it falls");
    // Slowing down it opens the brakes, and slow it lowers its flaps and leading edges.
    fly(flight, { forward: 1 }, 20);
    fly(flight, { forward: -1 }, 2);
    assert.ok(posed(flight, "Hinge_brake_C") > 0.5, `${id} brakes`);
    fly(flight, { forward: -1 }, 60);
    assert.ok(posed(flight, "Hinge_flap_L") > 0.4 && posed(flight, "Hinge_slat_L") > 0.3 && posed(flight, "Hinge_slatout_R") > 0.3 && posed(flight, "Hinge_brake_C") < 0.1, `${id} slow`);
  }
});

test("a jet's nozzles draw in with dry power and open wide with the afterburner, a moment behind the throttle", () => {
  const flight = new Flight("f16", { ...world, half: [1e6, 1e6] }, [0, 0], 0),
    stand = (throttle: number, seconds: number) => {
      flight.throttle = throttle;
      return opening(fly(flight, {}, seconds));
    };
  const [idle, dry] = [stand(0, 3), stand(0.69, 3)];
  assert.ok(idle > 0.05 && dry < -0.2, `${idle}, ${dry}`);
  assert.ok(stand(1, 0.1) < 0 && stand(1, 3) > 0.18);
});

test("someone else's jet moves its surfaces by the way it goes, without knowing their stick", () => {
  const flight = new Flight("f15c", world, [0, 0], 0);
  for (let i = 0; i < 20; i++) {
    flight.roll += 0.04;
    flight.live(1 / 30);
  }
  assert.ok(posed(flight, "Hinge_aileron_L") > 0.1 && posed(flight, "Hinge_aileron_R") < -0.1);
  for (let i = 0; i < 90; i++) flight.live(1 / 30);
  assert.ok(Math.abs(posed(flight, "Hinge_aileron_L")) < 0.05);
});

/** The surfaces that each jet has, by the drawings. */
const HINGES: Record<string, string> = {
  f16: "flaperon slat tail rudder brake", f35: "flaperon slat tail rudder", fa18e: "aileron flap slat slatout tail rudder", fa18c: "aileron flap slat slatout tail rudder brake",
  f15c: "aileron flap tail rudder brake", f15e: "aileron flap tail rudder brake", f15ex: "aileron flap tail rudder brake",
};
test("every jet has a detailed model with a see-through canopy and all that moves, at its true size", () => {
  for (const [id, { size }] of Object.entries(jets)) {
    const at = new URL(`../../dashboard/live/assets/aircraft/${id}.glb`, import.meta.url);
    assert.ok(existsSync(at), id);
    const bytes = readFileSync(at);
    assert.ok(bytes.length < 7e6, `${id} is ${bytes.length} bytes`);
    const parts = decode(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength));
    assert.equal(parts.at(-1)!.name, "Glass", "the glass is drawn last");
    const hinged = parts.filter((p) => p.name.startsWith("Hinge_"));
    assert.equal(parts.length, hinged.length + 2, `${id} has a body and glass besides`);
    const kinds = new Set(hinged.map((p) => p.name.split("_")[1]));
    assert.deepEqual([...kinds].sort(), [...HINGES[id].split(" "), "burner", "head", "nozzle"].sort(), id);
    for (const { name, axis, reach, vertices } of hinged) {
      assert.ok(Math.abs(Math.hypot(...axis) - 1) < 1e-4 && vertices.length > 500, `${id}: ${name}`);
      const [, kind, side] = name.split("_");
      assert.equal(reach > 0, kind === "nozzle" || kind === "burner", name);
      // Rear edges go down about an axis that points to the right wing, leading edges about one that points left.
      if (["flaperon", "aileron", "flap", "tail"].includes(kind)) assert.ok(axis[2] > 0.7, `${id}: ${name} ${axis}`);
      if (kind.startsWith("slat")) assert.ok(axis[2] < -0.7, `${id}: ${name} ${axis}`);
      if (kind === "rudder") assert.ok(axis[1] > 0.7, `${id}: ${name} ${axis}`);
      if (side === "L" || side === "R") assert.ok(hinged.some((p) => p.name === `Hinge_${kind}_${side === "L" ? "R" : "L"}`) || kind === "head", `${id}: ${name} has a twin`);
    }
    assert.ok(parts[0].name === "Body" && parts[0].indices.length > 150000 && parts.every((p) => p.vertices.every(Number.isFinite)), id);
    const points = previewPoints(parts),
      span = [0, 1, 2].map((k) => {
        let [low, high] = [Infinity, -Infinity];
        for (let i = k; i < points.length; i += 3) [low, high] = [Math.min(low, points[i]), Math.max(high, points[i])];
        return [low, high];
      });
    const [long, , wide] = span.map(([low, high]) => high - low);
    assert.ok(Math.abs(span[2][0] + span[2][1]) < 0.02 * wide, `${id} is as wide to the left as to the right`);
    assert.ok(long > 3 && long < 4.5 && size > 15 && size < 20, id);
  }
});
