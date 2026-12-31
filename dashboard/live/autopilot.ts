// Kestrel's hands. It flies an aircraft of KestrelBeam or Ukraine Sim by its sticks, as a person would: to a place, round it, and down
// on a runway or a flat spot. Metres east, north and up; seconds; radians clockwise from north.
import type { Input } from "./beam-flight.ts";
import type { Vec3 } from "./beam-model.ts";

/** What it flies. KestrelBeam's Flight is one, and pilot.ts makes one of Ukraine Sim's. */
export interface Craft {
  readonly p: Vec3;
  readonly v: Vec3;
  readonly yaw: number;
  readonly speed: number;
  readonly hovers: boolean;
  readonly landed: boolean;
  readonly crashed: boolean;
  /** Its fastest and, for a wing, its slowest speed and how far that opens the throttle, m/s and 0 to 1. */
  readonly top: number;
  readonly slow: number;
  readonly throttle: number;
  /** Metres from its middle down to what it lands on. */
  readonly legs: number;
  /** What is left in the tank or battery, 0 to 1, and how many seconds all of it would last. */
  readonly fuel: number;
  readonly lasts: number;
  /** How far it leans at most, radians, and how fast it rolls there, radians a second. */
  readonly lean: number;
  readonly rate: number;
  /** The steepest bank that its wings carry it in now. */
  steepest(): number;
  /** How high it can fly, metres. */
  readonly ceiling: number;
  /** The highest thing over a point. */
  surface(x: number, y: number): number;
}
export interface Place {
  x: number;
  y: number;
  name: string;
}
/** A place on a round trip, and how many metres before it what hovers stops to look at it. */
export type Sight = Place & { short: number };
/** Somewhere to land: runways by their two ends, or for what hovers just a place. */
export interface Field extends Place {
  runways: [x: number, y: number, x: number, y: number][];
}
/** The ground of the map, and how far its edges lie from the middle. */
export interface Land {
  half: readonly number[];
  ground(x: number, y: number): number;
  /** Where nothing may land: water, or trees. */
  bad(x: number, y: number): boolean;
}
type Task =
  /** Go there, `short` metres before it, and stay: what hovers stands still, a wing circles. */
  | ({ do: "go"; short: number; there: boolean } & Place)
  | ({ do: "descend"; down: boolean } & Place)
  | ({ do: "runway"; way: Approach; final: boolean; tries: number } & Place)
  | { do: "cruise"; yaw: number };
interface Approach extends Place {
  /** Where the wheels should touch: x and y, and the height there. */
  z: number;
  yaw: number;
  /** Metres from the touchdown back to where the final descent begins, and its slope. */
  out: number;
  slope: number;
}

const G = 9.81,
  NONE: Input = { forward: 0, right: 0, turn: 0, lift: 0 };
const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));
export const wrap = (a: number) => Math.atan2(Math.sin(a), Math.cos(a));
/** Metres from one place to another, and the way there. */
export const leg = (x: number, y: number, to: { x: number; y: number }) => ({ far: Math.hypot(to.x - x, to.y - y), way: Math.atan2(to.x - x, to.y - y) });

export class Autopilot {
  declare craft: Craft;
  declare land: Land;
  declare fields: Field[];
  /** How fast it can go sideways, up and down where it hovers, m/s. */
  declare reach: { side: number; rise: number; sink: number };
  declare say: (text: string) => void;
  task: Task | null = null;
  /** Metres that it keeps above whatever lies ahead, and the share of its speed that it uses. */
  up = 0;
  pace = 0;
  /** The sights that it flies round, one after another, and the seconds that it has been at this one. */
  private tour: Sight[] = [];
  private stayed = 0;
  /** Land at the nearest field with this share of the battery left. */
  reserve: number | null = null;
  /** The highest thing ahead, and metres to the first that is in the way. */
  private high = -Infinity;
  private wall = Infinity;
  private looked = 0;

  constructor(craft: Craft, land: Land, fields: Field[], reach: Autopilot["reach"], say: (text: string) => void) {
    Object.assign(this, { craft, land, fields, reach, say });
    this.usual();
  }
  /** The height and pace it takes unless told otherwise. */
  usual() {
    const { hovers, slow } = this.craft;
    this.up = hovers ? 40 : slow > 40 ? 300 : 120;
    this.pace = hovers ? 0.9 : 0.7;
  }
  private begin(task: Task) {
    this.task = task;
    this.tour = [];
    this.looked = 0;
  }

