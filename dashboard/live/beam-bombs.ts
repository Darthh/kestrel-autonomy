// The GBU-39 glide bombs that some jets carry over Florida Sim, and everything that flies over Hormuz Sim: how they hang below the jet, fly to
// their mark and go off.
// What they do to the map is in beam-damage.ts.
import { fetchMesh } from "./airframes.ts";
import type { MeshPart } from "./airframes.ts";
import { GROW, MEND, RADIUS, Damage, insides, rubble, touches } from "./beam-damage.ts";
import type { Hit } from "./beam-damage.ts";
import type { Solid } from "./beam-detail.ts";
import { palette, upload } from "./beam-flight.ts";
import type { Craft, Flight, Piece, World } from "./beam-flight.ts";
import type { Vec3 } from "./beam-model.ts";
import type { Actor, BeamScene, Program, Shot } from "./beam-scene.ts";
import type { Explosion } from "./explosion.ts";
import { jets } from "./jets.ts";
import { MARK_STRIDE } from "./landmarks.ts";
import type { Ship, Tankers } from "./beam-tankers.ts";

interface Racks {
  /** Where the racks hang, ahead, up and to the right in the units of the jet's model: left and right in turn. */
  at: Vec3[];
  /** The wing has no pylon of its own there. */
  pylon?: boolean;
}
const pair = (ahead: number, up: number, aside: number): Vec3[] => [[ahead, up, -aside], [ahead, up, aside]];
/** The jets that carry them, four to a rack. The real F-35 has them inside, where nobody would see them. */
export const ARMED: Record<string, Racks> = {
  f35: { at: pair(-0.36, -0.016, 0.62), pylon: true },
  f15e: { at: [...pair(-0.2, -0.076, 0.55), ...pair(-0.3, -0.229, 0.317)] },
  f15ex: { at: [...pair(-0.2, -0.076, 0.55), ...pair(-0.3, -0.229, 0.317)] },
  f16: { at: pair(-0.57, -0.074, 0.7) },
};
export const load = (id: string) => (Object.hasOwn(ARMED, id) ? 4 * ARMED[id].at.length : 0);
/** What comes out of the belly of an aircraft without racks, where all carry some. */
const BELLY = 4;
/** How large a bomb is that an aircraft of so many metres takes along: a real one from 5 m on. */
const portion = (metres: number) => Math.max(0.15, Math.min(1, metres / 5));
/** Metres from the top of a rack to its bombs, in the order they go: ahead, up and to the right. */
const SLOTS: Vec3[] = [[0.93, -0.3, -0.13], [-0.93, -0.3, 0.13], [0.93, -0.3, 0.13], [-0.93, -0.3, -0.13]];
const PYLON = 0.36,
  /** Seconds that a bomb falls before its wings swing out, and that these take. */
  FREE = 0.7,
  SWING = 0.5,
  /** m/s that it glides at, and radians a second that it can turn. */
  GLIDE = 230,
  AGILE = 0.75,
  /** Seconds until an empty jet has new bombs. */
  RELOAD = 20,
  G = 9.81;
/** How long smoke stands over a hit, seconds. */
const BURNS = { wet: 14, built: 70, open: 22 };
/** How large an explosion is, and how long it smokes, by what it hit. */
const blaze = (built: boolean, wet: boolean) => ({ size: built ? 0.95 : wet ? 0.8 : 0.85, life: built ? BURNS.built : wet ? BURNS.wet : BURNS.open });
/** The most explosions drawn at a time. */
const BLASTS = 5;

