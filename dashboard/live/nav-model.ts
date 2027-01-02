// What the page of KestrelNav knows of its flight: the place, the plan, and the engine that flies it (src/pages/nav_flight.cpp in kestrel_live.wasm).
// The engine counts metres north and east of the launch point and up from the ground there. The page counts x east and y north from
// the middle of KestrelBeam's San Diego area, and z above NAVD 88, as the photos and buildings do.
import type { Area } from "./beam-area.ts";
import { TILE } from "./beam-area.ts";
import type { Footprint, Vec3 } from "./beam-model.ts";

export const AREA = "san-diego";
/** Where the standard flight takes off, on the bay side of Point Loma. */
export const HOME = { x: 2250, y: -10450 };
/** The corners of the ground that is drawn, and that its map shows: three by four of the area's photos of 4 km. */
export const GROUND = { west: 0, east: 12000, south: -14500, north: 1500 };
/** Metres between the photo's pixels, between the spots of water and between the heights of the map that the drone carries. */
const GRAIN = { photo: 3.90625, water: 20, heights: 50 };

/** The standard route: x, y, metres above the launch point, and what is there. */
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

/** A point of a route: metres east and north, and how high over the ground there. */
export interface Stop {
  x: number;
  y: number;
  over: number;
  name?: string;
}
/** What the pilot decides before a flight. */
export interface Plan {
  home: { x: number; y: number };
  stops: Stop[];
  /** Metres a second. */
  speed: number;
  wind: number;
}
export const standard = (area: Area): Plan => ({
  home: { ...HOME },
  stops: ROUTE.map(([x, y, up, name]) => ({ x, y, over: Math.round(area.height(HOME.x, HOME.y) + up - area.height(x, y)), name })),
  speed: 18,
  wind: 4,
});
/** Metres that a leg keeps over the ground, that the drone climbs to over its start, and the most points of a route. */
export const CLEAR = 40,
  CLIMB = 60,
  MOST = 30;
/** What the drone makes through the air at most, and how fast it goes down, m/s. */
const AIR = 19.5,
  SINK = 3;
/** Metres a second over the ground from one place to another, in a wind from the west. */
function pace({ speed, wind }: Plan, [ax, ay]: readonly number[], [bx, by]: readonly number[]) {
  const along = (bx - ax) / (Math.hypot(bx - ax, by - ay) || 1);
  return Math.min(speed, Math.sqrt(AIR ** 2 - wind ** 2 * (1 - along ** 2)) + wind * along);
}
/** The start and each point as they are flown, with heights above NAVD 88: a leg that would pass less than CLEAR over the ground is
 *  raised, and no point is lower than 10 m over the start, which is the floor of the drone's safety monitor (kLowestPlan). */
export function flown(area: Area, plan: Plan): Vec3[] {
  const { home, stops } = plan,
    floor = area.height(home.x, home.y) + 10,
    points = [{ ...home, over: CLIMB }, ...stops].map(({ x, y, over }): Vec3 => [x, y, Math.max(floor, area.height(x, y) + over)]);
  for (let i = 1; i < points.length; i++) {
    const [a, b] = [points[i - 1], points[i]],
      long = Math.hypot(b[0] - a[0], b[1] - a[1]),
      steps = Math.ceil(long / 25) || 1,
      drop = (SINK * long) / steps / pace(plan, a, b);
    let short = 0;
    for (let k = 0; k <= steps; k++) {
      const [x, y, z] = a.map((v, axis) => v + ((b[axis] - v) * k) / steps);
      // On its way to a lower point it goes down first.
      short = Math.max(short, area.height(x, y) + CLEAR - Math.min(z, Math.max(b[2], a[2] - drop * k)));
    }
    (a[2] += short), (b[2] += short);
  }
  return points;
}
/** How long a plan is in metres, and how long it takes in seconds. */
export function trip(area: Area, plan: Plan) {
  const points = flown(area, plan),
    legs = points.slice(1).map((p, i) => [Math.hypot(p[0] - points[i][0], p[1] - points[i][1]), pace(plan, points[i], p)]);
  // It slows down for its corners, and takes off and lands upright.
  return { metres: legs.reduce((sum, [long]) => sum + long, 0), seconds: legs.reduce((sum, [long, fast]) => sum + long / fast, 5 * plan.stops.length + 90) };
}
/** Percent of the battery that a second takes at a speed, and what the drone keeps for itself after the way home (scenario.hpp). */
const HOVER = 0.03,
  DRAG = 0.00005,
  RESERVE = 12;
/** Metres from a start, north to south or east to west, that the drone's map can reach. */
const REACH = 12000;
/** Metres that a start, a landing and a point between towers need to the next building: the 10 of building_clearance, and what the
 *  drone may be off. With 10 to 13 m, 2 of 10 landings downtown hung in the air until the battery was empty; with 15 to 18 m none did. */
