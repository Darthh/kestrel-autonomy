// What the page of KestrelNav knows of its flight: the place, the route, and the engine that flies it (src/nav_flight.cpp in kestrel_live.wasm).
// The engine counts metres north and east of the launch point and up from the ground there. The page counts x east and y north from
// the middle of KestrelBeam's San Diego area, and z above NAVD 88, as the photos and buildings do.
import type { Area } from "./beam-area.ts";
import { TILE } from "./beam-area.ts";
import type { Footprint, Vec3 } from "./beam-model.ts";

export const AREA = "san-diego";
/** Where it takes off, on the bay side of Point Loma. */
export const HOME = { x: 2250, y: -10450 };
/** The corners of the ground that is drawn, and that its map shows: three by two of the area's photos of 4 km. */
export const GROUND = { west: 0, east: 12000, south: -14500, north: -6500 };
/** Metres across the square that the engine takes, and the samples on a side: a photo, water and heights. */
export const SPAN = 16000,
  PHOTO = 4096,
  WATER = 800,
  HEIGHTS = 321;

/** The route: x, y, metres above the launch point, and what is there. */
export const ROUTE: [x: number, y: number, up: number, name: string][] = [
  [1280, -10560, 230, "Point Loma ridge"],
  [1020, -11250, 220, "Pacific slope"],
  [1820, -11480, 210, "Back over the ridge"],
  [3660, -10880, 165, "North Island, west ramp"],
  [4930, -10280, 165, "North Island, helicopter ramp"],
  [5270, -9800, 165, "North Island, tiltrotor ramp"],
  [5330, -9320, 165, "North Island, north ramp"],
  [8060, -9020, 90, "The bay front"],
  [8900, -8800, 70, "Downtown"],
  [9480, -9270, 75, "Between the towers"],
  [9300, -9110, 75, "Back to the bay"],
  [8520, -9130, 75, "Along the bay front"],
  [8157, -9294, 60, "Tuna Harbor"],
];

/** What can be switched, and what each is called on the screen. */
export const AIDS = { gps: "GPS", vo: "Visual odometry", flow: "Optical flow", terrain: "Terrain matching", map: "Photo matching" };
export type Aid = keyof typeof AIDS;
export type Switch = Aid | "spoof" | "check";
type Place = [north: number, east: number, up: number];
export interface AidState {
  on: boolean;
  used: boolean;
  why: string;
}
/** One moment of the flight, as the engine writes it. */
export interface Moment extends Record<Aid, AidState> {
  t: number;
  over: boolean;
  outcome: string;
  truth: Place;
  estimate: Place;
  velocity: Place;
  /** Radians, clockwise from north, nose up and right wing down. */
  yaw: number;
  pitch: number;
  roll: number;
  /** How far off it thinks it may be, 1-sigma, metres. */
  sigma: number;
  battery: number;
  /** Above the ground by the altimeter, and how high the ground is above the launch point. */
  height: number;
  ground: number;
  /** On its way to a goal the pilot gave, and the number of the next point of the route. */
  steered: boolean;
  next: number;
  /** Whether it takes a goal now. */
  flying: boolean;
  spoof: boolean;
  check: boolean;
  radar: { height: number | null; echoes: [range: number, snr: number, real: number][] };
  route: Place[];
  goal: Place | null;
  events: [t: number, kind: string, detail: string][];
}

/** Metres between the estimate and the truth over the ground. */
export const missed = ({ truth, estimate }: Pick<Moment, "truth" | "estimate">) => Math.hypot(truth[0] - estimate[0], truth[1] - estimate[1]);

/** The scenario of the flight. `towers` are the buildings that it can hit and does not know of. */
export function scenario(towers: string) {
  const waypoints = ROUTE.map(([x, y, up]) => `${y - HOME.y} ${x - HOME.x} ${up}`).join(", ");
  return `name = kestrel_nav
duration = 3600
altitude = 60
cruise_speed = 18
fence_radius = 11000
waypoints = ${waypoints}
mission_end = land
battery_drain_hover = 0.03
battery_drain_speed2 = 0.00005
wind_speed = 4
gps_outages = 0-3600
optical_flow = 1
flow_sigma = 0.004
flow_max_range = 400
terrain_nav = 1
map_nav = 1
map_change = 0.25
radar_altimeter = 1
range_sigma = 1.5
nav_sigma_max = 400
onboard_map = 1
lidar_range = 120
buildings_surveyed = 0
building_clearance = 10
${towers && `buildings = ${towers}\n`}`;
}