/** Metres from the middle of a jet to its bombs, ahead, up and right, in the order they go: from each rack in turn. `unit` is one of its model's. */
function places(id: string, unit: number): Vec3[] {
  if (!Object.hasOwn(ARMED, id)) return Array<Vec3>(BELLY).fill([0, -0.12 * unit, 0]);
  const { at, pylon } = ARMED[id];
  return SLOTS.flatMap((slot) => at.map((rack): Vec3 => [rack[0] * unit + slot[0], rack[1] * unit + slot[1] - (pylon ? PYLON : 0), rack[2] * unit + slot[2]]));
}
const model = (name: string) => fetchMesh("aircraft/" + name, "Could not load the bombs");
/** All that hangs below a jet as one part of its model, for the hangar. */
export async function slung(id: string, parts: MeshPart[]): Promise<MeshPart[]> {
  if (!Object.hasOwn(ARMED, id)) return [];
  const [bomb, rack] = await Promise.all([model("gbu39"), model("bru61")]);
  const wide = [0, 2].map((axis) => {
    const [low, high] = [Math.min, Math.max].map((most) => parts.reduce((sum, { pivot, vertices }) => {
      for (let i = axis; i < vertices.length; i += 10) sum = most(sum, vertices[i] + pivot[axis]);
      return sum;
    }, 0));
    return high - low;
  });
  const unit = jets[id].size / Math.max(...wide),
    { at, pylon } = ARMED[id],
    vertices: number[] = [],
    indices: number[] = [];
  const add = (part: MeshPart, place: Vec3) => {
    const first = vertices.length / 10;
    for (let i = 0; i < part.vertices.length; i += 10) for (let k = 0; k < 10; k++) vertices.push(k < 3 ? (part.vertices[i + k] + part.pivot[k] + place[k]) / unit : part.vertices[i + k]);
    for (const index of part.indices) indices.push(first + index);
  };
  for (const spot of at)
    for (const part of rack) {
      const own = part.name === "Pylon";
      if (own && !pylon) continue;
      add(part, spot.map((v, i) => v * unit - (i === 1 && pylon && !own ? PYLON : 0)) as Vec3);
    }
  for (const place of places(id, unit)) for (const part of bomb) add(part, place);
  return [{ name: "Body", pivot: [0, 0, 0], axis: [0, 1, 0], reach: 0, vertices: new Float32Array(vertices), indices: new Uint32Array(indices) }];
}

interface Falling {
  p: Vec3;
  v: Vec3;
  mark: Vec3;
  since: number;
  /** One's own: the others hear of those from here. */
  mine: boolean;
  /** The number of the tanker that it is meant for, which sails on meanwhile. */
  ship?: number;
  /** Its size, as a share of a real one's. */
  size: number;
}
interface Ruin {
  hit: Hit;
  size: number;
  life: number;
  /** Rubble, and the insides of what stood there: made once a camera is near. */
  meshes?: { vao: WebGLVertexArrayObject; buffers: WebGLBuffer[]; count: number }[];
}
const length = (v: readonly number[]) => Math.hypot(...v);
const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));

/** Fly one bomb on towards its mark. */
export function glide(bomb: Pick<Falling, "p" | "v" | "mark" | "since">, dt: number) {
  bomb.since += dt;
  const { p, v, mark } = bomb;
  v[2] -= G * dt;
  if (bomb.since > FREE) {
    const flat = Math.hypot(mark[0] - p[0], mark[1] - p[1]),
      // From afar it aims above the mark, to come down on it steeply.
      goal = [mark[0] - p[0], mark[1] - p[1], mark[2] + 0.35 * flat * clamp(flat / 900, 0, 1) - p[2]],
      far = Math.max(1, length(goal)),
      speed = Math.max(1, length(v)),
      [now, wish] = [v.map((c) => c / speed), goal.map((c) => c / far)],
      off = Math.acos(clamp(now.reduce((sum, c, i) => sum + c * wish[i], 0), -1, 1)),
      // Close by, or falling steeply on it, it turns as hard as it needs to.
      turn = Math.min(1, ((AGILE + 90 / far) * dt) / Math.max(1e-6, off)),
      way = now.map((c, i) => c + (wish[i] - c) * turn),
      long = length(way) || 1,
      pace = speed + (GLIDE - speed) * (1 - Math.exp(-0.35 * dt));
    way.forEach((c, i) => (v[i] = (c / long) * pace));
  }
  for (let i = 0; i < 3; i++) p[i] += v[i] * dt;
}
/** Where a bomb falls that is let go here and now without a mark, and what lies there. */
export function ballistic(p: Vec3, v: Vec3, surface: (x: number, y: number, z: number) => number): Vec3 | null {
  const at = (t: number): Vec3 => [p[0] + v[0] * t, p[1] + v[1] * t, p[2] + v[2] * t - 0.5 * G * t * t],
    clear = (t: number) => {
      const [x, y, z] = at(t);
      return z > surface(x, y, z);
    };
  for (let t = 0, step = 0.2; t < 120; ) {
    // In short steps where it may meet a roof.
    const [x, y, z] = at(t);
    t += step = z > surface(x, y, Infinity) + 260 ? 0.2 : 0.04;
    if (clear(t)) continue;
    let [a, b] = [t - step, t];
    for (let k = 0; k < 8; k++) clear((a + b) / 2) ? (a = (a + b) / 2) : (b = (a + b) / 2);
    return at(b);
  }
  return null;
}
/** Why a bomb let go at p cannot reach a mark, or nothing if it can: it is flown there in advance, over open ground. Without an engine it
 *  glides eight times as far as it falls, on top of what the jet's speed gives it. */
