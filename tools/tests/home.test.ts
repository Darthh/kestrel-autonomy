import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, statSync } from "node:fs";
import vm from "node:vm";
import { stripTypeScriptTypes } from "node:module";

const root = new URL("../../dashboard/", import.meta.url);
const [script, ...pages] = ["film.ts", "index.html", "sign-in.html"].map((name) => readFileSync(new URL(name, root), "utf8"));

test("landing and sign-in start with a poster and leave video downloads to the player", () => {
  const names = script.match(/const clips = \[(.*?)\]/)![1].match(/[\w-]+/g)!;
  assert.equal(names.length, 5);
  for (const name of names) assert.ok(statSync(new URL(`live/assets/home/${name}.mp4`, root)).size > 1e6, name);
  for (const page of pages) {
    const videos = page.match(/<video[^>]*>/g)!;
    assert.equal(videos.length, 2);
    assert.ok(videos[0].includes(`poster="live/assets/home/${names[0]}.webp"`) && videos[0].includes("showing"));
    for (const video of videos) assert.doesNotMatch(video, /src=|autoplay/);
    for (const [, file] of page.matchAll(/(?:src|href|poster)="(live\/assets\/home\/[^"?]+)/g)) assert.ok(statSync(new URL(file, root)).size > 0, file);
  }
});

test("the intro overlay fades after 1.6s, or leaves on the first key, click or touch", async () => {
  const handlers = new Map<string, () => void>();
  let clock = 0;
  let nextTimer = 1;
  const timers = new Map<number, { at: number; run: () => void }>();
  function advance(ms: number) {
    clock += ms;
    for (;;) {
      const due = [...timers].sort((a, b) => a[1].at - b[1].at).find(([, timer]) => timer.at <= clock);
      if (!due) break;
      timers.delete(due[0]);
      due[1].run();
    }
  }
  const auto = { style: {} as Record<string, string> };
  const page = {
    documentElement: { classList: { contains: () => false } },
    getElementById: (id: string) => (id === "intro-overlay" ? auto : null),
    addEventListener: (type: string, run: () => void) => void handlers.set(type, run),
    removeEventListener: (type: string) => void handlers.delete(type),
  };
  const real = { document: globalThis.document, setTimeout: globalThis.setTimeout, clearTimeout: globalThis.clearTimeout };
  try {
    Object.assign(globalThis, {
      document: page,
      setTimeout: (run: () => void, ms = 0) => { const id = nextTimer++; timers.set(id, { at: clock + ms, run }); return id; },
      clearTimeout: (id: number) => void timers.delete(id),
    });
    const { startIntro } = await import("../../dashboard/intro.ts");
    assert.equal(auto.style.animation, "none");
    assert.equal(handlers.size, 3);
    advance(1599);
    assert.equal(auto.style.opacity, undefined);
    advance(1);
    assert.equal(auto.style.transition, "opacity 0.3s ease");
    assert.equal(auto.style.opacity, "0");
    advance(319);
    assert.equal(auto.style.display, undefined);
    advance(1);
    assert.equal(auto.style.display, "none");
    assert.equal(auto.style.transition, "");
    assert.equal(handlers.size, 0);
    assert.equal(timers.size, 0);

    clock = 0;
    const clicked = { style: {} as Record<string, string> };
    startIntro(clicked as unknown as HTMLElement);
    assert.equal(timers.size, 1);
    handlers.get("click")!();
    assert.equal(clicked.style.display, "none");
    assert.equal(handlers.size, 0);
    assert.equal(timers.size, 0);
    advance(2000);
    assert.equal(clicked.style.opacity, undefined);
  } finally {
    Object.assign(globalThis, real);
  }
});

