// Flying an aircraft from the hangar round a KestrelBeam city, for fun: a light flight model, its two cameras and its picture.
// The Drone Simulator flies the engine's real dynamics. Here a stick asks for a speed or a turn and gets it.
import { decode, proxy, specs } from "./airframes.ts";
import type { Actor, BeamScene, Program, Shot } from "./beam-scene.ts";
import { craftFragment, craftVertex } from "./beam-shaders.ts";
import type { Vec3 } from "./beam-model.ts";
import { jets, topSpeed } from "./jets.ts";
import type { Jet } from "./jets.ts";

/** What the sticks ask for, each from -1 to 1. */
export interface Input {
  forward: number;
  right: number;
  turn: number;
  lift: number;
}
/** What there is to fly round and into. */
export interface World {
  /** Metres from the middle to the east and the north edge. */
  half: [number, number];
  ground(x: number, y: number): number;
  /** Base and top of every building part over a point. */
  parts(x: number, y: number): [base: number, top: number][];
}

/** The larger of each aircraft's wingspan and length in metres, or its width over the rotors. The models are drawn about 3 m wide. */
const SIZES: Record<string, number> = {
  vbat: 3, xbat: 11.9, ghostx: 2.6, bolt: 0.9, mq9: 20.1, mq1b: 16.8, mq8b: 8.4, mq8c: 12.6, rq4b: 39.9, rq7b: 4.3,
  lucas: 3, x47b: 18.9, neuron: 12.5, avenger: 20.1, akinci: 20, aksungur: 24.2, mavic3: 0.5, evomax: 0.65, mq28: 11.7,
  vampire: 1.9, orlan10: 3.1, leleka: 2, shark: 3.4, tb2: 12, mohajer6: 10, ch95: 12, wingloong2: 20.5, hermes900: 15,
  shahed238: 3.5, shahed136: 3.5, lancet: 1.65, switchblade600: 1.8, hx2: 1.2, warmate: 1.6, hornet: 2.2, harop: 3,
  fp1: 4, liutyi: 6.7, gerbera: 2.5, molniya: 1.5, ram2x: 2.3, fpv: 0.35,
};
const G = 9.81,
  CEILING = 3000;
const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));
const ease = (from: number, to: number, rate: number, dt: number) => from + (to - from) * (1 - Math.exp(-rate * dt));

export class Flight {
  declare id: string;
  declare world: World;
  /** Whether it can stand still in the air. The others must keep moving. */
  declare hovers: boolean;
  /** A fighter jet flies by its real figures. */
  declare jet: Jet | undefined;
  declare ceiling: number;
  declare size: number;
  /** Its fastest and, for a wing, its slowest speed, m/s. */
  declare top: number;
  declare slow: number;
  declare p: Vec3;
  v: Vec3 = [0, 0, 0];
  /** Clockwise from north, nose up and right wing down, radians. */
  declare yaw: number;
  pitch = 0;
  roll = 0;
  throttle = 0.45;
  climb = 0;
  spin = 0;
  landed = false;
  crashed = false;
  /** Seconds in the air, and how many a full tank or battery gives.
   *  shortcut: its published range at top speed, burnt evenly; give each aircraft its endurance if hovering should cost more than cruising. */
  aloft = 0;
  declare lasts: number;

  /** In the air over a point, clear of whatever stands there. */
  constructor(id: string, world: World, [x, y]: readonly number[], yaw: number) {
    this.id = id;
    this.world = world;
    const jet = (this.jet = Object.hasOwn(jets, id) ? jets[id] : undefined);
    this.hovers = proxy[id] === "multirotor";
    this.size = jet?.size ?? SIZES[id];
    this.ceiling = jet?.ceiling ?? CEILING;
    this.top = jet ? topSpeed(jet, 0) : parseFloat(specs[id][1].replace(/[~,]/g, "")) / 3.6;
    this.lasts = ((jet?.range ?? parseFloat(specs[id][3].replace(/[~,]/g, ""))) * 1000) / this.top;
    this.slow = jet ? jet.slow / 3.6 : this.hovers ? 0 : Math.max(12, this.top * 0.24);
    this.yaw = yaw;
    [x, y] = [x, y].map((v, i) => clamp(v, 300 - world.half[i], world.half[i] - 300));
    let above = this.surface(x, y);
    // A wing needs a clear run ahead.
    for (let d = 0; d < (jet ? 3000 : this.hovers ? 60 : 900); d += 15) above = Math.max(above, this.surface(x + d * Math.sin(yaw), y + d * Math.cos(yaw)));
    this.p = [x, y, above + (jet ? 150 : this.hovers ? 25 : 70)];
    if (!this.hovers) this.v = this.ahead(this.speedAsked());
  }

