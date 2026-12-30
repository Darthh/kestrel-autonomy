import test from "node:test";
import assert from "node:assert/strict";

// The page and Leaflet, as far as the map needs them: anything not set here takes any call and gives itself back.
const anything = (own: object = {}): any =>
  new Proxy(Object.assign(() => {}, own), {
    get: (o, name) => (name in o ? Reflect.get(o, name) : name === Symbol.toPrimitive ? () => 0 : Reflect.set(o, name, anything()) && Reflect.get(o, name)),
    apply: () => anything(),
  });
let resized = () => {};
Object.assign(globalThis, {
  location: { search: "?basemap=dark", href: "https://localhost/" },
  document: { getElementById: () => anything(), createElement: () => anything(), querySelector: () => anything(), querySelectorAll: () => [], addEventListener() {} },
  window: globalThis,
  innerWidth: 1200,
  requestAnimationFrame: () => 1,
  ResizeObserver: class {
    observe() {}
    constructor(run: () => void) { resized = run; }
  },
});
// By a computed name, or the type check of the tests would need Leaflet's types.
const { SurveyMap } = await import(new URL("../../dashboard/live/survey-map.ts", import.meta.url).href);

test("an online street map, light or dark, has no picture for 3D and keeps its whole world on resize", () => {
  for (const mode of ["street", "dark"]) {
    let limits = 0;
    Object.assign(globalThis, { L: anything({ map: () => anything({ setMaxBounds: (box: unknown) => box && limits++, getSize: () => ({ x: 800, y: 600 }) }) }) });
    const map = new SurveyMap(() => {});
    Object.assign(map, {
      mode,
      site: anything({ bounds: [], meta: {}, city: undefined }),
      layers: { survey: [0, 0, 1, 1] },
      images: { aerial: anything(), topo: anything(), water: anything() },
      terrain: anything(),
    });
    resized();
    assert.equal(limits, 0, mode);
    map.perspective(true);
    assert.equal(map.in3D, true);
    assert.equal(map.mode, "aerial", mode);
    resized();
    assert.ok(limits > 0);
  }
});
