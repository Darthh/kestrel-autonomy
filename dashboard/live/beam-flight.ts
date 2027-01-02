// Flying an aircraft from the hangar round a KestrelBeam city, for fun: a light flight model, its two cameras and its picture.
// Ukraine Sim flies the engine's real dynamics. Here a stick asks for a speed or a turn and gets it.
import { decode, proxy, specs, topSpeed } from "./airframes.ts";
import type { MeshPart } from "./airframes.ts";
import type { Actor, BeamScene, Program, Shot } from "./beam-scene.ts";
import type { Cabin } from "./beam-cabin.ts";
import { craftFragment, craftVertex, pageFragment, plumeFragment, plumeVertex } from "./beam-shaders.ts";
import type { Vec3 } from "./beam-model.ts";
import { Hands, deflection, iris } from "./beam-surfaces.ts";
import { Explosion, blastShaders, burst } from "./explosion.ts";
import { fastest, jets } from "./jets.ts";
import type { Jet } from "./jets.ts";
import { Shape } from "./shapes.ts";
import { BUMP, flare, touchdown } from "./touchdown.ts";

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
  /** Whether a point lies on open water. */
  water?(x: number, y: number): boolean;
}

/** The larger of each aircraft's wingspan and length in metres, or its width over the rotors. The models are drawn about 3 m wide. */
const SIZES: Record<string, number> = {
  vbat: 3, xbat: 11.9, ghostx: 2.6, bolt: 0.9, fury: 11.3, omen: 7.3, roadrunner: 1.8, anvil: 0.75, altius600: 2.54, mq9: 20.1, mq1b: 16.8, mq8b: 8.4, mq8c: 12.6, rq4b: 39.9, rq7b: 4.3,
  lucas: 3, x47b: 18.9, neuron: 12.5, avenger: 20.1, akinci: 20, aksungur: 24.2, mavic3: 0.5, evomax: 0.65, mq28: 11.7,
  vampire: 1.9, orlan10: 3.1, leleka: 2, shark: 3.4, tb2: 12, mohajer6: 10, ch95: 12, wingloong2: 20.5, hermes900: 15,
  shahed238: 3.5, shahed136: 3.5, lancet: 1.65, switchblade600: 1.8, hx2: 1.2, warmate: 1.6, hornet: 2.2, harop: 3,
  fp1: 4, liutyi: 6.7, gerbera: 2.5, molniya: 1.5, ram2x: 2.3, fpv: 0.35,
};
/** How far it leans at most, in degrees, and how many degrees a second it rolls or, where it hovers, turns round.
 *  Estimates: the makers publish neither. Fighter-like jets pull about 4 g, drones that stay up for a day bank gently. */
const HANDLING: Record<string, [lean: number, rate: number]> = {
  xbat: [78, 150], fury: [76, 150], roadrunner: [70, 180], mq28: [76, 120], x47b: [65, 50], neuron: [65, 60], avenger: [55, 35], shahed238: [50, 60], rq4b: [25, 7],
  mq9: [45, 20], mq1b: [40, 18], akinci: [40, 15], aksungur: [35, 14], tb2: [40, 25], mohajer6: [40, 25], ch95: [40, 22], wingloong2: [40, 18], hermes900: [35, 16],
  vbat: [45, 60], omen: [45, 40], altius600: [45, 70], rq7b: [45, 45], orlan10: [40, 45], leleka: [45, 60], shark: [45, 55],
  lucas: [50, 60], shahed136: [45, 50], fp1: [40, 35], liutyi: [35, 30], gerbera: [45, 60], molniya: [45, 70],
  lancet: [60, 120], switchblade600: [60, 120], hx2: [60, 120], warmate: [55, 100], hornet: [55, 90], harop: [60, 70], ram2x: [50, 80],
  mavic3: [35, 100], evomax: [35, 100], bolt: [40, 120], anvil: [55, 180], fpv: [50, 180], vampire: [25, 45], ghostx: [30, 70], mq8b: [25, 35], mq8c: [25, 35],
};
/** The jets: where the nozzle ends, ahead and up, and half its height and width there, in the models' own units. Of two
 *  engines, how far each lies from the middle. */