  get speed() {
    return Math.hypot(...this.v);
  }
  /** What is left in the tank or battery, 0 to 1. */
  get fuel() {
    return Math.max(0, 1 - this.aloft / this.lasts);
  }
  speedAsked = () => this.slow + this.throttle * (this.top - this.slow);
  /** The highest thing at or below a height over a point. */
  surface(x: number, y: number, z = Infinity) {
    let high = this.world.ground(x, y);
    for (const [base, top] of this.world.parts(x, y)) if (base < z && top > high) high = top;
    return high;
  }
  ahead(speed: number): Vec3 {
    const flat = Math.cos(this.climb) * speed;
    return [Math.sin(this.yaw) * flat, Math.cos(this.yaw) * flat, Math.sin(this.climb) * speed];
  }

  step(input: Input, dt: number) {
    if (this.crashed) return;
    this.spin += dt * (this.landed ? 14 : 38);
    if (!this.landed) this.aloft += dt;
    // Without power it comes down, a wing in a glide.
    if (!this.fuel) input = { ...input, forward: this.hovers ? input.forward : -1, lift: Math.min(input.lift, -0.4) };
    if (this.jet) input = this.inside(input);
    let { turn } = input;
    // Near the edge of the detailed city the aircraft comes round by itself, a fast one sooner.
    const [x, y] = this.p,
      { half } = this.world;
    if (!this.jet && Math.max(Math.abs(x) - half[0], Math.abs(y) - half[1]) > -100 - 3 * this.speed) {
      const off = Math.atan2(-x, -y) - this.yaw,
        round = Math.atan2(Math.sin(off), Math.cos(off));
      if (Math.abs(round) > 0.7) turn = Math.sign(round);
    }
    if (this.hovers) this.hover({ ...input, turn }, dt);
    else this.wing({ ...input, turn }, dt);
    if (this.p[2] > this.ceiling) {
      this.p[2] = this.ceiling;
      this.v[2] = Math.min(0, this.v[2]);
      this.climb = Math.min(0, this.climb);
    }
    this.move(dt);
  }

  /** The way a jet turns to stay on the map, or 0 while it goes where it likes. */
  coming = 0;
  /** A jet's circle is kilometres wide, so it turns along the edge of the map just when it must. */
  inside(input: Input): Input {
    const { speed, yaw } = this,
      radius = speed ** 2 / (G * Math.tan(this.bank));
    const [sin, cos] = [Math.sin(yaw), Math.cos(yaw)];
    const edges = [sin, cos].map((way, i) => {
      const side = Math.sign(this.p[i]) || 1;
      // How much of its speed leads off the map, which turn makes that less, and how far off the edge is.
      return { out: side * way, away: Math.sign(side * (i ? sin : -cos)), room: this.world.half[i] - side * this.p[i] - 100 };
    });
    if (this.coming && !edges.some(({ out, room }) => room < 0.5 * radius && out > -0.1)) this.coming = 0;
    if (!this.coming) {
      // How far each turn would swing beyond an edge. In a corner the short way round can be the wide one.
      const [left, right] = [-1, 1].map((turn) =>
        Math.max(...edges.map(({ out, away, room }) => (out > 0 ? radius * (1 - turn * away * Math.sqrt(1 - out * out)) + 2 * speed * out - room : -Infinity))));
      if (Math.min(left, right) > 0) this.coming = right < left ? 1 : -1;
    }
    return this.coming ? { ...input, right: 0, turn: this.coming } : input;
  }

