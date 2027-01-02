// The loading screen that the simulators share.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const live = new URL("../../dashboard/live/", import.meta.url),
  file = (name: string) => readFileSync(new URL(name, live)).toString();

/** As much of a page's element as loading.ts asks for. */
class Piece {
  classes = new Set<string>();
  classList = { add: (c: string) => void this.classes.add(c), remove: (c: string) => void this.classes.delete(c), contains: (c: string) => this.classes.has(c) };
  style = { setProperty: () => {} };
  textContent = "";
  value = 0;
  hidden = false;
  inert = false;
  parts: Record<string, Piece> = {};
  parentElement?: { children: Piece[] };
  onclick?: () => void;
  querySelector = (what: string) => (this.parts[what] ??= new Piece());
  setAttribute() {}
}

test("every simulator opens with the loading screen and all that it needs", () => {
  for (const page of ["beam", "pilot", "vbat", "nav", "runs"]) {
    const html = file(page + ".html");
    assert.match(html, /<body>\s*<div id="loading" class="loading"/, page);
    assert.match(html, /href="loading\.css"/, page);
    for (const part of ['<i class="loading-mark"', "<strong>", "<progress", 'class="doing" role="status"', 'class="fact"', '<button type="button" hidden>']) assert.ok(html.includes(part), `${page} ${part}`);
    assert.match(file(page + ".ts"), /from "\.\/loading\.ts"/, page);
    for (const [, url] of html.matchAll(/--place:url\(([^)]+)\)/g)) assert.ok(readFileSync(new URL(url, live)).length < 120_000, url);
  }
});

test("the K stands still, with the bar right under it", () => {
  for (const [rule] of file("loading.css").matchAll(/[^{}]*loading-mark[^{}]*\{[^}]*\}/g)) assert.doesNotMatch(rule, /animation|transform|transition|rotate|scale/);
  for (const page of ["beam", "pilot", "vbat", "nav", "runs"]) assert.match(file(page + ".html"), /class="loading-mark"[^>]*><\/i>\s*<progress/, page);
});

test("the bar never goes back, the page waits under it, and a failure stays on show", async () => {
  const box = new Piece(),
    main = new Piece();
  box.parentElement = { children: [box, main] };
  Object.assign(globalThis, { HTMLElement: Piece, document: { getElementById: () => box }, location: { reload() {} } });
  const { FACTS, counter, failed, loaded, offer, progress } = await import("../../dashboard/live/loading.ts");
  const { progress: bar, button, ".fact": fact, ".doing": doing } = box.parts;
  assert.equal(new Set(FACTS).size, 10);
  assert.ok(FACTS.includes(fact.textContent) && FACTS.every((text) => text.length < 140));
  assert.equal(main.inert, true);
  const ended = counter(4, 0, 0.5);
  ended();
  ended();
  assert.equal(bar.value, 0.25);
  progress(0.1, "Loading streets");
  assert.deepEqual([bar.value, doing.textContent], [0.25, "Loading streets"]);
  offer(loaded);
  assert.equal(button.hidden, false);
  button.onclick!();
  assert.deepEqual([bar.value, main.inert, box.classes.has("gone")], [1, false, true]);
  failed("The graphics driver stopped.");
  loaded(); // a late file does not hide it
  await new Promise((done) => setTimeout(done, 600));
  assert.deepEqual([box.hidden, box.classes.has("gone"), main.inert, doing.textContent, button.textContent], [false, false, true, "The graphics driver stopped.", "Reload"]);
});
