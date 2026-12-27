import test from "node:test";
import assert from "node:assert/strict";
import { direction, drawCompass, measure, zoomMap } from "../../dashboard/live/compass.ts";

test("a heading reads as whole degrees and one of eight winds", () => {
  const at = (degrees: number) => direction((degrees * Math.PI) / 180);
  assert.deepEqual([0, 44, 134, 270, -90, 359.7, 725].map(at), ["000° N", "044° NE", "134° SE", "270° W", "270° W", "000° N", "005° N"]);
});

test("the compass has what the camera looks at in its middle, and east to the right of north", () => {
  /** Where each word is written when looking along a heading. */
  const words = (degrees: number, width = 420) => {
    const seen = new Map<string, number>();
    const ctx = new Proxy({}, { get: (_, name) => (name === "fillText" ? (text: string, x: number) => seen.set(text, x) : name === "createLinearGradient" ? () => ({ addColorStop() {} }) : () => {}), set: () => true });
    drawCompass(ctx as CanvasRenderingContext2D, 500, 0, width, (degrees * Math.PI) / 180, 0);
    return seen;
  };
  assert.equal(Math.round(words(90).get("E")!), 500);
  assert.equal(Math.round(words(-360).get("N")!), 500);
  const north = words(0);
  assert.ok(north.get("NW")! < 500 && north.get("NE")! > 500 && north.has("030") && !north.has("S"));
  assert.ok(!words(0, 170).has("030") && words(0, 170).has("NE"), "a phone shows the winds alone");
});

test("a map zooms about the pointer, no closer than allowed and never off the world", () => {
  const world: [number, number] = [56000, 43000],
    tall = 43 / 56,
    whole = { size: 56000, x: 0, y: 0 },
    under = (view: typeof whole, u: number, v: number) => [view.x + u * view.size, view.y - v * view.size];
  const near = zoomMap(whole, 0.25, 0.2, -0.1, 800, world, tall);
  assert.equal(near.size, 14000);
  under(near, 0.2, -0.1).forEach((metres, i) => assert.ok(Math.abs(metres - under(whole, 0.2, -0.1)[i]) < 1e-6));
  assert.equal(zoomMap(near, 1e-6, 0, 0, 800, world, tall).size, 800);
  const back = zoomMap(near, 100, 0.5, 0.3, 800, world, tall);
  assert.deepEqual([back.size, Math.abs(back.x), Math.abs(back.y)], [56000, 0, 0]);
  const corner = zoomMap({ size: 8000, x: 1e6, y: -1e6 }, 1, 0, 0, 800, world, tall);
  assert.deepEqual([corner.x, Math.round(corner.y)], [24000, Math.round(-(43000 - 8000 * tall) / 2)]);
  for (const size of [100, 900, 8000, 40000, 56000]) assert.ok(measure(size) / size > 0.08 && measure(size) / size < 0.3, String(size));
});
