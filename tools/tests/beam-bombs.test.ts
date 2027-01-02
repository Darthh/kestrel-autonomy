// The glide bombs over Florida Sim: how they fly, what they do to the map, and that it mends.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { ARMED, ballistic, glide, load, reaches, slung } from "../../dashboard/live/beam-bombs.ts";
import { GROW, MEND, MOST, RADIUS, Damage, insides, rubble, spans, touches } from "../../dashboard/live/beam-damage.ts";
import type { Hit } from "../../dashboard/live/beam-damage.ts";
import { Blocks } from "../../dashboard/live/beam-model.ts";
import type { City, Shell, Vec3 } from "../../dashboard/live/beam-model.ts";
import { jets } from "../../dashboard/live/jets.ts";
import { MEND as KEPT } from "../../worker/beam.ts";
import { decode, pack } from "../glb.ts";

const live = new URL("../../dashboard/live/", import.meta.url);
const bytes = (path: string) => new Uint8Array(readFileSync(new URL(path, live))).buffer;
globalThis.fetch = (async (path: string) => new Response(pack(decode(bytes(path.replace(".mesh", ".glb")))) as BodyInit)) as typeof fetch;
const flat = () => 0;

/** Fly a bomb until it is at its mark or in the ground. Gives back how far off it is, and the seconds it took. */
function fly(p: Vec3, v: Vec3, mark: Vec3) {
  const bomb = { p: [...p] as Vec3, v: [...v] as Vec3, mark, since: 0 };
  let near = Infinity;
  while (bomb.since < 300 && bomb.p[2] > mark[2] - 1 && near > 6) {
    glide(bomb, 0.02);
    near = Math.min(near, Math.hypot(...bomb.p.map((c, i) => c - mark[i])));
  }
  return { near, seconds: bomb.since };
}

test("a bomb hits its mark from any height and speed that may drop it", () => {
  let tried = 0;
  for (const height of [120, 400, 1500, 5000, 12000])
    for (const speed of [90, 200, 420])
      for (const share of [0.15, 0.4, 0.7, 0.97])
        for (const aside of [0, 0.25]) {
          const far = share * (8 * height + 4 * speed),
            mark: Vec3 = [far * Math.sin(aside), far * Math.cos(aside), 0],
            v: Vec3 = [0, speed, 0];
          if (reaches([0, 0, height], v, mark)) continue;
          tried++;
          const { near, seconds } = fly([0, 0, height], v, mark);
          assert.ok(near < 6, `${near} m off from ${height} m at ${speed} m/s, ${Math.round(far)} m away`);
          assert.ok(seconds < 30 + far / 100, `${seconds} s`);
        }
  assert.ok(tried > 70, `${tried}`);
});

test("without a mark a bomb goes where it falls, onto whatever stands there", () => {
  const at = ballistic([0, 0, 500], [0, 200, 0], flat)!;
  assert.ok(Math.abs(at[1] - 200 * Math.sqrt(1000 / 9.81)) < 3 && Math.abs(at[2]) < 3, `${at}`);
  const roof = ballistic([0, 0, 500], [0, 200, 0], (_, y) => (y > 1500 && y < 1800 ? 120 : 0))!;
  assert.ok(Math.abs(roof[2] - 120) < 3 && roof[1] < at[1]);
  assert.ok(fly([0, 0, 500], [0, 200, 0], at).near < 6);
});

test("what is behind, above or too far off cannot be marked", () => {
  const from: Vec3 = [0, 0, 1000],
    v: Vec3 = [0, 200, 0];
  assert.equal(reaches(from, v, [0, 3000, 0]), "");
  assert.equal(reaches(from, v, [0, 12000, 0]), "Too far");
  assert.equal(reaches(from, v, [0, -3000, 0]), "Turn towards it");
  assert.equal(reaches(from, v, [0, 3000, 990]), "Too low");
});

test("a hole is there for five minutes, then grows back, and the server remembers it for as long", () => {
  assert.equal(MEND, 5 * 60_000);
  assert.equal(KEPT, MEND);
  const damage = new Damage(),
    hit: Hit = { at: [100, 200, 5], since: 1000, ground: 2, wet: false };
  damage.hits.push(hit);
  assert.ok(damage.gone(105, 200, 2000) && !damage.gone(130, 200, 2000));
  assert.deepEqual([...damage.pack([0, 0, 0], 2000)], [100, 200, 2, RADIUS]);
  assert.equal(damage.mend(MEND - GROW), false);
  assert.equal(damage.mend(MEND - GROW / 2 + 1000), true);
  assert.equal(damage.reach(hit, MEND - GROW / 2 + 1000), RADIUS / 2);
  assert.ok(!damage.gone(105, 200, MEND + 900));
  damage.mend(MEND + 1000);
  assert.equal(damage.hits.length, 0);
  // The shaders take only so many: the nearest.
  for (let i = 0; i < 3 * MOST; i++) damage.hits.push({ ...hit, at: [i * 50, 0, 0] });
  const packed = damage.pack([0, 0, 0], 2000);
  assert.equal(packed.length, 4 * MOST);
  assert.equal(Math.max(...packed.filter((_, i) => i % 4 === 0)), 50 * (MOST - 1));
  assert.match(readFileSync(new URL("shaders/beam.glsl", live), "utf8"), new RegExp(`uniform vec4 harm\\[${MOST}\\];`));
});