export const JETS: Record<string, [ahead: number, up: number, high: number, wide: number, aside?: number]> = {
  xbat: [-1.227, 0, 0.113, 0.113], fury: [-1.64, 0.086, 0.045, 0.086], roadrunner: [-1.529, 0, 0.094, 0.094, 0.152], avenger: [-1.391, 0.022, 0.036, 0.12], rq4b: [-0.755, 0.087, 0.038, 0.038], x47b: [-0.922, 0.058, 0.026, 0.165],
  neuron: [-1.215, 0.046, 0.03, 0.15], mq28: [-1.493, 0.051, 0.085, 0.085], shahed238: [-1.507, 0.034, 0.06, 0.06],
  f16: [-1.7, -0.02, 0.09, 0.09], f35: [-1.405, -0.014, 0.089, 0.089], fa18e: [-1.576, 0.012, 0.064, 0.064, 0.093], fa18c: [-1.631, -0.018, 0.061, 0.061, 0.094],
  f15c: [-1.431, -0.054, 0.066, 0.066, 0.119], f15e: [-1.431, -0.054, 0.066, 0.066, 0.119], f15ex: [-1.444, -0.054, 0.075, 0.075, 0.119],
};
/** The X-BAT's F110 and the fighters light their afterburners above this throttle. The other jets have none. */
const DRY = 0.7;
export const burning = ({ id, jet, throttle }: Flight) => (jet || id === "xbat" ? clamp((throttle - DRY) / (1 - DRY), 0, 1) : 0);
/** By what share the lip of the nozzle opens on the X-BAT and the fighters. */
export const opening = ({ id, throttle, hands }: Flight) => (id === "xbat" ? iris(throttle, DRY) : (hands?.controls.nozzle ?? 0));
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
  /** HANDLING in radians. */
  declare lean: number;
  declare rate: number;
  declare p: Vec3;
  v: Vec3 = [0, 0, 0];
  /** Clockwise from north, nose up and right wing down, radians. */
  declare yaw: number;
  pitch = 0;
  roll = 0;
  throttle = 0.45;
  climb = 0;
  spin = 0;
  /** Where the X-BAT's nozzle points its jet, up and to the right, as slopes. */
  steer: [number, number] = [0, 0];
  /** What moves a fighter's surfaces and nozzles. */
  declare hands: Hands | null;
  /** How fast it turns on the spot, radians a second. */
  turning = 0;
  /** On the ground: standing, or for a wing also rolling. */
  landed = false;
  crashed = false;
  /** What went wrong, for how many seconds it lies there, and whether it burns. */
  why = "";
  since = 0;
  burns = false;
  /** Metres from its middle down to its wheels, or to its belly. */
  legs = 0;
  /** Its wheels are down. */
  gear = false;
  /** Bombs left below it, or undefined where it carries none that one could drop. */
  bombs?: number;
  /** Seconds in the air, and how many a full tank or battery gives.
   *  shortcut: its published range at top speed, burnt evenly; give each aircraft its endurance if hovering should cost more than cruising. */
  aloft = 0;
  declare lasts: number;

  /** In the air over a point, clear of whatever stands there. */
  constructor(id: string, world: World, [x, y]: readonly number[], yaw: number) {
    this.id = id;
    this.world = world;
    const jet = (this.jet = Object.hasOwn(jets, id) ? jets[id] : undefined);
    this.hands = jet ? new Hands() : null;
    this.hovers = proxy[id] === "multirotor";
    this.size = jet?.size ?? SIZES[id];
    this.legs = this.belly;
    this.ceiling = jet?.ceiling ?? CEILING;
    [this.lean, this.rate] = jet ? [Math.acos(1 / jet.g), (jet.roll * Math.PI) / 180] : HANDLING[id].map((v) => (v * Math.PI) / 180);
    this.top = jet ? fastest(jet, 0) : topSpeed(id);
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
  /** Metres from its middle to where its body ends, below and above. */
  get belly() {
    return Math.min(1.5, this.size * 0.14);
  }
  /** The fastest that it may touch down, m/s. */
  get fast() {
    return this.hovers ? BUMP : 1.5 * this.slow + 5;
  }
  /** Metres from its wheels to what lies below. */
  get height() {
    const [x, y, z] = this.p;
    return z - this.legs - this.surface(x, y, z);
  }
  lose(why: string, burns = true) {
    this.crashed = true;
    this.why = why;
    this.burns = burns;
    this.v = [0, 0, 0];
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
    if (this.crashed) {
      this.since += dt;
      return;
    }
    if (!this.landed) this.aloft += dt;
    // Without power it comes down, a wing in a glide.
    if (!this.fuel) input = { ...input, forward: this.hovers ? input.forward : -1, lift: Math.min(input.lift, -0.4) };
    if (this.hovers) this.hover((input = this.homeward(input)), dt);
    else if (this.landed) this.taxi(input, dt);
    else this.wing((input = this.inside(input)), dt);
    this.live(dt, input);
    if (this.p[2] > this.ceiling) {
      this.p[2] = this.ceiling;
      this.v[2] = Math.min(0, this.v[2]);
      this.climb = Math.min(0, this.climb);
    }
    this.move(dt);
  }

  /** Turn its rotors and move its surfaces. Someone else's flight has no input. */
  live(dt: number, input?: Input) {
    this.spin += dt * (this.landed ? 14 : 38);
    // Of someone else only the throttle is known, which stands for how fast they go.
    const speed = input ? this.speed : this.slow + this.throttle * (this.top - this.slow);
    this.gear = !this.hovers && (this.landed || (speed < 1.2 * this.fast && this.height < 120));
    this.hands?.move(this, DRY, dt, input);
  }
  /** Near the edge of the map what hovers comes round to its middle by itself. */
  homeward(input: Input): Input {
    const [x, y] = this.p,
      { half } = this.world,
      off = Math.atan2(-x, -y) - this.yaw,
      round = Math.atan2(Math.sin(off), Math.cos(off));
    if (Math.abs(round) < 0.7 || !half.some((far, i) => Math.abs(this.p[i]) + 100 + Math.max(0, this.v[i] * Math.sign(this.p[i])) * (3 + this.lean / this.rate) > far)) return input;
    return { ...input, turn: Math.sign(round) };
  }
  /** The way a wing turns to stay on the map, or 0 while it goes where it likes. */
  coming = 0;
  /** Its circle can be kilometres wide, so it turns along the edge just when it must. */
  inside(input: Input): Input {
    const { speed, yaw } = this,
      radius = speed ** 2 / (G * Math.tan(this.steepest())),
      late = speed * (1 + this.lean / this.rate), // how far it goes before it is banked
      [sin, cos] = [Math.sin(yaw), Math.cos(yaw)];
    const edges = [sin, cos].map((way, i) => {
      const side = Math.sign(this.p[i]) || 1;
      // How much of its speed leads off the map, which turn makes that less, and how far off the edge is.
      return { out: side * way, away: Math.sign(side * (i ? sin : -cos)), room: this.world.half[i] - side * this.p[i] - 100 };
    });
    if (this.coming && !edges.some(({ out, room }) => room < 0.5 * radius && out > -0.1)) this.coming = 0;
    if (!this.coming) {
      // How far each turn would swing beyond an edge. In a corner the short way round can be the wide one.
      const [left, right] = [-1, 1].map((turn) =>
        Math.max(...edges.map(({ out, away, room }) => (out > 0 ? radius * (1 - turn * away * Math.sqrt(1 - out * out)) + late * out - room : -Infinity))));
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
    this.turning = ease(this.turning, turn * this.rate, 5, dt);
    this.yaw += this.turning * dt;
    const [s, c] = [Math.sin(this.yaw), Math.cos(this.yaw)],
      reach = Math.max(1, Math.hypot(forward, right));
    const [ahead, across] = [(forward / reach) * this.top, (right / reach) * this.top * 0.6];
    // It speeds up, brakes and comes round only as hard as it can lean.
    const most = G * Math.tan(this.lean),
      change = [s * ahead + c * across, c * ahead - s * across].map((v, i) => (v - this.v[i]) * 0.9),
      held = Math.min(1, most / Math.hypot(...change, 1e-6));
    for (const i of [0, 1]) this.v[i] += change[i] * held * dt;
    // The landing help slows it down over the last metres.
    this.v[2] = ease(this.v[2], Math.max(lift * Math.min(14, this.top * 0.45), -flare(this.height)), 2.2, dt);
    // It leans into its acceleration, and into the wind of its own speed.
    const [ax, ay] = [0, 1].map((i) => change[i] * held + (0.65 * most * this.v[i]) / this.top);
    this.pitch = ease(this.pitch, -clamp(Math.atan((s * ax + c * ay) / G), -this.lean, this.lean), 7, dt);
    this.roll = ease(this.roll, clamp(Math.atan((c * ax - s * ay) / G), -this.lean, this.lean), 7, dt);
  }

  /** The steepest bank that its wings still carry it in at this speed. */
  steepest() {
    return Math.min(this.lean, Math.acos(Math.min(0.99, (this.slow * 0.8) ** 2 / Math.max(this.speed, 1) ** 2)));
  }
  wing({ forward, right, turn, lift }: Input, dt: number) {
    const { jet, speed, height } = this,
      // The landing help: slow and low it rounds out by itself and levels its wings, and on the way down it closes the throttle.
      landing = speed < this.fast && lift <= 0;
    if (jet) this.top = fastest(jet, this.p[2]);
    if (height < 100 && lift < -0.5 && forward <= 0) forward -= 0.45;
    this.throttle = clamp(this.throttle + forward * 0.45 * dt, 0, 1);
    const wanted = clamp(right + turn, -1, 1) * Math.min(this.steepest(), landing ? 0.08 + 0.05 * Math.max(0, height) : Infinity);
    this.roll += clamp((wanted - this.roll) * 3, -this.rate, this.rate) * dt;
    this.climb = ease(this.climb, Math.max(lift * 0.55, landing ? -Math.asin(Math.min(1, flare(height) / speed)) : -1), 2.2, dt);
    if (this.id === "xbat") this.steer = [lift + 0.6 * Math.abs(right + turn), right + turn].map((v, i) => ease(this.steer[i], clamp(v, -1, 1) * 0.2, 5, dt)) as [number, number];
    // A level, coordinated turn: the bank and the speed alone say how tight it is. Pulling hard costs speed.
    const pull = Math.tan(this.roll);
    this.yaw += ((G * pull) / speed) * dt;
    let gain = ease(speed, this.speedAsked(), 0.6, dt) - speed;
    if (jet) gain = clamp(gain, -0.8 * G * dt, G * dt); // about what its engines push and its brakes hold
    this.v = this.ahead(Math.max(this.slow * 0.8, speed + gain - G * (0.35 * Math.sin(this.climb) + (jet ? 0.012 : 0.03) * pull ** 2) * dt));
    this.pitch = this.climb + 0.04 + 0.1 * Math.abs(this.roll) * (1 - this.throttle);
  }

  /** A wing on its wheels rolls out, turns by its nose wheel, and flies again when it is fast enough. */
  taxi({ forward, right, turn, lift }: Input, dt: number) {
    this.throttle = clamp(this.throttle + forward * 0.45 * dt, 0, 1);
    const { speed, slow } = this;
    if (lift > 0.1 && speed > 0.9 * slow) {
      this.landed = false;
      this.climb = 0.08;
      this.p[2] += 0.05;
      this.v = this.ahead(speed);
      return;
    }
    const gain = clamp((this.throttle * 1.6 * slow - speed) * 1.5, forward < 0 ? -10 : -5, this.jet ? 9 : 6);
    this.yaw += clamp(right + turn, -1, 1) * Math.min(0.6, 4 / Math.max(speed, 1)) * Math.min(1, speed / 3) * dt;
    this.climb = 0;
    this.v = this.ahead(Math.max(0, speed + gain * dt));
    this.pitch = ease(this.pitch, 0, 2, dt);
    this.roll = ease(this.roll, 0, 5, dt);
  }

  /** Go where the speed leads, unless something is in the way.
   *  shortcut: trees, traffic, wires and road bridges are not solid, add them to World.parts if flying low should matter. */
  move(dt: number) {
    const { world, belly, legs, hovers } = this,
      steps = Math.max(1, Math.ceil((this.speed * dt) / 2));
    for (let k = 0; k < steps; k++) {
      const { speed } = this,
        next = this.p.map((v, i) => v + (this.v[i] * dt) / steps) as Vec3,
        [x, y] = next;
      const floor = this.surface(x, y, this.p[2] - legs + 0.6),
        earth = world.ground(x, y),
        // Ground that comes up under it.
        rise = Math.max(0, earth - world.ground(this.p[0], this.p[1]));
      const wall = world.parts(x, y).some(([base, top]) => next[2] + belly > base && next[2] - belly < top - 0.6);
      if (wall) {
        if (speed > BUMP || !(hovers || this.landed)) return this.lose("Hit a building");
        this.v = [-0.4 * this.v[0], -0.4 * this.v[1], this.v[2] * 0.5]; // a bump
        if (!hovers) this.v = [0, 0, (this.throttle = 0)];
        return;
      }
      const wet = floor < earth + 0.5 && !!world.water?.(x, y);
      if (this.landed && !hovers) {
        // Its wheels follow the ground, up to where that ends or grows too steep.
        const drop = this.p[2] - legs - floor;
        if (drop > 0.6 && speed > 0.9 * this.slow) this.landed = false;
        else if (drop > 0.6) return this.lose("Rolled over the edge");
        else if (wet) return this.lose("Rolled into the water", speed > BUMP);
        else if (rise > 0.25 * Math.hypot(x - this.p[0], y - this.p[1]) + 0.05 && speed > BUMP) return this.lose("Ground too uneven");
        else next[2] = floor + legs;
        this.p = next;
        continue;
      }
      if (next[2] - legs > floor) {
        this.p = next;
        continue;
      }
      const along = Math.hypot(this.v[0], this.v[1]),
        reach = Math.max(4, this.size / 2),
        tilt = [[reach, 0], [0, reach]].map(([a, b]) => world.ground(x + a, y + b) - world.ground(x - a, y - b)),
        // A flat roof or deck is level, whatever lies below it.
        slope = hovers || floor > earth + 0.5 ? 0 : Math.hypot(...tilt) / (2 * reach),
        sink = -this.v[2] + (floor > earth + 0.5 ? 0 : (rise * steps) / dt);
      const wrong = touchdown({ sink, speed: along, lean: hovers ? 0 : Math.abs(this.roll), slope }, this.fast);
      if (wrong || wet) return this.lose(wet ? "Lost in the water" : wrong, !!wrong);
      this.p[2] = floor + legs;
      this.landed = true;
      if (hovers) {
        this.v = [0, 0, 0];
        this.pitch = this.roll = 0;
      } else {
        this.climb = this.throttle = 0;
        this.v = this.ahead(along);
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

/** How far the pilot looks down when looking ahead, in radians: over the nose, with the panel in sight. */
const DOWN = 0.17;
/** The camera on the nose or in the cockpit, or the one that follows behind. */
export class Chase {
  first = false;
  /** The pilot's eyes in a jet whose cockpit is there, in metres ahead of its middle and above it. */
  seat: readonly [number, number] | null = null;
  /** Where the pilot looks from straight ahead, to the right and up in radians, and how closely. */
  gaze: [number, number] = [0, 0];
  closer = 1;
  /** Whether a drag holds the view there. Let go, it swings back to the front. */
  held = false;
  /** Where the follower stands round the aircraft, and how far off in aircraft lengths. */
  around = 0;
  above = 0.24;
  away = 2.6;
  declare yaw: number;
  constructor(flight: Flight) {
    this.yaw = flight.yaw;
  }
  /** Look round by a drag of so many pixels. */
  drag(dx: number, dy: number) {
    if (this.first && this.seat) this.gaze = [clamp(this.gaze[0] - (dx * 0.005) / this.closer, -2.5, 2.5), clamp(this.gaze[1] + (dy * 0.004) / this.closer, -1, 1.2)];
    else {
      this.around -= dx * 0.006;
      this.above = clamp(this.above + dy * 0.004, -0.3, 1.4);
    }
  }
  zoom(factor: number) {
    if (this.first && this.seat) this.closer = clamp(this.closer / factor, 0.75, 4);
    else this.away = clamp(this.away * factor, 1.3, 14);
  }
  shot(flight: Flight, aspect: number, dt: number): Shot {
    const { p, size, world } = flight;
    const agl = p[2] - world.ground(p[0], p[1]);
    // Photos and shadows follow by how much of the city one sees, not by how far off the camera is.
    const rest = { aircraft: p, focus: p.map((v, i) => v + flight.v[i] * 0.6) as Vec3, distance: clamp(agl * 1.4 + 90, 120, 3200) };
    if (this.first && !flight.crashed) {
      // A quadcopter's camera hangs level. The others show the horizon tilt.
      const axes = flight.axes(flight.hovers && flight.id !== "fpv" ? 0.3 : 1);
      if (this.seat) {
        if (!this.held) this.gaze = this.gaze.map((v) => ease(v, 0, 4, dt)) as [number, number];
        const [ahead, high] = this.seat,
          [sy, cy, sp, cp] = [this.gaze[0], this.gaze[1] - DOWN].flatMap((a) => [Math.sin(a), Math.cos(a)]),
          mix = (a: number, b: number, c: number) => p.map((_, i) => axes.forward[i] * a + axes.right[i] * b + axes.up[i] * c) as Vec3;
        const lens = (aspect > 1 ? 1.05 : 1.25) * this.closer;
        return {
          eye: p.map((v, i) => v + axes.forward[i] * ahead + axes.up[i] * high) as Vec3,
          forward: mix(cy * cp, sy * cp, sp), right: mix(-sy, cy, 0), up: mix(-cy * sp, -sy * sp, cp),
          lens: [lens, lens * aspect], near: 0.6, seated: true, ...rest,
        };
      }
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
    // It steps back from an explosion.
    const back = flight.burns ? 1 - Math.exp(-2.5 * flight.since) : 0;
    let reach = (this.away * size + 1) * (1 - back) + (14 + 95 * burst(size)) * back;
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

/** Wheels for a fighter, whose model has none: a nose leg and two main legs, from where its underside is there down to level ground. */
function undercarriage(parts: MeshPart[], size: number): MeshPart {
  const at = parts.filter(({ name }) => name === "Body").flatMap(({ vertices }) => Array.from({ length: vertices.length / 10 }, (_, i) => [vertices[10 * i], vertices[10 * i + 1], vertices[10 * i + 2]]));
  const [front, rear, side] = [at.reduce((m, p) => Math.max(m, p[0]), -9), at.reduce((m, p) => Math.min(m, p[0]), 9), at.reduce((m, p) => Math.max(m, p[2]), 0)],
    metre = Math.max(front - rear, 2 * side) / size,
    ground = at.reduce((m, p) => Math.min(m, p[1]), 9) - 0.45 * metre,
    shape = new Shape();
  for (const [along, aside, wheel] of [[0.74, 0, 0.29], [0.36, -1.35, 0.4], [0.36, 1.35, 0.4]]) {
    const [x, z, r] = [rear + along * (front - rear), aside * metre, wheel * metre],
      near = at.filter((p) => Math.hypot(p[0] - x, p[2] - z) < 0.5 * metre).map((p) => p[1]),
      top = near.length ? Math.min(...near) + 0.15 * metre : ground + 1.2 * metre;
    shape.bar([x, ground + r, z], [x, top, z], 0.075 * metre, [0.72, 0.73, 0.72, 0.45], 0.1 * metre);
    shape.bar([x, ground + r + 0.35 * metre, z], [x + 0.55 * metre, top, z], 0.04 * metre, [0.6, 0.61, 0.6, 0.45]);
    shape.bar([x, ground + r, z - 0.13 * metre], [x, ground + r, z + 0.13 * metre], r, [0.022, 0.022, 0.024, 0.9], r, 18);
    shape.bar([x, ground + r, z - 0.14 * metre], [x, ground + r, z + 0.14 * metre], 0.55 * r, [0.6, 0.6, 0.6, 0.4], 0.55 * r, 12);
  }
  return { name: "Gear", pivot: [0, 0, 0], axis: [0, 1, 0], reach: 0, vertices: new Float32Array(shape.data), indices: Uint32Array.from({ length: shape.data.length / 10 }, (_, i) => i) };
}
/** One program draws all aircraft of a scene, and another their jets. */
const paints = new WeakMap<BeamScene, { craft: Program; page: Program; plume: Program; explosion: Explosion }>(),
  painting = new WeakMap<BeamScene, Promise<void>>();
const boom = blastShaders("const float ir = 0.;\nfloat clouded(vec2 p) { return 1.; }\nvec3 shown(vec3 rgb,vec3 at) { return air(rgb,at); }\n");
/** Compile them without holding up the picture: the first time that takes the graphics driver a second or more. */
async function mix(scene: BeamScene) {
  const [craft, page, plume, fire, spark] = [[craftVertex, craftFragment], [craftVertex, pageFragment], [plumeVertex, plumeFragment], boom.fire, boom.spark].map(([v, f]) => scene.link(v, f));
  const ready = await scene.ready({ craft, page, plume, fire, spark });
  paints.set(scene, { craft: ready.craft, page: ready.page, plume: ready.plume, explosion: new Explosion(scene.gl, { fire: ready.fire, spark: ready.spark }) });
}
/** The programs that draw aircraft, what they drop and what blows up. */
export async function palette(scene: BeamScene) {
  if (!painting.has(scene)) painting.set(scene, mix(scene));
  await painting.get(scene);
  return paints.get(scene)!;
}
/** A part of a model on the graphics card. */
export type Piece = Pick<MeshPart, "name" | "pivot" | "axis" | "reach"> & { vao: WebGLVertexArrayObject; count: number; type: number; buffers: WebGLBuffer[] };
export function upload(gl: WebGL2RenderingContext, { name, pivot, axis, reach, vertices, indices }: MeshPart): Piece {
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
  return { name, pivot, axis, reach, vao, buffers, count: indices.length, type: indices instanceof Uint32Array ? gl.UNSIGNED_INT : gl.UNSIGNED_SHORT };
}
export function free(gl: WebGL2RenderingContext, pieces: Piece[]) {
  for (const { vao, buffers } of pieces) {
    gl.deleteVertexArray(vao);
    for (const buffer of buffers) gl.deleteBuffer(buffer);
  }
}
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
  /** From its middle down to its wheels, or to its lowest point where it has none, in the model's own units. */
  low = 0;
  parts: Piece[] = [];
  /** The cockpit of a jet, once someone wanted to sit in it. */
  cabin: Cabin | null = null;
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
    await palette(this.scene);
    if (this.id !== id) return; // another was asked for meanwhile, or it has left
    this.clear();
    const reach = [Infinity, -Infinity, Infinity, -Infinity];
    if (Object.hasOwn(jets, id)) parts.push(undercarriage(parts, jets[id].size));
    let low = 0;
    for (const { name, pivot, vertices } of parts) if (!name.startsWith("Rotor_")) for (let i = 1; i < vertices.length; i += 10) low = Math.min(low, vertices[i] + pivot[1]);
    for (const { pivot, vertices } of parts)
      for (let i = 0; i < vertices.length; i += 10)
        for (const [k, axis] of [0, 2].entries()) {
          const v = vertices[i + axis] + pivot[axis];
          reach[2 * k] = Math.min(reach[2 * k], v);
          reach[2 * k + 1] = Math.max(reach[2 * k + 1], v);
        }
    this.parts = parts.map((part) => upload(gl, part));
    this.span = Math.max(reach[1] - reach[0], reach[3] - reach[2]);
    this.low = -low;
    this.tip = Object.hasOwn(jets, id) ? 1e9 : reach[3]; // a jet has lamps of its own
  }
  clear() {
    free(this.gl, this.parts);
    this.parts = [];
    this.cabin?.clear();
    this.cabin = null;
  }
  /** Take it out of the scene for good. */
  drop() {
    this.id = "";
    this.clear();
    this.scene.actors.splice(this.scene.actors.indexOf(this), 1);
  }
  /** The canopy of a fighter, over the sky and the city behind it. */
  canopy(scene: BeamScene, use: (p: Program) => void) {
    const { gl } = this;
    if (this.ghost || !this.parts.some((part) => part.name === "Glass")) return;
    gl.enable(gl.BLEND);
    gl.blendFuncSeparate(gl.ONE, gl.ONE_MINUS_SRC_ALPHA, gl.ZERO, this.hidden ? gl.ONE : gl.ZERO); // the alpha of an aircraft is 0, but not that of all that its pilot sees
    gl.depthMask(false);
    this.draw(scene, use, false, true);
    gl.depthMask(true);
    gl.disable(gl.BLEND);
  }
  draw(_: BeamScene, use: (p: Program) => void, casting = false, panes = false) {
    const { flight, gl } = this,
      cabin = this.hidden && !flight?.crashed ? this.cabin : null; // one sits in it
    if (!flight || !this.parts.length || flight.burns || (casting ? this.ghost : this.hidden && !flight.crashed && !cabin)) return;
    const { p, size, spin } = flight;
    const { forward, right, up } = flight.axes(),
      k = size / this.span,
      { craft: paint, page } = paints.get(this.scene)!,
      at = paint.at;
    const pose = ({ at }: Program) => {
      gl.uniform3f(at("petals"), -1.016, 0.213, flight.id === "xbat" ? opening(flight) : 0);
      gl.uniform1f(at("metre"), k);
      gl.uniform2fv(at("steer"), flight.steer);
      gl.uniformMatrix3fv(at("body"), false, [...forward, ...up, ...right].map((v) => v * k));
      gl.uniform3fv(at("place"), p);
      gl.uniform3fv(at("off"), p.map((v, i) => v - this.scene.eye[i]));
      gl.uniform1f(at("tip"), this.tip);
      cabin?.lens(at, this.scene.lens);
    };
    use(paint);
    pose(paint);
    gl.uniform1i(at("worn"), Number(!!flight.jet));
    gl.uniform1i(at("ghost"), Number(this.ghost));
    gl.uniform1i(at("glass"), Number(panes));
    // All that belongs to the jet lies before the rest of the picture, in a slice of the depths that holds nothing else.
    if (cabin && !casting) gl.depthRange(0, 0.05);
    cabin?.carve(at);
    const jet = () => {
      gl.uniform1i(at("seat"), cabin ? 2 : 0);
      for (const part of this.parts) {
        if ((part.name === "Glass") !== panes || part.name === (flight.gear ? "Stowed" : "Gear") || (cabin && part.name.startsWith("Hinge_head"))) continue;
        const turns = part.name.startsWith("Rotor_"),
          controls = flight.hands?.controls,
          a = turns ? spin * (part.name.includes("CCW") ? -1 : 1) : controls && part.name.startsWith("Hinge_") ? deflection(part.name, controls) : 0;
        gl.uniform3fv(at("pivot"), part.pivot);
        gl.uniform3fv(at("axis"), part.axis);
        gl.uniform2f(at("turn"), Math.cos(a), Math.sin(a));
        gl.uniform2f(at("iris"), part.reach, part.reach ? opening(flight) : 0);
        gl.uniform1f(at("hot"), part.name.startsWith("Hinge_burner") && flight.fuel ? 0.02 + 0.07 * flight.throttle + 1.4 * burning(flight) : 0);
        gl.bindVertexArray(part.vao);
        gl.drawElements(gl.TRIANGLES, part.count, part.type, 0);
      }
      if (!panes) this.scene.stores?.hang(this, paint);
    };
    const within = () => {
      cabin?.draw(paint, flight, panes);
      if (!cabin || casting) return;
      use(page);
      pose(page);
      cabin.show(page, panes);
      gl.useProgram(paint.program);
    };
    // What is solid goes from the nearest on, which saves painting what it hides, and glass from the furthest.
    for (const step of panes ? [jet, within] : [within, jet]) step();
    gl.depthRange(0, 1);
  }
  /** The canopy, and the jet or two behind it. */
  glow(scene: BeamScene, use: (p: Program) => void, shot: Shot) {
    if (this.flight?.burns) {
      const { p, legs, size, since } = this.flight,
        [x, y, z] = [p[0], p[1], p[2] - legs],
        big = burst(size);
      paints.get(this.scene)?.explosion.draw({ at: [x, y, z], size: big, since }, use);
      scene.heat.push({ from: [x, y, z + 2 * big], to: [x + 4 * big, y + 2 * big, z + 30 * big], wide: 3 * big, power: 0.3 });
      return;
    }
    this.canopy(scene, use);
    const aside = JETS[this.flight?.id ?? ""]?.[4] ?? 0;
    for (const side of aside ? [-aside, aside] : [0]) this.plume(scene, use, shot, side);
  }
  /** One jet, some way to the right of the middle. */
  plume(scene: BeamScene, use: (p: Program) => void, { eye, near = 1 }: Shot, side: number) {
    const { flight, gl } = this,
      jet = flight && JETS[flight.id];
    if (!jet || !this.parts.length || this.hidden || this.ghost || flight.crashed || !flight.fuel) return;
    const { forward, right, up } = flight.axes(),
      { throttle: power, steer } = flight,
      k = flight.size / this.span,
      burn = burning(flight),
      [high, wide] = [jet[2], jet[3]].map((v) => v * k * (1 + opening(flight))),
      size = 2 * Math.sqrt(high * wide),
      long = size * (4 + 11 * power),
      place = flight.p.map((v, i) => v + (forward[i] * jet[0] + up[i] * jet[1] + right[i] * side) * k) as Vec3,
      { plume } = paints.get(this.scene)!,
      { at } = plume;
    // Out to the sides as far as it widens and is pushed.
    const [y, z] = [high, wide].map((v, i) => 1.35 * (v + 0.045 * long) + Math.abs(steer[i]) * long);
    use(plume);
    gl.uniformMatrix3fv(at("body"), false, [...forward, ...up, ...right]);
    gl.uniform3fv(at("place"), place);
    gl.uniform3f(at("low"), -long, -y, -z);
    gl.uniform3f(at("high"), 0.6 * size, y, z);
    gl.uniform2f(at("mouth"), high, wide);
    gl.uniform2fv(at("steer"), steer);
    gl.uniform1i(at("flat_"), Number(high !== wide));
    gl.uniform1f(at("power"), power);
    gl.uniform1f(at("burn"), burn);
    gl.bindVertexArray(null);
    // From inside the box only its far sides show, and what lies before those does not hide it.
    const off = eye.map((v, i) => v - place[i]),
      [ahead, over, aside] = [forward, up, right].map((axis) => axis.reduce((sum, v, i) => sum + v * off[i], 0)),
      within = ahead > -long - near && ahead < size + near && Math.abs(over) < y + near && Math.abs(aside) < z + near;
    gl.enable(gl.CULL_FACE);
    gl.cullFace(within ? gl.FRONT : gl.BACK);
    if (within) gl.disable(gl.DEPTH_TEST);
    gl.enable(gl.BLEND);
    // The picture's alpha says what a pixel shows: leave it.
    gl.blendFuncSeparate(gl.ONE, gl.ONE_MINUS_SRC_ALPHA, gl.ZERO, gl.ONE);
    gl.depthMask(false);
    gl.drawArrays(gl.TRIANGLES, 0, 36);
    gl.depthMask(true);
    gl.disable(gl.BLEND);
    gl.disable(gl.CULL_FACE);
    gl.enable(gl.DEPTH_TEST);
    const to = place.map((v, i) => v + (up[i] * steer[0] + right[i] * steer[1] - forward[i]) * long * 1.4) as Vec3;
    scene.heat.push({ from: place, to, wide: Math.max(high, wide), power: 0.3 + 0.7 * power });
  }
}
