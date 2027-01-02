// The cockpits: each crewed jet has one, whose every screen has a page to show, and what the head-up display marks lies over it.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { decode } from "../../dashboard/live/airframes.ts";
import { SEATS, frame, through } from "../../dashboard/live/beam-cabin.ts";
import { dials, screens } from "../../dashboard/live/beam-displays.ts";
import { Chase, Flight } from "../../dashboard/live/beam-flight.ts";
import { jets } from "../../dashboard/live/jets.ts";

const cabin = (id: string) => {
  const file = readFileSync(new URL(`../../dashboard/live/assets/aircraft/${id}-cockpit.glb`, import.meta.url));
  return decode(file.buffer.slice(file.byteOffset, file.byteOffset + file.byteLength));
};

test("every crewed jet has a cockpit with a stick, a throttle and a page for each screen", () => {
  assert.deepEqual(Object.keys(SEATS).sort(), Object.keys(jets).sort());
  for (const [id, { eye, cut }] of Object.entries(SEATS)) {
    const parts = cabin(id),
      shown = parts.filter(({ name }) => name.startsWith("Screen_"));
    for (const hinge of ["Hinge_stick", "Hinge_throttle"]) assert(parts.some(({ name }) => name.startsWith(hinge)), `${id}: ${hinge}`);
    assert(shown.length > 1 && cut.length <= 4, id);
    for (const part of shown) {
      const name = part.name.slice(7),
        { corner, across, up } = frame(part);
      assert(name in screens || name in dials, `${id}: nothing draws ${name}`);
      assert(corner[0] > eye[0] && across[2] > 0 && up[1] > 0, `${id}: ${name} is before the pilot and the right way round`);
      for (let i = 0; i < part.vertices.length; i++) if (i % 10 === 6 || i % 10 === 7) assert(part.vertices[i] > -1e-4 && part.vertices[i] < 1.0001);
    }
  }
});

test("a mark on the head-up display lies on the line from the eye to what it marks", () => {
  for (const [id, { eye: [x, y] }] of Object.entries(SEATS)) {
    const pane = cabin(id).find(({ name }) => name === "Screen_hud");
    if (!pane) continue; // the F-35 shows it in the helmet
    const place = frame(pane);
    for (const [u, v] of [[0.5, 0.5], [0.1, 0.8]]) {
      const at = place.corner.map((c, i) => c + u * place.across[i] + v * place.up[i]),
        spot = through(place, [x, y, 0], [at[0] - x, at[1] - y, at[2]])!;
      assert(Math.hypot(spot[0] - u, spot[1] - v) < 1e-6, id);
    }
    const level = through(place, [x, y, 0], [1, -0.04, 0])!; // about where a jet in level flight goes
    assert(Math.abs(level[0] - 0.5) < 0.02 && level[1] > 0.15 && level[1] < 0.85, `${id}: the horizon is on the glass`);
    assert.equal(through(place, [x, y, 0], [-1, 0, 0]), null);
  }
});

test("in the seat a drag turns the head, which swings back, and the camera outside stays where it was", () => {
  const flight = new Flight("f16", { half: [28000, 21500], ground: () => 10, parts: () => [] }, [0, 0], 0),
    chase = new Chase(flight);
  Object.assign(chase, { first: true, seat: [4, 1], held: true });
  chase.drag(-200, 0);
  const side = chase.shot(flight, 1.6, 0.1);
  assert(side.seated && side.forward[0] > 0.5, "dragging to the left looks to the right");
  assert(Math.abs(Math.hypot(...side.eye.map((v, i) => v - flight.p[i])) - Math.hypot(4, 1)) < 1e-6);
  assert(Math.abs(side.forward.reduce((sum, v, i) => sum + v * side.right[i], 0)) < 1e-6);
  chase.held = false;
  for (let i = 0; i < 100; i++) chase.shot(flight, 1.6, 0.05);
  assert(Math.abs(chase.shot(flight, 1.6, 0.05).forward[0]) < 0.01);
  assert.equal(chase.around, new Chase(flight).around);
});