test("the intro uses only the KESTREL lettering from the landing page logo", () => {
  const html = readFileSync(new URL("index.html", root), "utf8");
  const css = readFileSync(new URL("home.css", root), "utf8");
  const overlay = html.match(/<div id="intro-overlay"[\s\S]*?<\/div><\/div><\/div>/)![0];
  const logo = readFileSync(new URL("live/assets/kestrel-autonomy.svg", root), "utf8");
  assert.ok(logo.includes('<path id="wordmark"'));
  assert.ok(overlay.includes('href="live/assets/kestrel-autonomy.svg?v=wing-k#wordmark"'));
  assert.match(html, /<script src="intro-head\.js"><\/script>/);
  assert.match(html, /<noscript><style>#intro-overlay\{display:none!important\}<\/style><\/noscript>/);
  for (const rule of [
    "#intro-overlay{position:fixed;inset:0;z-index:9998;background:#0a0b0a;display:flex;align-items:center;justify-content:center;animation:intro-failsafe .01s linear 3s forwards}",
    "html.kestrel-no-intro #intro-overlay{display:none}",
    "animation:intro-rotate .7s cubic-bezier(.25,.46,.45,.94) .1s both",
    "animation:intro-expand .6s cubic-bezier(.25,.46,.45,.94) .7s both",
    "@media (min-width:1440px){",
    "@media (min-width:2000px){",
  ]) assert.ok(css.includes(rule), rule);
});

test("the head script skips the intro on reduced motion, data saver or a repeat visit in the session", () => {
  const code = stripTypeScriptTypes(readFileSync(new URL("intro-head.ts", root), "utf8"));
  function visit(options: { reduced?: boolean; saveData?: boolean; stored?: string; denyStorage?: boolean } = {}) {
    const classes: string[] = [];
    const store = new Map<string, string>();
    if (options.stored) store.set("kestrel-intro", options.stored);
    const storage = {
      getItem: (key: string) => store.get(key) ?? null,
      setItem: (key: string, value: string) => void store.set(key, value),
    };
    const sandbox = {
      document: { documentElement: { classList: { add: (name: string) => void classes.push(name) } } },
      navigator: { connection: { saveData: !!options.saveData } },
      window: {
        matchMedia: () => ({ matches: !!options.reduced }),
        get sessionStorage() {
          if (options.denyStorage) throw new Error("denied");
          return storage;
        },
      },
    };
    vm.runInNewContext(code, sandbox);
    return { classes, stored: store.get("kestrel-intro") ?? null };
  }
  assert.deepEqual(visit(), { classes: [], stored: "1" });
  assert.deepEqual(visit({ reduced: true }), { classes: ["kestrel-no-intro"], stored: null });
  assert.deepEqual(visit({ saveData: true }), { classes: ["kestrel-no-intro"], stored: null });
  assert.deepEqual(visit({ stored: "1" }), { classes: ["kestrel-no-intro"], stored: "1" });
  assert.deepEqual(visit({ denyStorage: true }), { classes: [], stored: null });
});

test("the film stays on the poster for reduced motion or data saver and otherwise cycles back to Reaper", () => {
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
    async play() { this.paused = false; this.dispatchEvent(new Event("playing")); }
    pause() { this.paused = true; }
  }
  function visit(reduced: boolean, saveData: boolean) {
    const players = [new Player(), new Player()];
    players[0].classes.add("showing");
    const document = Object.assign(new EventTarget(), { hidden: false, querySelectorAll: () => players });
    vm.runInNewContext(stripTypeScriptTypes(script.replace("export {};", "")), {
      document, window: { matchMedia: () => ({ matches: reduced }) }, navigator: { connection: { saveData } },
      IntersectionObserver: class { observe() {} },
    });
    document.dispatchEvent(new Event("visibilitychange"));
    return players;
  }
  for (const player of [...visit(true, false), ...visit(false, true)]) assert.ok(player.paused && !player.src);
  let [first, second] = visit(false, false);
  assert.equal(first.src, "live/assets/home/reaper.mp4");
  for (const name of ["station-2d", "station-3d", "kestrelnav", "ukraine-sim", "reaper"]) {
    assert.equal(second.src, `live/assets/home/${name}.mp4`);
    second.readyState = 4;
    first.dispatchEvent(new Event("ended"));
    assert.ok(second.classes.has("showing") && !first.classes.has("showing") && !second.paused);
    [first, second] = [second, first];
  }
});

test("the Simulators dropdown leads to every simulator, and the footer has them too for a page without scripts", () => {
  const [, list] = pages[0].match(/<button[^>]*aria-controls="simulatorList"[\s\S]*?<div id="simulatorList" hidden>([\s\S]*?)<\/div>/)!;
  const links = list.match(/<a .*<\/a>/g)!;
  assert.deepEqual(links.map((link) => link.match(/>(.*)</)![1]), ["V-BAT Sim", "Florida Sim", "Hormuz Sim", "Ukraine Sim", "Monte Carlo", "KestrelBeam", "KestrelNav", "Flight Lab"]);
  const footer = pages[0].slice(pages[0].indexOf("<footer"));
  for (const link of links) assert.ok(footer.includes(link), link);
});
