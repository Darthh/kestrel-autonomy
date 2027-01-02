import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { decode, pack } from "../glb.ts";

// The page, as far as starting a flight needs it.
const elements = new Map<string, { hidden: boolean; textContent: string }>();
const element = (id: string) => elements.get(id) ?? (elements.set(id, Object.assign({ hidden: true, textContent: "" }, { querySelectorAll: () => [] })), elements.get(id)!);
Object.assign(globalThis, { document: { getElementById: element, body: { classList: { toggle() {}, remove() {} } } }, window: globalThis, matchMedia: () => ({ matches: false }) });
const { Cockpit } = await import("../../dashboard/live/beam-cockpit.ts");

/** A cockpit whose aircraft arrive after so many ms, or fail to (negative). */
function cockpit(ms: Record<string, number>) {
  element("flight").hidden = true;
  const craft = {
    id: "",
    async load(id: string) {
      this.id = id; // as Craft.load does, which lets an earlier one go without an error
      await new Promise((done) => setTimeout(done, Math.abs(ms[id])));
      if (ms[id] < 0) throw Error("This aircraft did not load.");
    },
  };
  const c = Object.create(Cockpit.prototype) as InstanceType<typeof Cockpit>;
  Object.assign(c, {
    craft, flight: null, chase: null, courses: [], course: null, race: null, ghost: { flight: null }, rings: { race: null }, keys: new Set(), said: 0, changed() {}, sound: { start() {}, stop() {} },
    begin: () => ({ place: [0, 0], yaw: 0 }), world: { half: [20000, 20000], ground: () => 0, parts: () => [] },
  });
  return c;
}
const pick = (c: ReturnType<typeof cockpit>, id: string) => ((c.pick = id), c.fly());

test("a flight that was left while the aircraft loaded does not start", async () => {
  const c = cockpit({ mavic3: 5 });
  const flying = pick(c, "mavic3");
  c.leave();
  await flying;
  assert.equal(c.flight, null);
  await pick(c, "mavic3");
  assert.equal(c.flight!.id, "mavic3");
  assert.equal(element("flight").hidden, false);
  clearTimeout(c.said);
});

test("the aircraft picked last is the one that flies, whichever arrives first or not at all", async () => {
  for (const slow of [20, -20, -2]) {
    const c = cockpit({ mq9: slow, mavic3: 10 });
    await Promise.all([pick(c, "mq9"), pick(c, "mavic3")]);
    assert.equal(c.flight?.id, "mavic3", String(slow));
    assert.equal(element("flight").hidden, false);
    clearTimeout(c.said);
  }
});

test("time runs at its own pace again in the hangar and after leaving", () => {
  const c = cockpit({});
  c.hurry(50);
  c.leave();
  assert.equal(c.haste, 1);
  Object.assign(c, { sort() {} });
  Object.assign(element("hangar"), { showModal() {} });
  c.hurry(50);
  c.choose();
  assert.equal(c.haste, 1);
});

test("Q climbs and E descends, the side arrows turn, and the other two do nothing", () => {
  const c = cockpit({});
  c.sticks = { forward: 0, right: 0, turn: 0, lift: 0 };
  const held = (code: string) => ((c.keys = new Set([code])), c.sample());
  assert.deepEqual(["KeyQ", "KeyE", "Space", "ShiftLeft"].map((code) => held(code).lift), [1, -1, 1, -1]);
  assert.deepEqual(["KeyQ", "KeyE", "ArrowLeft", "ArrowRight"].map((code) => held(code).turn), [0, 0, -1, 1]);
  for (const code of ["ArrowUp", "ArrowDown"]) assert.deepEqual(held(code), c.sticks);
});

test("only a gamepad with the standard layout flies, not a joystick that is plugged in", () => {
  const c = cockpit({});
  c.sticks = { forward: 0, right: 0, turn: 0, lift: 0 };
  const pads: object[] = [{ connected: true, mapping: "", axes: [1, 1, 1, 1] }];
  Object.defineProperty(globalThis, "navigator", { configurable: true, value: { getGamepads: () => [null, ...pads] } });
  assert.deepEqual(c.sample(), c.sticks);
  pads.push({ connected: true, mapping: "standard", axes: [1, -1, 0, 0] });
  const { turn, lift } = c.sample();
  assert.deepEqual([turn, lift], [1, 1]);
});

test("one aircraft turns in the hangar however often it is picked, and stops when the hangar closes", async () => {
  // A graphics context that takes any call.
  const any: any = new Proxy(() => {}, { get: (_, name) => (name === Symbol.toPrimitive ? () => 1 : any), apply: () => any });
  const frames = new Map<number, (now: number) => void>();
  let id = 0;
  Object.assign(document, { createElement: () => ({ getContext: () => any, addEventListener() {} }) });
  const packed = new Map(["vbat", "mavic3", "mq9"].map((id) => [`assets/aircraft/${id}.mesh`, pack(decode(new Uint8Array(readFileSync(new URL(`../../dashboard/live/assets/aircraft/${id}.glb`, import.meta.url))).buffer))]));
  Object.assign(globalThis, {
    requestAnimationFrame: (run: (now: number) => void) => (frames.set(++id, run), id),
    cancelAnimationFrame: (id: number) => frames.delete(id),
    fetch: async (path: string) => {
      if (path.includes("vbat")) await new Promise((done) => setTimeout(done, 15));
      return new Response(packed.get(path) as BodyInit);
    },
  });
  Object.assign(element("aircraft"), { querySelectorAll: () => [] });
  Object.assign(element("course"), { value: "" });
  Object.assign(element("preview"), { getContext: () => any, width: 300, height: 200 });
  const hangar = Object.assign(element("hangar"), { open: true });
  const c = cockpit({});
  for (const id of ["mavic3", "mavic3", "mq9", "mavic3", "mavic3"]) {
    c.show("vbat"); // arrives after the next one, which goes on turning
    c.show(id);
    await new Promise((done) => setTimeout(done, 30));
    for (const [id, run] of [...frames]) frames.delete(id), run(0);
    assert.equal(frames.size, 1, id);
  }
  hangar.open = false;
  for (const [id, run] of [...frames]) frames.delete(id), run(0);
  assert.equal(frames.size, 0);
});
