// The oil tankers of Hormuz Sim. They sail in and out through the strait by the clock, so that everyone on a server sees them in the same
// places, and whoever hits one sends up the price of oil (worker/beam.ts keeps it). tools/beam_landmarks/hormuz.py makes their models.
import { palette } from "./beam-flight.ts";
import type { Vec3 } from "./beam-model.ts";
import type { Actor, BeamScene, Program, Shot } from "./beam-scene.ts";
import type { Explosion } from "./explosion.ts";
import { landmarkMesh, readLandmarks } from "./landmarks.ts";

type Place = [lat: number, lon: number];
/** The lanes: into the Gulf, out of it, out from Jebel Ali, south from Fujairah, and out of and into Bandar Abbas. Each with its tankers. */
export const LANES: { by: Place[]; ships: number }[] = [
  { ships: 26, by: [[24.72, 57.3], [25.35, 57.1], [25.95, 57.02], [26.3, 56.9], [26.53, 56.72], [26.625, 56.5], [26.58, 56.33], [26.47, 56.12], [26.33, 55.85], [26.13, 55.45], [26.07, 55.05], [26.02, 54.45]] },
  { ships: 26, by: [[25.7, 54.45], [25.72, 55.05], [25.95, 55.5], [26.2, 55.84], [26.37, 56.1], [26.49, 56.33], [26.56, 56.49], [26.5, 56.66], [26.25, 56.8], [25.9, 56.86], [25.35, 56.9], [24.72, 57.05]] },
  { ships: 12, by: [[25.13, 54.92], [25.32, 55.06], [25.45, 55.2], [25.68, 55.45], [25.96, 55.68], [26.17, 55.9], [26.33, 56.13], [26.44, 56.3], [26.535, 56.5], [26.47, 56.64], [26.24, 56.74], [25.88, 56.79], [25.35, 56.83], [24.72, 56.95]] },
  { ships: 3, by: [[25.32, 56.72], [25.05, 56.78], [24.72, 56.88]] },
  { ships: 6, by: [[27.035, 56.12], [27, 56.33], [26.95, 56.47], [26.85, 56.62], [26.62, 56.84], [26.35, 57.02], [25.95, 57.14], [25.35, 57.22], [24.72, 57.42]] },
  { ships: 6, by: [[24.72, 57.36], [25.35, 57.16], [25.95, 57.08], [26.33, 56.96], [26.6, 56.78], [26.84, 56.58], [26.955, 56.46], [27.012, 56.335], [27.045, 56.12]] },
];
/** Those at anchor off Fujairah, Dubai and Bandar Abbas, and how they lie, in degrees from north. */
export const ANCHORED: [...Place, heading: number][] = [
  [25.25, 56.52, 60], [25.23, 56.56, 55], [25.27, 56.6, 62], [25.19, 56.58, 59], [25.15, 56.47, 54], [25.16, 56.54, 61], [25.32, 56.62, 56], [25.22, 56.64, 63], [25.1, 56.6, 60],
  [25.38, 55.24, 320], [25.4, 55.31, 322], [25.15, 54.89, 325], [27, 56.07, 35],
];
/** The server takes no other numbers; a test compares them. */
export const TANKERS = LANES.reduce((sum, { ships }) => sum + ships, ANCHORED.length);
/** m/s, about 17 knots; metres from bow to stern and across; the height of the deck, and of the bridge, which stands near the stern. */
const PACE = 9,
  LONG = 318,
  WIDE = 58,
  DECK = 13,
  BRIDGE = 31;
/** ms after a hit until the wreck is gone from sight, and until another tanker sails in its place, as on the server. */
const SINKS = 80_000;
export const RETURNS = 300_000;
/** What goes off when one is hit: how far along the hull, how many seconds after the first, how large, and for how many seconds. */
const BLASTS = [
  { along: 0, after: 0, size: 7.5, life: 130 },
  { along: -0.33, after: 0.8, size: 4.6, life: 24 },
  { along: 0.34, after: 1.9, size: 5.2, life: 30 },
];
/** So large a fire moves more slowly than that of a truck, by this. */
const SLOW = 2.1;
/** Metres from the eye within which the tankers show, and their wakes and small parts. */
const SEEN = 45_000,
  CLOSE = 5_000;

export type How = "missile" | "bomb" | "drone" | "jet";
export interface Ship {
  id: number;
  p: Vec3;
  /** Clockwise from north, radians. */
  yaw: number;
  sails: boolean;
}
interface Mesh {
  vao: WebGLVertexArrayObject;
  levels: number[];
}
/** Repeatable randomness from 0 to 1 for a ship. */
const chance = (id: number) => {
  const s = Math.sin(id * 127.1 + 11.7) * 43758.5453;
  return s - Math.floor(s);
};