/** The buildings near the route as the engine's `buildings` key, the tallest first. */
export function towers(parts: Footprint[], datum: number) {
  const out: string[] = [];
  for (const { base, top, ring } of parts.sort((a, b) => b.top - a.top).slice(0, 10000)) {
    out.push((base - datum).toFixed(1), (top - datum).toFixed(1), String(ring.length));
    for (const [x, y] of ring) out.push((y - HOME.y).toFixed(1), (x - HOME.x).toFixed(1));
  }
  return out.join(" ");
}
/** Whether a building stands within `reach` metres of the route, where that is low enough to meet it. */
export function nearRoute(ring: readonly (readonly number[])[], reach = 700) {
  const [x, y] = ring[0];
  return ROUTE.slice(6).some(([bx, by], i) => {
    const [ax, ay] = ROUTE[i + 5],
      along = Math.max(0, Math.min(1, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2)));
    return Math.hypot(x - ax - along * (bx - ax), y - ay - along * (by - ay)) < reach;
  });
}

export class NavEngine {
  declare engine: KestrelModule;
  /** Height of the launch point above NAVD 88. */
  declare datum: number;
  private config = "";
  private lines = 0;
  constructor(engine: KestrelModule, area: Area) {
    Object.assign(this, { engine, datum: area.height(HOME.x, HOME.y) });
  }
  /** Bytes for the engine to read. The place is good until the next call. */
  private room(bytes: number) {
    const at = this.call("room", bytes);
    return new Uint8Array(this.engine.HEAPF64.buffer, at, bytes);
  }
  private call(name: string, ...args: (number | string)[]): number {
    return this.engine.ccall("kl_" + name, "number", args.map((a) => (typeof a === "number" ? "number" : "string")), args);
  }
  private must(failed: number) {
    if (failed) throw new Error(this.engine.ccall("kl_error", "string", [], []));
  }
  /** Hand over the map that the drone carries: grey levels and water (0 to 255), row by row from the north-west, and the ground. */
  load(area: Area, grey: Uint8Array, water: Uint8Array, buildings: Footprint[]) {
    const room = this.room(PHOTO ** 2 + WATER ** 2 + 2 * HEIGHTS ** 2),
      heights = new Int16Array(HEIGHTS ** 2),
      at = (k: number) => ((k + 0.5) / HEIGHTS - 0.5) * SPAN;
    for (let row = 0; row < HEIGHTS; row++) for (let col = 0; col < HEIGHTS; col++) heights[row * HEIGHTS + col] = Math.round(10 * area.height(HOME.x + at(col), HOME.y - at(row)));
    room.set(grey);
    room.set(water, PHOTO ** 2);
    room.set(new Uint8Array(heights.buffer), PHOTO ** 2 + WATER ** 2);
    this.must(this.call("nav_site", PHOTO, WATER, HEIGHTS, SPAN));
    this.config = scenario(towers(buildings.filter(({ ring }) => nearRoute(ring)), this.datum));
  }
  start(seed: number) {
    this.must(this.call("nav_new", this.config, seed));
    this.lines = 0;
  }
  /** False once the flight is over. */
  advance = (seconds: number) => this.call("nav_advance", seconds) === 1;
  now(): Moment {
    const moment: Moment = JSON.parse(this.engine.ccall("kl_nav_state", "string", ["number"], [this.lines]));
    this.lines += moment.events.length;
    return moment;
  }
  use = (name: Switch, on: boolean) => this.call("nav_use", name, Number(on));
  /** Send it to a place, `z` metres above NAVD 88. False where it may not go. */
  go = (x: number, y: number, z: number) => this.call("nav_go", y - HOME.y, x - HOME.x, z - this.datum) === 1;
  resume = () => this.call("nav_resume");
  /** The radar altimeter's last profile, dB above the noise for each 1.5 m. */
  profile() {
    return new Float32Array(this.engine.HEAPF64.buffer, this.call("nav_profile"), 256).slice();
  }
  /** The upright blocks that the lidar has found: west, south, east, north, foot and top of each. */
  blocks() {
    const at = this.call("nav_blocks") / 8,
      heap = this.engine.HEAPF64,
      out = new Float32Array(6 * heap[at]);
    // Each is a base, a top, the number of its corners, which is four, and their north and east: the first is the south-west one
    // and the third the one across from it.
    for (let i = 0, k = at + 1; i < out.length; i += 6, k += 11) out.set([heap[k + 4] + HOME.x, heap[k + 3] + HOME.y, heap[k + 8] + HOME.x, heap[k + 7] + HOME.y, heap[k] + this.datum, heap[k + 1] + this.datum], i);
    return out;
  }
  /** A place of the engine's in the page's metres. */
  place = ([north, east, up]: Place): Vec3 => [east + HOME.x, north + HOME.y, up + this.datum];