  go(place: Place, short = 0) {
    this.begin({ do: "go", ...place, short, there: false });
  }
  /** Fly from sight to sight, round and round, until it is told otherwise. */
  roam(tour: Sight[]) {
    this.go(tour[0], tour[0].short);
    this.tour = tour;
  }
  /** The sights still to come, or none while it does not roam. */
  get roaming(): readonly Sight[] {
    return this.tour;
  }
  /** On to the next sight, after a look at this one. */
  private onward(dt: number, task: Task) {
    if (!this.tour.length || task.do !== "go" || !task.there) return void (this.stayed = 0);
    if ((this.stayed += dt) < (this.craft.hovers ? 6 : 15)) return;
    this.stayed = 0;
    const [seen, ...rest] = this.tour;
    this.roam([...rest, seen]);
  }
  cruise(yaw = this.craft.yaw) {
    this.begin({ do: "cruise", yaw });
  }
  /** Stay about here. */
  stay() {
    const [x, y] = this.craft.p;
    this.go({ x, y, name: "this spot" });
  }
  /** Give the sticks back. */
  release() {
    this.task = this.reserve = null;
  }

  /** Come down at a place, beside what stands there unless the `roof` is asked for. What cannot hover needs a field with a runway.
   *  Says why not, or "". */
  descend(place: Place | Field, roof = false) {
    if (!this.craft.hovers) {
      const way = "runways" in place ? this.approach(place) : null;
      if (!way) return `${this.craft.slow > 40 ? "A jet" : "This aircraft"} needs a runway that is long and clear enough. Pick one of the airfields.`;
      this.begin({ do: "runway", ...place, way, final: false, tries: 0 });
      return "";
    }
    const spot = this.dry(place, roof);
    if (!spot) return "There is no dry and level ground around there.";
    this.begin({ do: "descend", ...spot, name: place.name, down: false });
    return "";
  }
  /** The field that is soonest reached, with the seconds to stand on it. */
  nearest(): { field: Field; seconds: number } | null {
    const all = this.fields.flatMap((field) => {
      const seconds = this.time(field);
      return seconds < Infinity ? [{ field, seconds }] : [];
    });
    return all.sort((a, b) => a.seconds - b.seconds)[0] ?? null;
  }
  /** Seconds until it could stand on a field, or Infinity where it cannot land. */
  time(field: Field) {
    const { p: [x, y], hovers, top, slow } = this.craft,
      cruise = hovers ? this.pace * top : slow + this.pace * (top - slow);
    if (hovers) return leg(x, y, field).far / cruise + (this.up / this.reach.sink) * 1.5 + 25;
    const way = this.approach(field);
    if (!way) return Infinity;
    const gate = this.gate(way);
    return leg(x, y, gate).far / cruise + leg(gate.x, gate.y, way).far / this.landing() + 40;
  }

  /** The nearest dry and level ground to a place, clear of buildings, or null within a few kilometres. */
  private dry({ x, y }: Place, roof: boolean) {
    const { land } = this,
      level = (u: number, v: number) => Math.hypot(land.ground(u + 4, v) - land.ground(u - 4, v), land.ground(u, v + 4) - land.ground(u, v - 4)) < 0.5;
    for (let r = 0; r < 4000; r += r < 200 ? 10 : 60)
      for (let k = 0, n = r ? 12 : 1; k < n; k++) {
        const [u, v] = [x + r * Math.sin((k / n) * 2 * Math.PI), y + r * Math.cos((k / n) * 2 * Math.PI)];
        if (this.inside(u, v, 120) && !land.bad(u, v) && level(u, v) && ((!r && roof) || [[0, 0], [5, 0], [-5, 0], [0, 5], [0, -5]].every(([a, b]) => this.craft.surface(u + a, v + b) < land.ground(u + a, v + b) + 0.5))) return { x: u, y: v };
      }
    return null;
  }
  private inside = (x: number, y: number, room: number) => Math.abs(x) < this.land.half[0] - room && Math.abs(y) < this.land.half[1] - room;