/** Where each tanker is, `seconds` after 1970. `place` turns degrees into metres on the map. */
export function voyage(place: (lat: number, lon: number) => [number, number]) {
  let first = 0;
  const lanes = LANES.map(({ by, ships }) => {
    const points = by.map((at) => place(...at)),
      ends = [0];
    for (let i = 1; i < points.length; i++) ends.push(ends[i - 1] + Math.hypot(points[i][0] - points[i - 1][0], points[i][1] - points[i - 1][1]));
    return { points, ends, ships, first: (first += ships) - ships };
  });
  const moored = ANCHORED.map(([lat, lon, heading], i): Ship => ({ id: first + i, p: [...place(lat, lon), 0], yaw: (heading * Math.PI) / 180, sails: false }));
  return (id: number, seconds: number): Ship => {
    const lane = lanes.find((l) => id < l.first + l.ships);
    if (!lane) return moored[id - first];
    const { points, ends, ships } = lane,
      long = ends.at(-1)!,
      at = ((((id - lane.first + 0.6 * chance(id)) / ships) * long + PACE * seconds) % long + long) % long,
      k = Math.max(1, ends.findIndex((end) => end > at)),
      [a, b] = [points[k - 1], points[k]],
      share = (at - ends[k - 1]) / (ends[k] - ends[k - 1]),
      yaw = Math.atan2(b[0] - a[0], b[1] - a[1]);
    // It begins to turn a little before each corner, and ends a little after.
    const next = k + 1 < points.length ? points[k + 1] : null,
      last = k > 1 ? points[k - 2] : null,
      [to, from] = [ends[k] - at, at - ends[k - 1]],
      swing = (other: number) => Math.atan2(Math.sin(other - yaw), Math.cos(other - yaw)) / 2;
    let lean = 0;
    if (next && to < 900) lean = swing(Math.atan2(next[0] - b[0], next[1] - b[1])) * (1 - to / 900);
    else if (last && from < 900) lean = swing(Math.atan2(a[0] - last[0], a[1] - last[1])) * (1 - from / 900);
    return { id, p: [a[0] + (b[0] - a[0]) * share, a[1] + (b[1] - a[1]) * share, 0], yaw: yaw + lean, sails: true };
  };
}
/** How high a tanker stands over a point, or 0 beside it. */
export function deck({ p, yaw }: Ship, x: number, y: number) {
  const [e, n] = [x - p[0], y - p[1]];
  if (Math.abs(e) > LONG || Math.abs(n) > LONG) return 0;
  const along = e * Math.sin(yaw) + n * Math.cos(yaw),
    across = Math.abs(e * Math.cos(yaw) - n * Math.sin(yaw)),
    a = LONG / 2;
  // She narrows over the last quarter to the bow.
  if (Math.abs(along) > a || across > (WIDE / 2) * Math.min(1, (a - along) / (0.45 * a) + 0.05)) return 0;
  return along > -0.93 * a && along < -0.67 * a ? BRIDGE : DECK;
}

export class Tankers implements Actor {
  declare scene: BeamScene;
  ships: Ship[] = [];
  /** When each wreck was hit, by the page's clock in ms, and where it lay then. */
  wrecks = new Map<number, { since: number; ship: Ship }>();
  now = 0;
  private declare sail: ReturnType<typeof voyage>;
  meshes: Mesh[] = [];
  private explosion?: Explosion;
  /** Hears of each explosion, metres away. */
  declare heard: (metres: number) => void;

  constructor(scene: BeamScene, heard: Tankers["heard"]) {
    Object.assign(this, { scene, heard, sail: voyage((lat, lon) => scene.area.place(lat, lon)) });
    this.move(performance.now());
    scene.actors.push(this);
  }
  async load() {
    const { scene } = this,
      reply = await fetch(scene.area.path + "fleet.bin");
    if (!reply.ok) throw new Error("The tankers did not load");
    const { materials, models } = await readLandmarks(await reply.arrayBuffer());
    this.explosion = (await palette(scene)).explosion;
    this.meshes = models.map((model) => {
      const { marks, vertices, indices } = landmarkMesh({ materials, models: [model] });
      return { vao: scene.nearby.mesh(vertices, indices).vao, levels: marks[0].levels };
    });
  }
  /** The missile that hangs below jets, drawn by beam-missiles.ts. */
  get missile() {
    return this.meshes[4];
  }

  /** Sail on to a time of the page's clock, ms. */
  move(now: number) {
    this.now = now;
    const seconds = (performance.timeOrigin + now) / 1000;
    for (const [id, { since }] of this.wrecks) if (now - since > RETURNS) this.wrecks.delete(id);
    this.ships = Array.from({ length: TANKERS }, (_, id) => this.sail(id, seconds)).filter(({ id }) => !this.wrecks.has(id));
  }
  ship(id: number | null | undefined) {
    return this.ships.find((ship) => ship.id === id) ?? null;
  }
  /** The tanker at a point, if one still floats there. */
  at(x: number, y: number, z = 0) {
    return this.ships.find((ship) => deck(ship, x, y) > z - 4) ?? null;
  }
  /** What one can fly into there: [base, top]. */
  over(x: number, y: number): [number, number][] {
    for (const ship of this.ships) {
      const high = deck(ship, x, y);
      if (high) return [[-5, high]];
    }
    return [];
  }
  /** One blows up, now or some time ago. False if she has gone down already. */
  sink(id: number, since: number) {
    if (this.wrecks.has(id) || !(id >= 0 && id < TANKERS) || this.now - since > RETURNS) return false;
    const ship = this.sail(id, (performance.timeOrigin + since) / 1000);
    this.wrecks.set(id, { since, ship });
    this.ships = this.ships.filter((other) => other.id !== id);
    if (this.now - since < 1000) this.heard(Math.hypot(...ship.p.map((v, i) => v - this.scene.eye[i])));
    return true;
  }
  /** Whether anything moves that is near enough to see. */
  get busy() {
    const [x, y, z] = this.scene.eye;
    return [...this.wrecks.values()].some(({ since }) => this.now - since < 130_000) || (z < 6000 && this.ships.some(({ p, sails }) => sails && Math.hypot(p[0] - x, p[1] - y) < 9000));
  }

