import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import test from "node:test";
import { elevations, template, validate } from "../../dashboard/live/missions.ts";
import { FieldSite } from "../../dashboard/live/geography.ts";
import type { SiteMeta } from "../../dashboard/live/geography.ts";

const directory = new URL("../../dashboard/live/assets/atlas/", import.meta.url);
const sites = readdirSync(directory, { withFileTypes: true }).filter((entry) => entry.isDirectory());

test("DEM pixel centres, interpolation, signed heights and outside coverage", () => {
  const meta = { base: [0, 0], bounds3857: [-100, -100, 100, 100], samples: 2 } as SiteMeta;
  // North-west is below the vertical datum. Samples are signed decimetres.
  const site = new FieldSite("", meta, new Int16Array([-20, 60, 100, 180]));
  assert.equal(site.baseHeight, 8);
  for (const [u, v, expected] of [
    [0.25, 0.25, -2],
    [0.75, 0.25, 6],
    [0.25, 0.75, 10],
    [1, 1, 18],
  ]) {
    assert.ok(Math.abs(site.ground(...site.atUV(u, v))! - expected) < 1e-6);
  }
  assert.equal(site.ground(...site.atUV(1.01, 0.5)), null);
});

for (const { name } of sites) {
  test(name + " has aligned imagery, terrain and a launch point within the field", () => {
    const file = (key: string) => readFileSync(new URL(name + "/" + key, directory));
    const meta = JSON.parse(file("site.json").toString()) as SiteMeta;
    const bytes = file("height.i16");
    assert.equal(bytes.length, 2 * meta.samples ** 2);
    const heights = new Int16Array(bytes.buffer, bytes.byteOffset, bytes.byteLength / 2);
    const site = new FieldSite("", meta, heights);
    assert.ok(Number.isFinite(site.baseHeight));
    const edge = Math.min(15600, site.gridReach - 400);
    // The land round KestrelBeam's wide squares is scenery, and no mission starts there.
    const plan = template("sandbox", { sandbox: { text: "" } }, null, name.endsWith("-wide") ? "mission-bay" : name);
    plan.area = [100, -200, edge, 200];
    plan.grid = true;
    assert.equal(validate(plan, null, site), plan);
    const { step, grid } = elevations(plan, site);
    assert.ok(step > 300 && step <= 500 && step * 32 >= edge);
    assert.ok(grid.every(Number.isFinite));
    if (edge < 15600) {
      plan.area[2] = 15600;
      assert.throws(() => validate(plan, null, site), /field map/);
    }
    assert.ok(site.baseHeight >= meta.minM - 0.5 && site.baseHeight <= meta.maxM + 0.5);
    assert.ok(Math.abs(site.ground(...site.atUV(0, 0))! - heights[0] / 10) < 1e-6);
    const [lat, lon] = site.latLng(1000, 500);
    assert.ok(lat > meta.base[0] && lon > meta.base[1]);
    const [n, e] = site.local(lat, lon);
    assert.ok(Math.abs(n - 1000) < 1e-6 && Math.abs(e - 500) < 1e-6);
    for (const image of ["aerial.webp", "aerial-small.webp", "relief.webp"])
      assert.equal(file(image).toString("ascii", 8, 12), "WEBP");
    assert.equal(file("aerial.avif").toString("ascii", 4, 12), "ftypavif");
    assert.equal(file("water.png").toString("ascii", 1, 4), "PNG");
  });
}