export function reaches(p: Vec3, v: Vec3, mark: Vec3) {
  const [x, y, z] = mark.map((c, i) => c - p[i]),
    far = Math.hypot(x, y),
    pace = Math.hypot(v[0], v[1]);
  if (z > -25) return "Too low";
  if (far > -8 * z + 4 * pace) return "Too far";
  const bomb = { p: [...p] as Vec3, v: [...v] as Vec3, mark, since: 0 };
  while (bomb.since < 200 && bomb.p[2] > mark[2]) {
    glide(bomb, 0.05);
    if (Math.hypot(...bomb.p.map((c, i) => c - mark[i])) < 0.03 * length(bomb.v) + 3) return "";
  }
  return x * v[0] + y * v[1] < 0.5 * far * pace && far > 300 ? "Turn towards it" : "Too close";
}

export class Bombs implements Actor {
  declare scene: BeamScene;
  declare world: World;
  damage = new Damage();
  falling: Falling[] = [];
  ruins: Ruin[] = [];
  /** What one aims at by a click, or null for wherever the bomb falls. */
  mark: Vec3 | null = null;
  /** Seconds until there are new bombs. */
  wait = 0;
  /** Over Hormuz Sim: its tankers, and what a bomb on one of them does. */
  fleet: Tankers | null = null;
  sunk: (ship: Ship) => void = () => {};
  /** The page's clock, ms. */
  now = 0;
  private pieces: { bomb: Piece[]; rack: Piece[] } | null = null;
  private paint?: { craft: Program; explosion: Explosion };
  private dark = 0;
  /** Tells the other players of a hit, and one's own ears. */
  declare struck: (at: Vec3) => void;
  declare heard: (metres: number) => void;

  constructor(scene: BeamScene, world: World, struck: Bombs["struck"], heard: Bombs["heard"]) {
    Object.assign(this, { scene, world, struck, heard });
    scene.actors.push(this);
    scene.stores = this;
    scene.gone = (x, y) => this.damage.hits.length > 0 && this.damage.gone(x, y, this.now);
  }
  async load() {
    const parts = async (name: string) => (await model(name)).map((part) => upload(this.scene.gl, part));
    const [paint, bomb, rack] = await Promise.all([palette(this.scene), parts("gbu39"), parts("bru61")]);
    this.paint = paint;
    this.pieces = { bomb, rack };
  }

  // --- below the jet