  /** Where the axes of a ship point that heels over and goes down by the stern, in columns, and how deep she lies. */
  private wreck(age: number, yaw: number) {
    const s = Math.max(0, Math.min(1, (age - 6) / 60)),
      heel = 0.42 * s * s * (3 - 2 * s),
      trim = 0.2 * s * s;
    const ahead = [Math.sin(yaw), Math.cos(yaw)],
      side = [-ahead[1], ahead[0]],
      [ct, st, ch, sh] = [Math.cos(trim), Math.sin(trim), Math.cos(heel), Math.sin(heel)];
    return {
      pose: [ahead[0] * ct, ahead[1] * ct, st, side[0] * ch + ahead[0] * st * sh, side[1] * ch + ahead[1] * st * sh, -ct * sh, side[0] * sh - ahead[0] * st * ch, side[1] * sh - ahead[1] * st * ch, ct * ch],
      z: -58 * Math.max(0, (age - 14) / 66) ** 1.5,
    };
  }
  draw({ gl, programs, eye }: BeamScene, use: (p: Program) => void, casting = false) {
    if (!this.meshes.length) return;
    const { marks } = programs,
      near = casting ? 2500 : SEEN;
    use(marks);
    gl.uniform1i(marks.at("materials"), 10);
    gl.vertexAttrib1f(5, 1);
    const show = ({ vao, levels }: Mesh, [x, y, z]: number[], turn: number, level: number) => {
      gl.vertexAttrib4f(4, x, y, z, turn);
      gl.bindVertexArray(vao);
      gl.drawElements(gl.TRIANGLES, levels[level], gl.UNSIGNED_INT, 0);
    };
    const detail = (away: number) => (away < 900 ? 3 : away < CLOSE ? 2 : 1);
    for (const { id, p, yaw, sails } of this.ships) {
      const away = Math.hypot(p[0] - eye[0], p[1] - eye[1], eye[2]);
      if (away > near) continue;
      show(this.meshes[id % 3], p, Math.PI / 2 - yaw, detail(away));
      if (sails && !casting && away < 4 * CLOSE) show(this.meshes[3], [p[0] - (LONG / 2) * Math.sin(yaw), p[1] - (LONG / 2) * Math.cos(yaw), 0], Math.PI / 2 - yaw, 1);
    }
    gl.uniform1i(marks.at("posed"), 1);
    for (const { since, ship } of this.wrecks.values()) {
      const age = (this.now - since) / 1000,
        away = Math.hypot(ship.p[0] - eye[0], ship.p[1] - eye[1], eye[2]);
      if (away > near || age > SINKS / 1000) continue;
      const { pose, z } = this.wreck(age, ship.yaw);
      gl.uniformMatrix3fv(marks.at("pose"), false, pose);
      show(this.meshes[ship.id % 3], [ship.p[0], ship.p[1], z], 0, detail(away));
    }
    gl.uniform1i(marks.at("posed"), 0);
    gl.bindVertexArray(null);
  }
  glow({ gl, heat }: BeamScene, use: (p: Program) => void, { eye }: Shot) {
    const { explosion } = this;
    if (!explosion) return;
    const lit = [...this.wrecks.values()].flatMap(({ since, ship: { p, yaw } }) =>
      BLASTS.map(({ along, after, size, life }) => {
        const at = [p[0] + along * LONG * Math.sin(yaw), p[1] + along * LONG * Math.cos(yaw), 3];
        return { at, size, life, since: (this.now - since) / 1000 - after, away: Math.hypot(...at.map((v, i) => v - eye[i])) };
      }))
      .filter(({ since, life, away }) => since >= 0 && since < life && away < 60_000)
      .sort((a, b) => a.since / a.life - b.since / b.life)
      .slice(0, 6)
      .sort((a, b) => b.away - a.away);
    for (const { away, ...blast } of lit) {
      explosion.draw({ ...blast, since: blast.since / SLOW, life: blast.life / SLOW, wet: true }, use);
      const [x, y, z] = blast.at, { size, since, life } = blast;
      if (away < 6000) heat.push({ from: [x, y, z + 2 * size], to: [x + 4 * size, y + 2 * size, z + 30 * size], wide: 3 * size, power: 0.4 * (1 - since / life) });
    }
    if (lit.length) gl.bindVertexArray(null);
  }
}