  hover({ forward, right, turn, lift }: Input, dt: number) {
    if (this.landed && lift <= 0.1) {
      this.v = [0, 0, 0];
      return;
    }
    this.landed = false;
    this.yaw += turn * 1.7 * dt;
    const [s, c] = [Math.sin(this.yaw), Math.cos(this.yaw)],
      reach = Math.max(1, Math.hypot(forward, right));
    const [ahead, across] = [(forward / reach) * this.top, (right / reach) * this.top * 0.6];
    const before = [...this.v];
    this.v[0] = ease(this.v[0], s * ahead + c * across, 0.9, dt);
    this.v[1] = ease(this.v[1], c * ahead - s * across, 0.9, dt);
    this.v[2] = ease(this.v[2], lift * Math.min(14, this.top * 0.45), 2.2, dt);
    // It leans into its acceleration, and into the wind of its own speed.
    const [ax, ay] = [0, 1].map((i) => (this.v[i] - before[i]) / dt + this.v[i] * 0.22);
    this.pitch = ease(this.pitch, -clamp((s * ax + c * ay) / G, -0.6, 0.6), 7, dt);
    this.roll = ease(this.roll, clamp((c * ax - s * ay) / G, -0.5, 0.5), 7, dt);
  }

  /** How far it banks in its tightest level turn. A jet's wings carry no more than its limit, and less than that when it is slow. */
  get bank() {
    return this.jet ? Math.acos(1 / clamp((this.speed / (0.85 * this.slow)) ** 2, 1.05, this.jet.g)) : 1.15;
  }
  wing({ forward, right, turn, lift }: Input, dt: number) {
    const { jet } = this;
    if (jet) this.top = topSpeed(jet, this.p[2]);
    this.throttle = clamp(this.throttle + forward * 0.45 * dt, 0, 1);
    this.roll = ease(this.roll, clamp(right + turn, -1, 1) * this.bank, 3, dt);
    this.climb = ease(this.climb, lift * 0.55, 2.2, dt);
    const speed = this.speed;
    // A drone turns four times as tightly as a real one would, so that it can stay inside the city. A fighter needs no help.
    this.yaw += (((jet ? 1 : 4) * G * Math.tan(this.roll)) / Math.max(speed, 20)) * dt;
    let gain = ease(speed, this.speedAsked(), 0.6, dt) - speed;
    if (jet) gain = clamp(gain, -0.8 * G * dt, G * dt); // about what its engines push and its brakes hold
    this.v = this.ahead(Math.max(this.slow * 0.8, speed + gain - 0.35 * G * Math.sin(this.climb) * dt));
    this.pitch = this.climb + 0.04 + 0.1 * Math.abs(this.roll) * (1 - this.throttle);
  }

  /** Go where the speed leads, unless something is in the way.
   *  shortcut: trees, traffic, wires and road bridges are not solid, add them to World.parts if flying low should matter. */
  move(dt: number) {
    const steps = Math.max(1, Math.ceil((this.speed * dt) / 2)),
      belly = Math.min(1.5, this.size * 0.14);
    for (let k = 0; k < steps; k++) {
      const next = this.p.map((v, i) => v + (this.v[i] * dt) / steps) as Vec3;
      const floor = this.surface(next[0], next[1], this.p[2] - belly + 0.6);
      const wall = this.world.parts(next[0], next[1]).some(([base, top]) => next[2] + belly > base && next[2] - belly < top - 0.6);
      if (!wall && next[2] - belly > floor) {
        this.p = next;
        continue;
      }
      if (!this.hovers || this.speed > 9) {
        this.crashed = true;
        this.v = [0, 0, 0];
      } else if (wall) {
        this.v = [-0.4 * this.v[0], -0.4 * this.v[1], this.v[2] * 0.5]; // a bump
      } else {
        this.p[2] = floor + belly;
        this.v = [0, 0, 0];
        this.pitch = this.roll = 0;
        this.landed = true;
      }
      return;
    }
  }

  /** Its own forward, right and up in the world. */
  axes(share = 1): { forward: Vec3; right: Vec3; up: Vec3 } {
    const [sy, cy, sp, cp, sr, cr] = [this.yaw, this.pitch * share, this.roll * share].flatMap((a) => [Math.sin(a), Math.cos(a)]);
    const flat = [cy, -sy, 0],
      high = [-sy * sp, -cy * sp, cp];
    return {
      forward: [sy * cp, cy * cp, sp],
      right: flat.map((v, i) => v * cr - high[i] * sr) as Vec3,
      up: high.map((v, i) => v * cr + flat[i] * sr) as Vec3,
    };
  }
}

