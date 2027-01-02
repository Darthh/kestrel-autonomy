// How a page finds a tile in the bundles that the site has the maps in (tools/kestrel_tools/bundles.py makes them).
import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { Area } from "../../dashboard/live/beam-area.ts";

const live = new URL("../../dashboard/live/", import.meta.url),
  loose = (file: string) => (existsSync(new URL(file, live)) ? readFileSync(new URL(file, live)) : Buffer.alloc(0)),
  KINDS = { far: "avif", block: "bin", photo: "avif", mid: "avif", detail: "bin" };
/** Serve an area's files as the site has them, and count what is asked for. */
async function packed(name: string, bundles: Record<string, number>) {
  const asked: string[] = [];
  globalThis.fetch = (async (path: string) => {
    const found = /^(.*\/)(tile|far|block|photo|mid|detail)-(\d+)\.\w+$/.exec(path);
    if (!found || !(found[2] in bundles)) return new Response(path.endsWith("site.json") ? JSON.stringify({ ...JSON.parse(loose(path).toString()), bundles }) : loose(path));
    asked.push(path);
    const [, folder, kind, digits] = found,
      n = bundles[kind],
      wide = digits.length / 2,
      [top, left] = [digits.slice(0, wide), digits.slice(wide)].map((v) => Number(v) * n),
      files = (kind === "tile" ? (["block", "far"] as const) : [kind as keyof typeof KINDS]).flatMap((one) =>
        Array.from({ length: n * n }, (_, k) => loose(`${folder}${one}-${[top + Math.floor(k / n), left + (k % n)].map((v) => String(v).padStart(wide, "0")).join("")}.${KINDS[one]}`)));
    return new Response(Buffer.concat([Buffer.from(Uint32Array.from(files, (f) => f.length).buffer), ...files]));
  }) as typeof fetch;
  return { area: await Area.read(name), asked };
}

for (const [name, bundles, spots] of [
  ["san-diego", { tile: 1, detail: 2 }, [[28, 30], [29, 31]]],
  ["hormuz", { tile: 2, detail: 2, photo: 2, mid: 4 }, [[84, 243], [85, 244], [93, 237]]],
] as const)
  test(`every tile of ${name} comes out of its bundle as it went in, its buildings and photo in one file`, async () => {
    const { area, asked } = await packed(name, bundles),
      together = area.meta.together ?? 1;
    for (const [col, row] of spots) {
      assert.ok(area.built(area.tile(col, row)), `${col} ${row}`);
      const digits = (c: number, r: number) => [r, c].map((v) => String(v).padStart(area.cols > 100 ? 3 : 2, "0")).join("");
      asked.length = 0;
      const [block, far] = await Promise.all([area.load("block", col, row), area.load("far", col, row)]);
      assert.ok(asked.length <= 1, "one file for both");
      assert.ok(Buffer.from(block).equals(loose(`${area.path}block-${digits(col, row)}.bin`)) && block.byteLength > 0);
      assert.ok(Buffer.from(far).equals(loose(`${area.path}far-${digits(col, row)}.avif`)) && far.byteLength > 0);
      const [c, r] = [Math.floor(col / together), Math.floor(row / together)];
      assert.ok(Buffer.from(await area.load("detail", c, r)).equals(loose(`${area.path}detail-${digits(c, r)}.bin`)));
      const [u, v] = [col >> 2, row >> 2];
      assert.ok(Buffer.from(await area.load("mid", u, v)).equals(loose(`${area.path}mid-${digits(u, v)}.avif`)));
      if (area.kind(area.tile(col, row)) === 2) assert.ok(Buffer.from(await area.load("photo", col, row)).equals(loose(`${area.path}photo-${digits(col, row)}.avif`)));
    }
    await assert.rejects(name === "hormuz" ? area.load("far", 5, 5) : area.load("far", 0, 0)); // there is none out at sea
  });
