// What finds and hits the tankers of Hormuz Sim: the lock on the one ahead, and the missiles that fly to it with their smoke.
import { Craft, palette } from "./beam-flight.ts";
import type { Flight } from "./beam-flight.ts";
import type { Vec3 } from "./beam-model.ts";
import type { Actor, BeamScene, Program, Shot } from "./beam-scene.ts";
import { puffFragment, puffVertex } from "./beam-shaders.ts";
import type { Ship, Tankers } from "./beam-tankers.ts";
import { jets } from "./jets.ts";

/** Metres within which a lock holds, for missiles and where there are only bombs, seconds that it takes, and how far off the nose it may be,
 *  in radians, to begin and to last. */
export const REACH = 30_000,
  LOCKING = 1.4;
const SHORT = 6000,
  AHEAD = 0.42,
  ASIDE = 0.8,
  /** Seconds until there are new missiles, and that one flies at most. */
  RELOAD = 20,
  BURNS = 70,
  /** m/s², and radians a second. */
  PUSH = 130,
  AGILE = 1.5,
  /** Metres between two puffs of smoke, seconds that each stays, and how many there may be. */
  GAP = 7,
  LASTS = 7,
  PUFFS = 3200;
/** How many missiles each aircraft carries: crewed jets four, and drones as large as a Predator two. */
export const missiles = (flight: Pick<Flight, "id" | "size">) => (Object.hasOwn(jets, flight.id) ? 4 : flight.size > 6 ? 2 : 0);

/** Where they hang below the wings of each jet, the outer pair first: ahead, up to the wing and aside, in the units of its model. */
const RAILS: Record<string, Vec3[]> = {
  f16: [[-0.6, -0.004, 0.9], [-0.45, -0.004, 0.48]],
  f35: [[-0.6, -0.003, 1.05], [-0.58, -0.008, 0.85]],
  fa18e: [[-0.5, -0.024, 0.95], [-0.45, -0.005, 0.66]],
  fa18c: [[-0.58, -0.014, 0.95], [-0.5, 0, 0.66]],
  f15c: [[-0.6, 0, 0.76], [-0.45, 0, 0.5]],
  f15e: [[-0.68, -0.01, 0.93], [-0.62, 0, 0.77]],
  f15ex: [[-0.68, -0.01, 0.93], [-0.62, 0, 0.77]],
};
/** Metres ahead, up and right of the middle for the one that goes when so many are left. `unit` is one of the model's. */
function rail(flight: Flight, unit: number, left: number): Vec3 {
  const side = left % 2 ? 1 : -1,
    at = RAILS[flight.id]?.[left > 2 ? 0 : 1];
  return at ? [at[0] * unit, at[1] * unit - 0.24, at[2] * unit * side] : [0, -0.06 * flight.size - 0.4, 0.18 * flight.size * side];
}

interface Missile {
  p: Vec3;
  v: Vec3;
  target: number;
  since: number;
  /** m/s that it reaches. */
  top: number;
  /** Metres since its last puff. */
  gap: number;
}
const length = (v: readonly number[]) => Math.hypot(...v);

/** Fly one missile on towards a place: it falls free of the jet, then climbs or dives to come down on the deck from above. */
export function chase(missile: Pick<Missile, "p" | "v" | "since" | "top">, mark: Vec3, dt: number) {
  missile.since += dt;
  const { p, v } = missile,
    flat = Math.hypot(mark[0] - p[0], mark[1] - p[1]),
    goal = [mark[0] - p[0], mark[1] - p[1], mark[2] + 0.12 * Math.max(0, Math.min(flat - 1200, 12_000)) - p[2]],
    far = Math.max(1, length(goal)),
    speed = Math.max(1, length(v)),
    now = v.map((c) => c / speed),
    wish = goal.map((c) => c / far),
    off = Math.acos(Math.max(-1, Math.min(1, now[0] * wish[0] + now[1] * wish[1] + now[2] * wish[2]))),
    free = missile.since < 0.35,
    // Close by it turns as hard as it needs to.
    turn = free ? 0 : Math.min(1, ((AGILE + 260 / far) * dt) / Math.max(1e-6, off)),
    way = now.map((c, i) => c + (wish[i] - c) * turn),
    long = length(way) || 1,
    pace = free ? speed : Math.min(missile.top, speed + PUSH * dt);
  way.forEach((c, i) => (v[i] = (c / long) * pace));
  if (free) v[2] -= 9.81 * dt;
  for (let i = 0; i < 3; i++) p[i] += v[i] * dt;
}