/** The camera on the nose, or the one that follows behind. */
export class Chase {
  first = false;
  /** Where the follower stands round the aircraft, and how far off in aircraft lengths. */
  around = 0;
  above = 0.24;
  away = 2.6;
  declare yaw: number;
  constructor(flight: Flight) {
    this.yaw = flight.yaw;
  }
  shot(flight: Flight, aspect: number, dt: number): Shot {
    const { p, size, world } = flight;
    const agl = p[2] - world.ground(p[0], p[1]);
    // Photos and shadows follow by how much of the city one sees, not by how far off the camera is.
    const rest = { aircraft: p, focus: p.map((v, i) => v + flight.v[i] * 0.6) as Vec3, distance: clamp(agl * 1.4 + 90, 120, 3200) };
    if (this.first) {
      // A quadcopter's camera hangs level. The others show the horizon tilt.
      const axes = flight.axes(flight.hovers && flight.id !== "fpv" ? 0.3 : 1);
      const lens = aspect > 1 ? 1.05 : 1.4;
      return { ...axes, eye: p.map((v, i) => v + axes.forward[i] * size * 0.45) as Vec3, lens: [lens, lens * aspect], near: 0.6, ...rest };
    }
    const off = Math.atan2(Math.sin(flight.yaw - this.yaw), Math.cos(flight.yaw - this.yaw));
    this.yaw += off * (1 - Math.exp(-3.2 * dt));
    const yaw = this.yaw + this.around,
      pitch = clamp(this.above - flight.climb * 0.5, -0.5, 1.5);
    const forward: Vec3 = [Math.sin(yaw) * Math.cos(pitch), Math.cos(yaw) * Math.cos(pitch), -Math.sin(pitch)],
      right: Vec3 = [Math.cos(yaw), -Math.sin(yaw), 0],
      up: Vec3 = [Math.sin(yaw) * Math.sin(pitch), Math.cos(yaw) * Math.sin(pitch), Math.cos(pitch)];
    const lens = aspect > 1 ? 1.35 : 1.7;
    let reach = this.away * size + 1;
    const at = (d: number) => p.map((v, i) => v - forward[i] * d + up[i] * size * 0.28) as Vec3;
    // Come closer rather than look out from inside a building.
    for (let k = 0; k < 5; k++, reach *= 0.7) {
      const [x, y, z] = at(reach);
      if (!world.parts(x, y).some(([base, top]) => z > base && z < top)) break;
    }
    const eye = at(reach);
    eye[2] = Math.max(eye[2], world.ground(eye[0], eye[1]) + 0.8);
    return { eye, forward, right, up, lens: [lens, lens * aspect], near: clamp(reach * 0.2, 0.3, 4), ...rest };
  }
}