  private show({ at }: Program, pieces: Piece[], [x, y, z]: Vec3, open: number) {
    const { gl } = this.scene;
    for (const { name, pivot, axis, vao, count, type } of pieces) {
      // The front wings turn back to back with the rear ones, 60 degrees each.
      const [, kind, side] = name.split("_"),
        a = kind ? (Math.PI / 3) * open * ((kind === "front") === (side === "L") ? -1 : 1) : 0;
      gl.uniform3f(at("pivot"), x + pivot[0], y + pivot[1], z + pivot[2]);
      gl.uniform3fv(at("axis"), axis);
      gl.uniform2f(at("turn"), Math.cos(a), Math.sin(a));
      gl.bindVertexArray(vao);
      gl.drawElements(gl.TRIANGLES, count, type, 0);
    }
  }
  /** Set up the aircraft's program for things measured in metres. */
  private bare({ at }: Program, axes: { forward: Vec3; right: Vec3; up: Vec3 }, size = 1) {
    const { gl } = this.scene;
    gl.uniformMatrix3fv(at("body"), false, [...axes.forward, ...axes.up, ...axes.right].map((c) => c * size));
    gl.uniform1f(at("metre"), size);
    gl.uniform1f(at("tip"), 1e9);
    gl.uniform3f(at("petals"), -1e9, 1, 0);
    gl.uniform2f(at("iris"), 0, 0);
    gl.uniform1f(at("hot"), 0);
  }
  hang(craft: Craft, paint: Program) {
    const { flight } = craft;
    if (!flight || !this.pieces || !Object.hasOwn(ARMED, flight.id)) return;
    const unit = flight.size / craft.span,
      { at, pylon } = ARMED[flight.id],
      all = places(flight.id, unit),
      { rack, bomb } = this.pieces;
    this.bare(paint, flight.axes());
    for (const spot of at) {
      const [x, y, z] = spot.map((v) => v * unit);
      if (pylon) this.show(paint, rack.filter(({ name }) => name === "Pylon"), [x, y, z], 0);
      this.show(paint, rack.filter(({ name }) => name !== "Pylon"), [x, y - (pylon ? PYLON : 0), z], 0);
    }
    for (const place of all.slice(all.length - (flight.bombs ?? all.length))) this.show(paint, bomb, place, 0);
  }

  // --- dropping

  /** How many an aircraft carries. */
  carried(id: string) {
    return load(id) || (this.fleet ? BELLY : 0);
  }
  arm(flight: Flight) {
    flight.bombs = this.carried(flight.id) || undefined;
    this.wait = 0;
  }
  private surface = (x: number, y: number, z: number) => {
    const ground = this.world.ground(x, y);
    // Nothing on this map but masts is taller than 200 m.
    return z > ground + 200 ? ground : Math.max(ground, ...this.world.parts(x, y).filter(([base]) => base < z + 1).map(([, top]) => top));
  };
  /** Where the next bomb goes, and why it cannot, if so. */
  aim(flight: Flight, ship: Ship | null = null): { at: Vec3 | null; why: string } {
    if (ship) return { at: ship.p, why: reaches(flight.p, flight.v, ship.p) };
    if (this.mark) return { at: this.mark, why: reaches(flight.p, flight.v, this.mark) };
    const at = ballistic(flight.p, flight.v, this.surface);
    return { at, why: at && this.scene.area.has(at[0], at[1]) ? "" : "Off the map" };
  }
  /** Mark what lies along a line of sight. True if there is anything. */
  point(eye: Vec3, way: Vec3) {
    this.mark = null;
    for (let t = 15, step = 4; t < 40_000; t += step = Math.max(4, 0.006 * t)) {
      const at = (d: number) => eye.map((v, i) => v + way[i] * d) as Vec3,
        [x, y, z] = at(t);
      if (z > this.surface(x, y, z)) continue;
      let [a, b] = [t - step, t];
      for (let k = 0; k < 12; k++) {
        const c = at((a + b) / 2);
        c[2] > this.surface(...c) ? (a = (a + b) / 2) : (b = (a + b) / 2);
      }
      const found = at(b);
      if (this.scene.area.has(found[0], found[1])) this.mark = found;
      break;
    }
    return !!this.mark;
  }
  /** Let one go. Gives back why not, or nothing. */
  drop(flight: Flight, unit: number, ship: Ship | null = null) {
    if (!flight.bombs) return `New bombs in ${Math.ceil(this.wait)} s`;
    if (flight.landed || flight.crashed) return "Take off first";
    const { at, why } = this.aim(flight, ship);
    if (why || !at) return why || "Nothing below";
    const place = places(flight.id, unit).at(-flight.bombs)!,
      { forward, right, up } = flight.axes();
    this.falling.push({
      p: flight.p.map((v, i) => v + forward[i] * place[0] + up[i] * place[1] + right[i] * place[2]) as Vec3,
      v: flight.v.map((v, i) => v - 4 * up[i]) as Vec3,
      mark: [...at],
      since: 0,
      mine: true,
      ship: ship?.id,
      size: Object.hasOwn(ARMED, flight.id) ? 1 : portion(flight.size),
    });
    if (!--flight.bombs) this.wait = RELOAD;
    return "";
  }