export class Missiles implements Actor {
  declare scene: BeamScene;
  declare fleet: Tankers;
  /** The tanker that the seeker looks at, for how many seconds, and whether someone picked it by a click. */
  target: number | null = null;
  held = 0;
  picked = false;
  /** Seconds until there are new missiles. */
  wait = 0;
  flying: Missile[] = [];
  /** x, y, z, age from 0 to 1, metres across and a number of its own, for each puff. */
  private smoke = new Float32Array(6 * PUFFS);
  private puffs = 0;
  private gl?: { program: Program; vao: WebGLVertexArrayObject; buffer: WebGLBuffer };
  /** One has hit a tanker, or something else. */
  declare struck: (ship: Ship) => void;
  declare missed: (at: Vec3) => void;

  constructor(scene: BeamScene, fleet: Tankers, struck: Missiles["struck"], missed: Missiles["missed"]) {
    Object.assign(this, { scene, fleet, struck, missed });
    scene.actors.push(this);
  }
  async load() {
    const { scene } = this,
      { gl } = scene,
      [{ program }] = await Promise.all([scene.ready({ program: scene.link(puffVertex, puffFragment) }), palette(scene)]);
    const vao = gl.createVertexArray(),
      buffer = gl.createBuffer();
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, this.smoke.byteLength, gl.DYNAMIC_DRAW);
    for (const [slot, size, at] of [[0, 4, 0], [1, 2, 16]]) {
      gl.enableVertexAttribArray(slot);
      gl.vertexAttribPointer(slot, size, gl.FLOAT, false, 24, at);
      gl.vertexAttribDivisor(slot, 1);
    }
    gl.bindVertexArray(null);
    this.gl = { program, vao, buffer };
  }

  get locked() {
    return this.target !== null && this.held >= LOCKING;
  }
  arm(flight: Flight) {
    flight.missiles = missiles(flight) || undefined;
    this.target = null;
    this.held = this.wait = 0;
    this.picked = false;
  }
  /** Look at a tanker that someone clicked on, or let go of it if they click on it again. */
  pick(id: number) {
    const again = this.target === id && this.picked;
    this.target = again ? null : id;
    this.held = 0;
    this.picked = !again;
  }
  /** Keep the seeker on the tanker ahead. */
  seek(flight: Flight | null, dt: number) {
    const armed = flight && !flight.crashed && !flight.landed && (flight.bombs !== undefined || flight.missiles !== undefined);
    if (!armed) return void ((this.target = null), (this.held = 0));
    const { forward } = flight.axes(),
      off = ({ p }: Ship) => {
        const way = p.map((c, i) => c - flight.p[i]),
          far = length(way);
        return far > (flight.missiles === undefined ? SHORT : REACH) ? Infinity : Math.acos(Math.max(-1, Math.min(1, way.reduce((sum, c, i) => sum + c * forward[i], 0) / far)));
      },
      // Drones that hover look wherever they are turned, and down.
      wide = flight.hovers ? 2 : 1,
      held = this.fleet.ship(this.target);
    if (held && off(held) < ASIDE * (this.picked ? 2 : 1) * wide) {
      this.held += dt;
      return;
    }
    this.picked = false;
    this.held = 0;
    // The nearest to the nose, but rather a near one than one behind it.
    const [best] = this.fleet.ships.map((ship) => ({ ship, off: off(ship), far: length(ship.p.map((c, i) => c - flight.p[i])) })).filter((s) => s.off < AHEAD * wide).sort((a, b) => a.off + a.far / 50_000 - b.off - b.far / 50_000);
    this.target = best?.ship.id ?? null;
  }
  /** Let one go. Gives back why not, or nothing. */
  fire(flight: Flight, unit: number) {
    if (!flight.missiles) return flight.missiles === undefined ? "This aircraft carries no missiles" : `New missiles in ${Math.ceil(this.wait)} s`;
    if (flight.landed || flight.crashed) return "Take off first";
    if (!this.locked) return this.target === null ? "No tanker ahead to lock on to" : "Locking on";
    const { forward, right, up } = flight.axes(),
      at = rail(flight, unit, flight.missiles);
    this.flying.push({
      p: flight.p.map((c, i) => c + forward[i] * at[0] + up[i] * at[1] + right[i] * at[2]) as Vec3,
      v: flight.v.map((c, i) => c - 6 * up[i]) as Vec3,
      target: this.target!,
      since: 0,
      top: flight.jet ? 760 : 460,
      gap: 0,
    });
    if (!--flight.missiles) this.wait = RELOAD;
    return "";
  }

  /** Fly on by `dt` seconds. True when an aircraft has been given new missiles. */
  step(dt: number, flight: Flight | null) {
    for (const missile of [...this.flying])
      for (let left = dt; left > 0; left -= 0.02) {
        const step = Math.min(0.02, left),
          ship = this.fleet.ship(missile.target),
          { p, v } = missile,
          // Someone else sank her: it flies on to where it was going.
          mark: Vec3 = ship ? [ship.p[0], ship.p[1], 9] : [p[0] + v[0] * 9, p[1] + v[1] * 9, -400];
        chase(missile, mark, step);
        for (missile.gap += length(v) * step; missile.gap > GAP; missile.gap -= GAP) this.puff(p.map((c, i) => c - (v[i] / length(v)) * (missile.gap + 2)));
        const hit = this.fleet.at(p[0], p[1], p[2]) ?? (ship && length(p.map((c, i) => c - mark[i])) < length(v) * step + 8 ? ship : null),
          low = p[2] < this.scene.height(p[0], p[1]) + 1;
        if (!hit && !low && missile.since < BURNS) continue;
        this.flying.splice(this.flying.indexOf(missile), 1);
        if (hit) this.struck(hit);
        else if (low) this.missed([...p]);
        break;
      }
    // Smoke thins out and goes.
    const { smoke } = this;
    let kept = 0;
    for (let i = 0; i < this.puffs; i++) {
      const age = smoke[6 * i + 3] + dt / LASTS;
      if (age >= 1) continue;
      smoke.copyWithin(6 * kept, 6 * i, 6 * i + 6);
      smoke[6 * kept++ + 3] = age;
    }
    this.puffs = kept;
    if (flight?.missiles === 0 && this.wait > 0 && (this.wait -= dt) <= 0) {
      flight.missiles = missiles(flight);
      return true;
    }
    return false;
  }
  private puff(at: number[]) {
    if (this.puffs === PUFFS) this.smoke.copyWithin(0, 6), this.puffs--; // the oldest goes
    this.smoke.set([...at, 0, 1.1 + 0.5 * Math.random(), Math.random()], 6 * this.puffs++);
  }
  get busy() {
    return this.flying.length > 0 || this.puffs > 0;
  }

  draw({ gl, programs, actors, eye }: BeamScene, use: (p: Program) => void) {
    const mesh = this.fleet.missile,
      // Jets near the camera, with what they have left.
      armed = actors.flatMap((craft) => (craft instanceof Craft && craft.flight && !craft.hidden && !craft.flight.crashed && Object.hasOwn(RAILS, craft.flight.id) && length(craft.flight.p.map((c, i) => c - eye[i])) < 900 ? [{ flight: craft.flight, unit: craft.flight.size / craft.span }] : []));
    if (!mesh || !(this.flying.length || armed.length)) return;
    const { marks } = programs;
    use(marks);
    gl.uniform1i(marks.at("materials"), 10);
    gl.uniform1i(marks.at("posed"), 1);
    gl.vertexAttrib1f(5, 1);
    gl.bindVertexArray(mesh.vao);
    for (const { p, v } of this.flying) {
      const speed = length(v) || 1,
        [x, y, z] = v.map((c) => c / speed),
        flat = Math.hypot(x, y) || 1,
        side = [-y / flat, x / flat, 0];
      gl.uniformMatrix3fv(marks.at("pose"), false, [x, y, z, ...side, -side[1] * z, side[0] * z, flat]);
      gl.vertexAttrib4f(4, p[0], p[1], p[2], 0);
      gl.drawElements(gl.TRIANGLES, mesh.levels[3], gl.UNSIGNED_INT, 0);
    }
    for (const { flight, unit } of armed) {
      const { forward, right, up } = flight.axes();
      gl.uniformMatrix3fv(marks.at("pose"), false, [...forward, ...right.map((c) => -c), ...up]);
      for (let left = flight.missiles ?? 4; left > 0; left--) {
        const at = rail(flight, unit, left);
        gl.vertexAttrib4f(4, ...(flight.p.map((c, i) => c + forward[i] * at[0] + up[i] * at[1] + right[i] * at[2]) as Vec3), 0);
        gl.drawElements(gl.TRIANGLES, mesh.levels[3], gl.UNSIGNED_INT, 0);
      }
    }
    gl.uniform1i(marks.at("posed"), 0);
    gl.bindVertexArray(null);
  }
  glow({ gl }: BeamScene, use: (p: Program) => void, _: Shot) {
    if (!this.gl || !this.puffs) return;
    const { program, vao, buffer } = this.gl;
    use(program);
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferSubData(gl.ARRAY_BUFFER, 0, this.smoke, 0, 6 * this.puffs);
    gl.enable(gl.BLEND);
    gl.depthMask(false);
    gl.blendFuncSeparate(gl.ONE, gl.ONE_MINUS_SRC_ALPHA, gl.ZERO, gl.ONE);
    gl.drawArraysInstanced(gl.TRIANGLES, 0, 6, this.puffs);
    gl.depthMask(true);
    gl.disable(gl.BLEND);
    gl.bindVertexArray(null);
  }
}