const ROOM = 18;
/** Metres from a place to the outline of a building, 0 inside. */
export function away({ ring }: Pick<Footprint, "ring">, x: number, y: number) {
  let least = Infinity,
    inside = false;
  ring.forEach(([bx, by], i) => {
    const [ax, ay] = ring.at(i - 1)!,
      share = Math.max(0, Math.min(1, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2 || 1)));
    least = Math.min(least, Math.hypot(x - ax - share * (bx - ax), y - ay - share * (by - ay)));
    if (ay > y !== by > y && x < ((bx - ax) * (y - ay)) / (by - ay) + ax) inside = !inside;
  });
  return inside ? 0 : least;
}
/** What keeps a plan from being flown, in words for its pilot, or "". */
export function flaw(area: Area, plan: Plan, buildings: Footprint[], wet: (x: number, y: number) => boolean) {
  const { home, stops, speed } = plan,
    points = flown(area, plan),
    end = stops.at(-1);
  if (!end) return "Select the map to set the first point.";
  const blocked = ({ x, y }: { x: number; y: number }) => buildings.some((part) => away(part, x, y) < ROOM);
  if (wet(home.x, home.y)) return "The start is on water. Drag it to open ground.";
  if (blocked(home)) return "The start is too close to a building. Drag it to open ground.";
  const drain = HOVER + DRAG * speed * speed;
  let left = 100 - 90 * HOVER;
  for (const [i, { x, y }] of stops.entries()) {
    if (Math.max(Math.abs(x - home.x), Math.abs(y - home.y)) > REACH) return `Point ${i + 1} is more than ${REACH / 1000} km from the start, past the edge of the drone's map. Move it closer.`;
    const z = points[i + 1][2],
      wall = buildings.filter((part) => part.top > z - 10 && away(part, x, y) < ROOM).reduce((top, part) => Math.max(top, part.top), 0);
    if (wall) return `Point ${i + 1} is inside or beside a building. Move it, or set it to ${Math.ceil(wall + 15 - area.height(x, y))} m or higher.`;
    left -= (Math.hypot(x - points[i][0], y - points[i][1]) / pace(plan, points[i], [x, y]) + 5) * drain;
    if (left < RESERVE + 6 + (Math.hypot(x - home.x, y - home.y) / pace(plan, [x, y], [home.x, home.y]) + z - points[0][2] + CLIMB + 15) * drain) return `The battery does not last to point ${i + 1} and home again. Shorten the route.`;
  }
  if (wet(end.x, end.y)) return "The last point is on water. The drone lands there, so drag it to open ground.";
  if (blocked(end)) return "The last point is too close to a building to land. Drag it to open ground.";
  return "";
}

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