  /** The speed of its approach, and the width of its turns there. */
  private landing = () => 1.15 * this.craft.slow;
  private wide = () => {
    const bank = Math.min(0.52, this.craft.lean);
    return this.landing() ** 2 / (G * Math.tan(bank)) + (this.landing() * bank) / this.craft.rate;
  };
  /** Where it lines up for the runway: far enough out to come round from any side. */
  private gate = ({ x, y, yaw, out }: Approach) => ({ x: x - Math.sin(yaw) * (out + 2 * this.wide()), y: y - Math.cos(yaw) * (out + 2 * this.wide()) });
  /** The best way down to one of a field's runways: free of hills and towers, and then the shortest. */
  private approach(field: Field): Approach | null {
    const { craft } = this,
      wide = this.wide(),
      ways: (Approach & { cost: number })[] = [];
    for (const [ax, ay, bx, by] of field.runways)
      for (const [x0, y0, x1, y1] of [[ax, ay, bx, by], [bx, by, ax, ay]]) {
        const { far: long, way: yaw } = leg(x0, y0, { x: x1, y: y1 }),
          out = Math.max(5 * wide, 900);
        if (long < 300 + craft.slow ** 2 / 5) continue;
        const [s, c] = [Math.sin(yaw), Math.cos(yaw)],
          into = Math.min(300, 0.12 * long),
          [x, y] = [x0 + s * into, y0 + c * into],
          z = this.land.ground(x, y);
        const slope = [0.075, 0.1, 0.13].find((slope) => {
          for (let d = 150; d < out; d += 30) if (craft.surface(x - s * d, y - c * d) > z + d * slope - 8) return false;
          return true;
        });
        if (!slope) continue;
        const way = { name: field.name, x, y, z, yaw, out, slope },
          gate = this.gate(way);
        // The simulator turns an aircraft back at the edge of the map.
        if (!this.inside(gate.x, gate.y, 1.5 * wide + 200) || !this.inside(x1, y1, 100)) continue;
        ways.push({ ...way, cost: leg(craft.p[0], craft.p[1], gate).far });
      }
    return ways.sort((a, b) => a.cost - b.cost)[0] ?? null;
  }

  /** What it is doing, for a person. */
  get doing() {
    const { task, craft } = this,
      reserve = this.reserve === null ? "" : `landing with ${Math.round(100 * this.reserve)}% left`;
    if (!task) return reserve && `You fly, ${reserve}`;
    if (task.do === "cruise") return `Holding course${reserve && `, ${reserve}`}`;
    const { far } = leg(craft.p[0], craft.p[1], task),
      away = far < 950 ? `${Math.round(far / 10) * 10} m` : `${(far / 1000).toFixed(1)} km`;
    if (task.do === "go") return `${this.tour.length ? "Cruising around. " : ""}${task.there ? (craft.hovers ? "Holding at" : "Circling") : "Flying to"} ${task.name}${task.there ? "" : `, ${away}`}${reserve && `, ${reserve}`}`;
    return craft.landed ? `Landed at ${task.name}` : `Landing at ${task.name}, ${away}`;
  }

  /** The sticks for the next `dt` seconds, or null while the pilot flies. */
  input(dt: number): Input | null {
    const { craft } = this;
    if (craft.crashed) this.release();
    else if ((this.looked -= dt) <= 0) {
      this.looked = 1;
      this.look();
      this.save();
    }
    if (this.task) this.onward(dt, this.task);
    const { task } = this;
    if (!task) return null;
    if (task.do === "runway") return this.touch(task);
    if (task.do === "descend") return this.settle(task);
    if (craft.landed) return craft.hovers ? { ...NONE, lift: 1 } : { ...NONE, forward: 1, lift: craft.speed > craft.slow ? 1 : 0 };
    if (task.do === "cruise") return craft.hovers ? this.move(Math.sin(task.yaw), Math.cos(task.yaw), craft.top * this.pace, task.yaw) : this.bank(task.yaw, this.pace, this.level());
    return craft.hovers ? this.hover(task) : this.circle(task);
  }

  /** Turn for the nearest field once the battery is needed to get there. */
  private save() {
    const { craft, reserve, task } = this;
    if (reserve === null || task?.do === "runway" || task?.do === "descend" || craft.landed) return;
    const next = this.nearest();
    if (!next || craft.fuel - next.seconds / craft.lasts > reserve) return;
    this.reserve = null;
    const why = this.descend(next.field);
    this.say(why || `${Math.round(100 * craft.fuel)}% left. Landing at ${next.field.name} now, to have about ${Math.max(0, Math.round(100 * (craft.fuel - next.seconds / craft.lasts)))}% on the ground.`);
  }