  // --- in the air, and what comes of it

  /** Fly on by `dt` seconds. True when a jet has been given new bombs. */
  step(dt: number, now: number, flight: Flight | null) {
    this.now = now;
    for (const bomb of [...this.falling])
      for (let left = dt; left > 0; left -= 0.02) {
        const step = Math.min(0.02, left),
          ship = this.fleet?.ship(bomb.ship);
        if (ship) bomb.mark = [ship.p[0], ship.p[1], 12];
        glide(bomb, step);
        const [x, y, z] = bomb.p,
          near = length(bomb.p.map((v, i) => v - bomb.mark[i])) < length(bomb.v) * step + 1.5,
          gone = !this.scene.area.has(x, y) || bomb.since > 400;
        if (!near && !gone && z > this.surface(x, y, z)) continue;
        this.falling.splice(this.falling.indexOf(bomb), 1);
        const below = gone ? null : (this.fleet?.at(x, y) ?? (near ? ship : null));
        if (below) this.sunk(below);
        else if (!gone) {
          this.hit(near ? bomb.mark : bomb.p, now);
          if (bomb.mine) this.struck(near ? bomb.mark : bomb.p);
        }
        break;
      }
    if (this.damage.mend(now)) {
      // Shadows follow what grows back, but not at every frame.
      if (now - this.dark > 400) this.shade(now);
    }
    for (const ruin of this.ruins.filter(({ hit }) => !this.damage.hits.includes(hit))) {
      this.clear(ruin);
      this.shade(now);
    }
    if (!flight?.bombs && flight && this.carried(flight.id) && this.wait > 0 && (this.wait -= dt) <= 0) {
      this.arm(flight);
      return true;
    }
    return false;
  }
  private shade(now: number) {
    this.dark = now;
    this.scene.shadowsStale = true;
  }
  /** Something goes off at a place, now or some time ago. */
  hit(at: Vec3, since: number) {
    const [x, y] = at;
    if (!at.every(Number.isFinite) || !this.scene.area.has(x, y)) return; // the server passes on what other pages say
    const ground = this.scene.height(x, y),
      wet = this.scene.wet(x, y),
      // Of what stood there before: a second bomb finds only the rubble.
      built = Math.max(0, ...this.scene.over(x, y).map(([, top]) => top - ground)) > 2,
      hit: Hit = { at: [...at], since, ground, wet };
    this.damage.hits.push(hit);
    this.ruins.push({ hit, ...blaze(built, wet) });
    this.shade(this.now);
    if (this.now - since < 1000) this.heard(length(at.map((v, i) => v - this.scene.eye[i])));
  }
  private clear(ruin: Ruin) {
    const { gl } = this.scene;
    for (const { vao, buffers } of ruin.meshes ?? []) {
      gl.deleteVertexArray(vao);
      for (const buffer of buffers) gl.deleteBuffer(buffer);
    }
    this.ruins.splice(this.ruins.indexOf(ruin), 1);
  }
  /** Whether anything moves, so that the picture must be drawn again. */
  get busy() {
    return this.scene.shadowsStale || this.falling.length > 0 || this.ruins.some(({ hit, life }) => this.now - hit.since < 1000 * life + 500 || this.now - hit.since > MEND - GROW - 200);
  }
  /** Tell the shaders of the holes round a camera, and make what lies in the near ones. */
  prepare({ eye }: Shot) {
    const { scene, damage } = this;
    scene.harm = damage.pack(eye, this.now);
    if (!scene.nearby.props.length) return; // its paints are not there yet
    for (const ruin of this.ruins) {
      const { at } = ruin.hit,
        away = Math.hypot(at[0] - eye[0], at[1] - eye[1]);
      if (ruin.meshes || away > 6000) continue;
      const [width, height] = scene.area.meta.size,
        tile = scene.area.tile(Math.floor((at[0] + width / 2) / 1000), Math.floor((height / 2 - at[1]) / 1000));
      if (scene.area.built(tile) && !scene.area.fine.has(tile)) continue; // its houses are not there yet
      ruin.hit.ground = scene.height(at[0], at[1]);
      ruin.hit.wet = scene.wet(at[0], at[1]);
      const shells = scene.round(at[0], at[1], RADIUS).filter(({ ring, top }) => top > ruin.hit.ground + 1 && touches(ring, at, 0.9 * RADIUS));
      // Far off, or for who joins late, nothing was known of the houses when it went off.
      if (shells.length) Object.assign(ruin, blaze(true, ruin.hit.wet));
      const put = (solid: Solid) => {
        const { vao, buffers } = scene.nearby.mesh(solid.bytes.slice(0, 4 * MARK_STRIDE * solid.count), solid.indices());
        return { vao, buffers, count: 6 * solid.count };
      };
      ruin.meshes = [rubble(ruin.hit, shells), insides(ruin.hit, shells)].map(put);
    }
  }
  draw(_: BeamScene, use: (p: Program) => void, casting = false) {
    const { scene, falling, paint, pieces } = this,
      { gl } = scene;
    if (paint && pieces && falling.length) {
      const { craft } = paint;
      use(craft);
      gl.uniform1i(craft.at("worn"), 1);
      gl.uniform2f(craft.at("steer"), 0, 0);
      gl.uniform1i(craft.at("ghost"), 0);
      gl.uniform1i(craft.at("glass"), 0);
      for (const { p, v, since, size } of falling) {
        const speed = length(v) || 1,
          forward = v.map((c) => c / speed) as Vec3,
          flat = Math.hypot(forward[0], forward[1]) || 1,
          right: Vec3 = [forward[1] / flat, -forward[0] / flat, 0],
          up: Vec3 = [right[1] * forward[2] - right[2] * forward[1], right[2] * forward[0] - right[0] * forward[2], right[0] * forward[1] - right[1] * forward[0]];
        this.bare(craft, { forward, right, up }, size);
        gl.uniform3fv(craft.at("place"), p);
        gl.uniform3fv(craft.at("off"), p.map((c, i) => c - scene.eye[i]));
        this.show(craft, pieces.bomb, [0, 0, 0], clamp((since - FREE) / SWING, 0, 1));
      }
    }
    if (casting) return;
    const { marks } = scene.programs,
      near = this.ruins.filter(({ meshes, hit }) => meshes && Math.hypot(hit.at[0] - scene.eye[0], hit.at[1] - scene.eye[1]) < 6000);
    if (!near.length) return;
    use(marks);
    gl.uniform1i(marks.at("materials"), 10);
    gl.vertexAttrib1f(5, 1);
    for (const { meshes, hit } of near) {
      gl.vertexAttrib4f(4, 0, 0, -6 * (1 - this.damage.reach(hit, this.now) / RADIUS), 0); // it sinks away as the rest grows back
      meshes!.forEach(({ vao, count }, i) => {
        if (!count) return;
        gl.uniform1i(marks.at("ruin"), i + 1);
        gl.bindVertexArray(vao);
        gl.drawElements(gl.TRIANGLES, count, gl.UNSIGNED_INT, 0);
      });
    }
    gl.uniform1i(marks.at("ruin"), 0);
  }
  glow(scene: BeamScene, use: (p: Program) => void, { eye }: Shot) {
    const { paint } = this;
    if (!paint) return;
    const lit = this.ruins
      .map(({ hit, size, life }) => ({ hit, size, life, since: (this.now - hit.since) / 1000, away: length(hit.at.map((v, i) => v - eye[i])) }))
      .filter(({ since, life, away }) => since >= 0 && since < life && away < 15_000)
      .sort((a, b) => a.since - b.since) // the latest
      .slice(0, BLASTS)
      .sort((a, b) => b.away - a.away);
    for (const { hit, size, life, since } of lit) {
      const { at, ground } = hit;
      paint.explosion.draw({ at: [at[0], at[1], ground + 0.4 * Math.max(0, at[2] - ground)], size, since, life, wet: hit.wet }, use);
    }
    if (lit.length) scene.gl.bindVertexArray(null);
  }
}
