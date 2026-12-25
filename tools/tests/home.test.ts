import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, statSync } from "node:fs";

const root = new URL("../../dashboard/", import.meta.url);
const [script, ...pages] = ["film.ts", "index.html", "sign-in.html"].map((name) => readFileSync(new URL(name, root), "utf8"));

test("the clips of the landing and sign-in pages are there, the first is the one in the page, and two players take turns", () => {
  const names = script.match(/const clips = \[(.*?)\]/)![1].match(/[\w-]+/g)!;
  assert.equal(names.length, 3);
  for (const name of names) assert.ok(statSync(new URL(`live/assets/home/${name}.mp4`, root)).size > 1e6, name);
  for (const page of pages) {
    const videos = page.match(/<video[^>]*>/g)!;
    assert.equal(videos.length, 2);
    assert.ok(videos[0].includes(`src="live/assets/home/${names[0]}.mp4"`) && videos[0].includes("showing"));
    assert.ok(page.includes('id="motion"')); // the button that stops it
    for (const [, file] of page.matchAll(/(?:src|href|poster)="(live\/assets\/home\/[^"?]+)/g)) assert.ok(statSync(new URL(file, root)).size > 0, file);
  }
});