  /** See what lies ahead. */
  private look() {
    const { craft, task } = this,
      [x, y, z] = craft.p,
      going = craft.speed > 3 ? Math.atan2(craft.v[0], craft.v[1]) : task && "x" in task ? leg(x, y, task).way : craft.yaw,
      [s, c] = [Math.sin(going), Math.cos(going)],
      far = craft.hovers ? 60 + 8 * craft.speed : 12 * craft.speed,
      step = Math.max(12, far / 120);
    this.high = craft.surface(x, y);
    this.wall = Infinity;
    for (let d = step; d < far; d += step)
      for (const aside of [-12, 0, 12]) {
        const top = craft.surface(x + s * d + c * aside, y + c * d - s * aside);
        if (top > this.high) this.high = top;
        if (top > z - 8 && d < this.wall) this.wall = d;
      }
  }
  /** Metres to climb to where it wants to be above what lies ahead. */
  private level = () => this.high + this.up - this.craft.p[2];

  // --- what hovers

  /** The sticks for a speed towards the east and north shares of a way, looking along `face`. */
  private move(east: number, north: number, speed: number, face: number, climb = this.level()): Input {
    const { craft, reach } = this,
      off = wrap(face - craft.yaw),
      [s, c] = [Math.sin(craft.yaw), Math.cos(craft.yaw)];
    // Slow before a wall until it is over it.
    speed = Math.min(speed, Math.sqrt(4 * Math.max(0, this.wall - 25)));
    return {
      forward: clamp((speed * (east * s + north * c)) / craft.top, -1, 1),
      right: clamp((speed * (east * c - north * s)) / reach.side, -1, 1),
      turn: clamp(off * 1.5, -1, 1),
      lift: clamp((climb * 0.5) / (climb > 0 ? reach.rise : reach.sink), -1, 1),
    };
  }
  private hover(task: Task & { do: "go" }): Input {
    const { craft } = this,
      { far, way } = leg(craft.p[0], craft.p[1], task),
      left = far - task.short;
    if (!task.there && left < 8 && craft.speed < 3) {
      task.there = true;
      this.say(this.tour.length ? `This is ${task.name}.` : `Here we are: ${task.name}.`);
    }
    // Look at the place while it stands before it, and otherwise the way it came.
    const face = far > 15 ? way : craft.yaw,
      turned = far > 60 ? clamp(Math.cos(wrap(way - craft.yaw)), 0.05, 1) : 1,
      speed = turned * Math.min(craft.top * this.pace, 0.35 * Math.abs(left), Math.sqrt(3 * Math.abs(left))) * Math.sign(left);
    // Before a building it comes down to look at it from just over its roof.
    const near = task.short && left < 30 ? craft.surface(task.x, task.y) + 12 - craft.p[2] : this.level();
    if (task.short && left < 30) this.wall = Infinity;
    return this.move(Math.sin(way), Math.cos(way), speed, face, near);
  }
  private settle(task: Task & { do: "descend" }): Input {
    const { craft, reach } = this,
      { far, way } = leg(craft.p[0], craft.p[1], task);
    if (craft.landed) {
      if (far < 15) {
        this.release();
        this.say(`Landed at ${task.name}.`);
        return NONE;
      }
      return { ...NONE, lift: 1 };
    }
    if (far < 2.5 && craft.speed < 1.5) task.down = true;
    if (far > 12) task.down = false;
    const height = craft.p[2] - craft.legs - craft.surface(task.x, task.y),
      turned = far > 60 ? clamp(Math.cos(wrap(way - craft.yaw)), 0.05, 1) : 1;
    if (task.down) this.wall = Infinity;
    const hands = this.move(Math.sin(way), Math.cos(way), turned * Math.min(craft.top * this.pace, 0.35 * far, Math.sqrt(3 * far)), far > 15 ? way : craft.yaw);
    // Over the last metres the simulator slows it down, and a large rotor's cushion of air has to be pushed through.
    return task.down ? { ...hands, lift: height < 3 ? -1 : -clamp((0.7 + 0.3 * height) / reach.sink, 0, 1) } : hands;
  }

  // --- what flies on wings