  loadNet(file: Uint8Array) {
    this.room(file.length).set(file);
    this.must(this.call("overhead_load"));
  }
  /** Aircraft in a picture of red, green, blue and unused bytes: class, score and place in pixels. */
  find(pixels: Uint8ClampedArray, width: number, height: number, sure: number) {
    const room = this.room(3 * width * height);
    for (let i = 0; i < width * height; i++) for (let c = 0; c < 3; c++) room[3 * i + c] = pixels[4 * i + c];
    const at = this.call("overhead_find", width, height, sure) / 8;
    return Array.from({ length: this.engine.HEAPF64[at] }, (_, i) => {
      const [kind, score, x, y] = this.engine.HEAPF64.subarray(at + 1 + 4 * i, at + 5 + 4 * i);
      return { kind, score, x, y };
    });
  }
}

/** The tiles, 1 km each, whose buildings may stand near the low part of the route. */
export function cityTiles(area: Area) {
  const tiles = Array.from({ length: area.cols * area.rows }, (_, i) => i).filter(area.kind);
  return tiles.filter((tile) => nearRoute([area.middle(tile)], 700 + 0.71 * TILE));
}

/** What the page asks for. */
export type Ask =
  | { do: "load"; eyes: boolean }
  | { do: "start"; seed: number }
  | { do: "rate"; rate: number }
  | { do: "use"; name: Switch; on: boolean }
  | { do: "go"; x: number; y: number; z: number }
  | { do: "resume" }
  | { do: "look"; x: number; y: number; wide: number }
  | { do: "compare"; seed: number; name: string; off: Switch[] };
/** What comes back. */
export type Tell =
  | { tell: "ready"; datum: number; classes: string[] }
  | { tell: "moment"; moment: Moment; profile: Float32Array; blocks: Float32Array<ArrayBuffer> | null }
  | { tell: "refused" }
  | { tell: "picture"; image: ImageBitmap; x: number; y: number; wide: number; corners: number[]; found: Found[] }
  | { tell: "run"; name: string; missed: number[]; over: boolean }
  | { tell: "error"; message: string };
/** An aircraft in the picture: its class, how sure the network is, and where it stands. */
export interface Found {
  kind: number;
  score: number;
  x: number;
  y: number;
}

/** The strongest corner of each cell of the picture, if it has one: x and y in shares of its width. */
export function corners(data: Uint8ClampedArray, side: number, cell = 16) {
  const out: number[] = [],
    at = (x: number, y: number) => data[4 * (y * side + x) + 1];
  for (let top = 4; top + cell < side - 4; top += cell)
    for (let left = 4; left + cell < side - 4; left += cell) {
      let best = 900,
        spot = [0, 0];
      for (let y = top; y < top + cell; y += 2)
        for (let x = left; x < left + cell; x += 2) {
          let [xx, yy, xy] = [0, 0, 0];
          for (let j = -2; j <= 2; j += 2)
            for (let i = -2; i <= 2; i += 2) {
              const [gx, gy] = [at(x + i + 1, y + j) - at(x + i - 1, y + j), at(x + i, y + j + 1) - at(x + i, y + j - 1)];
              (xx += gx * gx), (yy += gy * gy), (xy += gx * gy);
            }
          // The smaller eigenvalue: how much the picture changes in the direction where it changes least (Shi and Tomasi).
          const least = (xx + yy - Math.hypot(xx - yy, 2 * xy)) / 2;
          if (least > best) (best = least), (spot = [x, y]);
        }
      if (spot[0]) out.push(spot[0] / side, spot[1] / side);
    }
  return out;
}