/** One program draws all aircraft of a scene. */
const paints = new WeakMap<BeamScene, Program>();
/** An aircraft in the scene, and its shadow on what lies below. */
export class Craft implements Actor {
  flight: Flight | null = null;
  hidden = false;
  /** Half see-through, and without a shadow. */
  ghost = false;
  /** The aircraft asked for last. */
  id = "";
  declare gl: WebGL2RenderingContext;
  declare scene: BeamScene;
  /** How large the model is in its own units, and how far its right wing reaches. */
  span = 3;
  tip = 1.5;
  parts: { name: string; pivot: number[]; vao: WebGLVertexArrayObject; count: number; type: number; buffers: WebGLBuffer[] }[] = [];
  constructor(scene: BeamScene) {
    this.gl = scene.gl;
    this.scene = scene;
    scene.actors.push(this);
  }
  /** Fetch an aircraft and put it in place of the last one. */
  async load(id: string) {
    this.id = id;
    const response = await fetch(`assets/aircraft/${id}.glb`);
    if (!response.ok) throw new Error("This aircraft did not load. Try again, or pick another.");
    const parts = decode(await response.arrayBuffer()),
      gl = this.gl;
    if (this.id !== id) return; // another was asked for meanwhile, or it has left
    if (!paints.has(this.scene)) paints.set(this.scene, this.scene.compile(craftVertex, craftFragment));
    this.clear();
    const reach = [Infinity, -Infinity, Infinity, -Infinity];
    this.parts = parts
      .filter(({ name }) => name !== "Gear") // flown with its wheels up
      .map(({ name, pivot, vertices, indices }) => {
        for (let i = 0; i < vertices.length; i += 10)
          for (const [k, axis] of [0, 2].entries()) {
            const v = vertices[i + axis] + pivot[axis];
            reach[2 * k] = Math.min(reach[2 * k], v);
            reach[2 * k + 1] = Math.max(reach[2 * k + 1], v);
          }
        const vao = gl.createVertexArray(),
          buffers = [gl.createBuffer(), gl.createBuffer()];
        gl.bindVertexArray(vao);
        gl.bindBuffer(gl.ARRAY_BUFFER, buffers[0]);
        gl.bufferData(gl.ARRAY_BUFFER, vertices, gl.STATIC_DRAW);
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, buffers[1]);
        gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, indices, gl.STATIC_DRAW);
        for (const [slot, numbers, offset] of [[0, 3, 0], [1, 3, 12], [2, 4, 24]]) {
          gl.enableVertexAttribArray(slot);
          gl.vertexAttribPointer(slot, numbers, gl.FLOAT, false, 40, offset);
        }
        gl.bindVertexArray(null);
        return { name, pivot, vao, buffers, count: indices.length, type: indices instanceof Uint32Array ? gl.UNSIGNED_INT : gl.UNSIGNED_SHORT };
      });
    this.span = Math.max(reach[1] - reach[0], reach[3] - reach[2]);
    this.tip = Object.hasOwn(jets, id) ? Infinity : reach[3]; // a jet has lamps of its own
  }
  clear() {
    for (const { vao, buffers } of this.parts) {
      this.gl.deleteVertexArray(vao);
      for (const buffer of buffers) this.gl.deleteBuffer(buffer);
    }
    this.parts = [];
  }
  /** Take it out of the scene for good. */
  drop() {
    this.id = "";
    this.clear();
    this.scene.actors.splice(this.scene.actors.indexOf(this), 1);
  }
  /** The canopy of a jet, over the sky and the city behind it. */
  panes(scene: BeamScene, use: (p: Program) => void) {
    const { gl } = this;
    if (this.ghost || !this.parts.some((part) => part.name === "Glass")) return;
    gl.enable(gl.BLEND);
    gl.blendFuncSeparate(gl.ONE, gl.ONE_MINUS_SRC_ALPHA, gl.ZERO, gl.ZERO); // the alpha of an aircraft is 0
    gl.depthMask(false);
    this.draw(scene, use, false, true);
    gl.depthMask(true);
    gl.disable(gl.BLEND);
  }
  draw(_: BeamScene, use: (p: Program) => void, casting = false, panes = false) {
    const { flight, gl } = this;
    if (!flight || !this.parts.length || (casting ? this.ghost : this.hidden)) return;
    const { p, size, spin } = flight;
    const { forward, right, up } = flight.axes(),
      k = size / this.span,
      paint = paints.get(this.scene)!,
      at = paint.at;
    use(paint);
    gl.uniformMatrix3fv(at("body"), false, [...forward, ...up, ...right].map((v) => v * k));
    gl.uniform3fv(at("place"), p);
    gl.uniform1f(at("tip"), this.tip);
    gl.uniform1i(at("ghost"), Number(this.ghost));
    gl.uniform1i(at("glass"), Number(panes));
    for (const part of this.parts) {
      if ((part.name === "Glass") !== panes) continue;
      const turns = part.name.startsWith("Rotor_"),
        a = turns ? spin * (part.name.includes("CCW") ? -1 : 1) : 0;
      gl.uniform3fv(at("pivot"), part.pivot);
      gl.uniform3f(at("spin"), part.name.startsWith("Rotor_X") ? 1 : part.name.startsWith("Rotor_Y") ? -1 : 0, Math.cos(a), Math.sin(a));
      gl.bindVertexArray(part.vao);
      gl.drawElements(gl.TRIANGLES, part.count, part.type, 0);
    }
  }
}