const house: Shell = { ring: [[0, 0], [30, 0], [30, 20], [18, 20], [18, 10], [0, 10]], base: 2, top: 16 };
test("floors and walls stay inside the building, and rubble round the hole", () => {
  assert.deepEqual(spans(house.ring, 15, 1), [[18, 30]]);
  assert.deepEqual(spans(house.ring, 5, 1), [[0, 30]]);
  assert.ok(touches(house.ring, [25, 15, 0], 1) && touches(house.ring, [-3, 5, 0], 4) && !touches(house.ring, [5, 17, 0], 4));
  const hit: Hit = { at: [20, 8, 16], since: 0, ground: 2, wet: false };
  const corners = (solid: ReturnType<typeof insides>) => {
    const view = new DataView(solid.bytes);
    return Array.from({ length: 4 * solid.count }, (_, i) => [0, 1, 2].map((k) => view.getFloat32(24 * i + 4 * k, true)));
  };
  const inner = corners(insides(hit, [house]));
  assert.ok(inner.length > 200);
  for (const [x, y, z] of inner) {
    assert.ok(z >= 2 - 1e-3 && z < 16, `${z}`);
    assert.ok(x > -0.01 && x < 30.01 && y > -0.51 && y < 20.51 && !(x < 17.4 && y > 10.51), `${x}, ${y} lies outside`);
  }
  const heap = corners(rubble(hit, [house]));
  for (const [x, y, z] of heap) assert.ok(Math.hypot(x - 20, y - 8) < 1.7 * RADIUS && z > 0 && z < 12, `${x}, ${y}, ${z}`);
  assert.deepEqual(rubble(hit, [house]).bytes, rubble(hit, [house]).bytes, "everyone sees the same");
  assert.ok(rubble({ ...hit, wet: true }, []).count < rubble(hit, [house]).count / 4, "little floats");
});

test("the buildings round a point are found with their outlines", () => {
  const q = (v: number) => Math.round((v / 1000 + 0.5) * 65535),
    city = { prisms: Uint16Array.of(1, 0, 20, 160), rings: Uint16Array.of(4), points: Uint16Array.from([[10, 10], [40, 10], [40, 30], [10, 30]].flatMap(([x, y]) => [q(x), q(-y)])) } as unknown as City,
    blocks = new Blocks(city, 1000);
  assert.equal(blocks.round(-400, -400, 10).length, 0);
  const [{ ring, base, top }] = blocks.round(5, 5, 10);
  assert.deepEqual([base, top], [2, 16]);
  assert.ok(ring.every(([x, y], i) => Math.hypot(x - [10, 40, 40, 10][i], y - [10, 10, 30, 30][i]) < 0.02), `${ring}`);
});

test("the F-35, F-15E, F-15EX and F-16 carry the bombs below their wings, and no other jet does", async () => {
  assert.deepEqual(Object.keys(jets).filter((id) => load(id)).sort(), ["f15e", "f15ex", "f16", "f35"]);
  for (const id of Object.keys(ARMED)) {
    const parts = decode(bytes(`assets/aircraft/${id}.glb`)),
      [hung] = await slung(id, parts),
      height = (v: ArrayLike<number>) => Array.from({ length: v.length / 10 }, (_, i) => v[10 * i + 1]);
    assert.equal(load(id) % 8, 0, id);
    assert.ok(Math.min(...height(hung.vertices)) > -0.42 && Math.max(...height(hung.vertices)) < 0.03, `${id}: from ${Math.min(...height(hung.vertices))} to ${Math.max(...height(hung.vertices))}`);
    // As many on the left as on the right.
    let side = 0;
    for (let i = 2; i < hung.vertices.length; i += 10) side += Math.sign(hung.vertices[i]);
    assert.ok(Math.abs(side) < 0.02 * (hung.vertices.length / 10), id);
  }
  assert.deepEqual(await slung("f15c", []), []);
});

test("the bomb is as long and wide as the real one, and its wings are parts that swing", () => {
  const parts = decode(bytes("assets/aircraft/gbu39.glb")),
    body = parts.find(({ name }) => name === "Body")!;
  const extent = (axis: number) => {
    let [low, high] = [Infinity, -Infinity];
    for (let i = axis; i < body.vertices.length; i += 10) [low, high] = [Math.min(low, body.vertices[i]), Math.max(high, body.vertices[i])];
    return high - low;
  };
  assert.ok(Math.abs(extent(0) - 1.8) < 0.02, `${extent(0)} m long`);
  assert.deepEqual(parts.map(({ name }) => name).filter((name) => name !== "Body").sort(), ["Hinge_front_L", "Hinge_front_R", "Hinge_rear_L", "Hinge_rear_R"]);
});