  /** Bank towards a heading, with this share of the throttle, and climb by some metres or at a slope. */
  private bank(yaw: number, throttle: number, climb: number, slope?: number): Input {
    const { craft } = this,
      most = craft.steepest(),
      steep = Math.min(most, 0.8);
    return {
      forward: clamp((throttle - craft.throttle) * 8, -1, 1),
      right: (clamp(wrap(yaw - craft.yaw) * 1.8, -1, 1) * steep) / most,
      turn: 0,
      // Its nose goes up or down by at most 0.55.
      lift: clamp((slope ?? Math.atan(climb / (5 * craft.speed))) / 0.55, -0.5, 0.9),
    };
  }
  /** Fly to a place and round it: far off this leads straight there. */
  private round(x: number, y: number, wide: number) {
    const { far, way } = leg(this.craft.p[0], this.craft.p[1], { x, y });
    return { far, yaw: way - Math.PI / 2 + clamp(((far - wide) / wide) * 1.6, -1, Math.PI / 2) };
  }
  private circle(task: Task & { do: "go" }): Input {
    const { craft } = this,
      slowly = 1.7 * craft.slow,
      wide = Math.max(150, (1.3 * Math.max(craft.speed, slowly) ** 2) / (G * Math.tan(Math.min(0.7, craft.steepest())))),
      { far, yaw } = this.round(task.x, task.y, wide);
    if (!task.there && far < 1.3 * wide) {
      task.there = true;
      this.say(this.tour.length ? `This is ${task.name}.` : `Here we are: ${task.name}. I am circling it.`);
    }
    return this.bank(yaw, far > 5 * wide ? this.pace : Math.min((slowly - craft.slow) / (craft.top - craft.slow), this.pace), this.level());
  }
  /** Down to a runway: to the gate, then along its line, and round again if that goes wrong. */
  private touch(task: Task & { do: "runway" }): Input {
    const { craft } = this,
      { way } = task,
      [s, c] = [Math.sin(way.yaw), Math.cos(way.yaw)],
      [dx, dy] = [craft.p[0] - way.x, craft.p[1] - way.y],
      left = -(dx * s + dy * c), // metres still to go, and how far to the right of the line it is
      aside = dx * c - dy * s,
      off = wrap(way.yaw - craft.yaw),
      wide = this.wide(),
      share = clamp((this.landing() - craft.slow) / (craft.top - craft.slow), 0, 1);
    if (craft.landed) {
      if (craft.speed > 0.5) return { ...NONE, forward: -1, right: clamp((off - clamp(aside / 60, -0.3, 0.3)) * 3, -1, 1) };
      this.release();
      this.say(`Landed at ${task.name}.`);
      return NONE;
    }
    const line = way.yaw - clamp(Math.atan(aside / (1.2 * wide + 60)) * 1.3, -1.4, 1.4),
      path = way.z + craft.legs + left * way.slope - craft.p[2]; // metres to climb to the path down
    if (!task.final) {
      const gate = this.gate(way),
        { far, way: yaw } = leg(craft.p[0], craft.p[1], gate);
      task.final = far < Math.max(1.2 * wide, 150) || (Math.abs(aside) < 0.4 * wide && Math.abs(off) < 0.5 && left > 0.8 * way.out && left < 1.5 * way.out);
      // It must also slow down where its turns are too wide to come round to the gate.
      const near = far < Math.max(6 * wide + 500, (2.5 * craft.speed ** 2) / (G * Math.tan(Math.min(0.8, craft.steepest()))));
      return this.bank(yaw, near ? share : this.pace, near ? Math.max(way.z + way.out * way.slope - craft.p[2], this.high + 40 - craft.p[2]) : this.level());
    }
    if (left < 0.3 * way.out && left > 0 && (Math.abs(aside) > 30 || Math.abs(off) > 0.35) && task.tries < 4) {
      task.tries++;
      task.final = false;
    }
    if (left > way.out) return this.bank(line, share, way.z + way.out * way.slope - craft.p[2]);
    const low = craft.p[2] - craft.legs - way.z < 12,
      hands = this.bank(line, left > 0.4 * way.out ? share : 0, 0, clamp(path / (4 * craft.speed), -0.12, 0.12) - Math.atan(way.slope));
    // Close to the ground it must not climb away again: the simulator rounds the last metres out.
    return low ? { ...hands, lift: Math.min(hands.lift, -0.12) } : hands;
  }
}