/** The scenario of a flight. `towers` are the buildings that it can hit and does not know of. */
export function scenario(area: Area, plan: Plan, towers: string) {
  const { home, speed, wind } = plan,
    datum = area.height(home.x, home.y),
    [start, ...points] = flown(area, plan),
    metres = (v: number) => String(Math.round(v * 10) / 10);
  return `name = kestrel_nav
duration = 3600
altitude = ${metres(start[2] - datum)}
cruise_speed = ${speed}
fence_radius = 18000
waypoints = ${points.map(([x, y, z]) => [y - home.y, x - home.x, z - datum].map(metres).join(" ")).join(", ")}
mission_end = land
battery_drain_hover = ${HOVER}
battery_drain_speed2 = ${DRAG}
wind_speed = ${wind}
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

/** The buildings that a flight can meet as the engine's `buildings` key, the tallest first: those near its low legs, and what is tall
 *  anywhere, for a pilot who sends it elsewhere. */
export function towers(area: Area, plan: Plan, buildings: Footprint[]) {
  const { home } = plan,
    datum = area.height(home.x, home.y),
    near = nearRoute(area, plan),
    out: string[] = [];
  const met = buildings.filter(({ ring, base, top }) => top - base > 25 || near(ring[0]));
  for (const { base, top, ring } of met.sort((a, b) => b.top - a.top).slice(0, 10000)) {
    out.push((base - datum).toFixed(1), (top - datum).toFixed(1), String(ring.length));
    for (const [x, y] of ring) out.push((y - home.y).toFixed(1), (x - home.x).toFixed(1));
  }
  return out.join(" ");
}
/** Tells whether a place is within `reach` metres of the route, where that is low enough to meet a building. */
export function nearRoute(area: Area, plan: Plan, reach = 700) {
  const points = flown(area, plan),
    over = points.map(([x, y, z]) => z - area.height(x, y));
  const low = points.flatMap((b, i) => (i && Math.min(over[i - 1], over[i]) < 120 ? [{ ring: [points[i - 1], b].map(([x, y]): [number, number] => [x, y]) }] : []));
  return ([x, y]: readonly number[]) => low.some((leg) => away(leg, x, y) < reach);
}
/** What the drone's map is made of, for all of GROUND from its north-west corner: the photo in grey, and the water, 0 to 255. */
export interface Chart {
  grey: Uint8Array;
  water: Uint8Array;
}
export const chartSize = (grain: "photo" | "water") => [(GROUND.east - GROUND.west) / GRAIN[grain], (GROUND.north - GROUND.south) / GRAIN[grain]];

export class NavEngine {
  declare engine: KestrelModule;
  /** Where the flight begins, and the height of the ground there above NAVD 88. */
  home = HOME;
  datum = 0;
  private config = "";
  private lines = 0;
  constructor(engine: KestrelModule) {
    this.engine = engine;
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
  /** Hand over a plan and the square of the map round its start that the drone carries: the photo, the water and the ground. */
  load(area: Area, chart: Chart, plan: Plan, buildings: Footprint[]) {
    const { home, stops } = plan;
    [this.home, this.datum] = [home, area.height(home.x, home.y)];
    // Wide enough for every point, in steps that all three grids divide.
    const far = Math.max(...stops.map(({ x, y }) => Math.max(Math.abs(x - home.x), Math.abs(y - home.y)))),
      span = Math.max(16000, 1000 * Math.ceil((2 * far + 400) / 1000)),
      sides = [span / GRAIN.photo, span / GRAIN.water, span / GRAIN.heights + 1],
      room = this.room(sides[0] ** 2 + sides[1] ** 2 + 2 * sides[2] ** 2);
    /** A square of one of the chart's grids; where there is none of it, `none`. */
    const cut = (grid: Uint8Array, grain: "photo" | "water", side: number, none: number, to: number) => {
      const [wide, high] = chartSize(grain),
        left = Math.round((home.x - span / 2 - GROUND.west) / GRAIN[grain]),
        top = Math.round((GROUND.north - home.y - span / 2) / GRAIN[grain]),
        [from, until] = [Math.max(0, left), Math.min(wide, left + side)];
      room.fill(none, to, to + side ** 2);
      for (let row = Math.max(0, -top); row < Math.min(side, high - top); row++) room.set(grid.subarray((top + row) * wide + from, (top + row) * wide + until), to + row * side + from - left);
    };
    cut(chart.grey, "photo", sides[0], 127, 0); // where there is no photo there is nothing to match
    cut(chart.water, "water", sides[1], 0, sides[0] ** 2);
    const heights = new Int16Array(sides[2] ** 2),
      at = (k: number) => ((k + 0.5) / sides[2] - 0.5) * span;
    for (let row = 0; row < sides[2]; row++) for (let col = 0; col < sides[2]; col++) heights[row * sides[2] + col] = Math.round(10 * area.height(home.x + at(col), home.y - at(row)));
    room.set(new Uint8Array(heights.buffer), sides[0] ** 2 + sides[1] ** 2);
    this.must(this.call("nav_site", ...sides, span));
    this.config = scenario(area, plan, towers(area, plan, buildings));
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
  go = (x: number, y: number, z: number) => this.call("nav_go", y - this.home.y, x - this.home.x, z - this.datum) === 1;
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
    for (let i = 0, k = at + 1; i < out.length; i += 6, k += 11) out.set([heap[k + 4] + this.home.x, heap[k + 3] + this.home.y, heap[k + 8] + this.home.x, heap[k + 7] + this.home.y, heap[k] + this.datum, heap[k + 1] + this.datum], i);
    return out;
  }
  /** A place of the engine's in the page's metres. */
  place = ([north, east, up]: Place): Vec3 => [east + this.home.x, north + this.home.y, up + this.datum];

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

/** The tiles, 1 km each, whose buildings may stand near the low legs of a route, its start or its points. */
export function cityTiles(area: Area, plan: Plan) {
  const near = nearRoute(area, plan, 700 + 0.71 * TILE),
    ends = [plan.home, ...plan.stops];
  return Array.from({ length: area.cols * area.rows }, (_, i) => i).filter((tile) => {
    const [x, y] = area.middle(tile);
    return area.built(tile) && (near([x, y]) || ends.some((p) => Math.max(Math.abs(p.x - x), Math.abs(p.y - y)) < 0.5 * TILE + ROOM));
  });
}

/** What the page asks for. */
export type Ask =
  | { do: "load"; eyes: boolean }
  | { do: "check"; plan: Plan }
  | { do: "start"; plan: Plan; seed: number }
  | { do: "rate"; rate: number }
  | { do: "use"; name: Switch; on: boolean }
  | { do: "go"; x: number; y: number; z: number }
  | { do: "resume" }
  | { do: "look"; x: number; y: number; wide: number }
  | { do: "compare"; plan: Plan; seed: number; name: string; off: Switch[] };
/** What comes back. */
export type Tell =
  | { tell: "ready"; classes: string[] }
  /** What is wrong with the plan that was asked about, or "". */
  | { tell: "checked"; plan: Plan; flaw: string }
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
