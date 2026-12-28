import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, statSync } from "node:fs";

const root = new URL("../../dashboard/", import.meta.url);
const [script, ...pages] = ["film.ts", "index.html", "sign-in.html"].map((name) => readFileSync(new URL(name, root), "utf8"));

test("the clips of the landing and sign-in pages are there, the first is the one in the page, and two players take turns", () => {
  const names = script.match(/const clips = \[(.*?)\]/)![1].match(/[\w-]+/g)!;
  assert.equal(names.length, 5);
  for (const name of names) assert.ok(statSync(new URL(`live/assets/home/${name}.mp4`, root)).size > 1e6, name);
  for (const page of pages) {
    const videos = page.match(/<video[^>]*>/g)!;
    assert.equal(videos.length, 2);
    assert.ok(videos[0].includes(`src="live/assets/home/${names[0]}.mp4"`) && videos[0].includes("showing"));
    for (const [, file] of page.matchAll(/(?:src|href|poster)="(live\/assets\/home\/[^"?]+)/g)) assert.ok(statSync(new URL(file, root)).size > 0, file);
  }
});

test("the film cycles back to Reaper even if it was already playing when the script ran", async () => {
  class Player extends EventTarget {
    HAVE_CURRENT_DATA = 2;
    readyState = 0;
    paused = true;
    src: string | null = null;
    classes = new Set<string>();
    classList = { add: (name: string) => this.classes.add(name), remove: (name: string) => this.classes.delete(name) };
    parentElement = {};
    getAttribute() { return this.src; }
    getBoundingClientRect() { return { bottom: 1 }; }
    async play() { this.paused = false; } // no "playing" event: it came before the script
    pause() { this.paused = true; }
  }
  let [first, second] = [new Player(), new Player()];
  Object.assign(first, { src: "live/assets/home/reaper.mp4", paused: false, readyState: 4 });
  first.classes.add("showing");
  const page = Object.assign(new EventTarget(), { hidden: false, querySelectorAll: () => [first, second] });
  Object.assign(globalThis, { document: page, IntersectionObserver: class { observe() {} } });
  await import("../../dashboard/film.ts");
  for (const name of ["station-2d", "station-3d", "kestrelnav", "ukraine-sim", "reaper"]) {
    assert.equal(second.src, `live/assets/home/${name}.mp4`);
    second.readyState = 4;
    first.dispatchEvent(new Event("ended"));
    assert.ok(second.classes.has("showing") && !first.classes.has("showing") && !second.paused);
    second.dispatchEvent(new Event("playing"));
    [first, second] = [second, first];
  }
});
