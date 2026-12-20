// Local east / north / up metres. Both aerial and land cover cells are 10 m wide.
// The surface is a vertex grid. Contacts must interpolate the triangles actually drawn.
export const WIDTH = 50000,
  HALF = WIDTH / 2,
  CELLS = 1600,
  STEP = WIDTH / CELLS;
export const DT = 1 / 120,
  DEG = Math.PI / 180;
export const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));
// GeoNames Ukraine, CC BY 4.0. Local east/north in metres from the map centre.
// These are settlement points, not surveyed footprints. See assets/plains/README.md.
// Put the first two on the practice route. Keep the remaining selector alphabetical.
/** A GeoNames settlement, in local metres. */
export interface Place {
  id: number;
  name: string;
  uk: string;
  x: number;
  y: number;
}
/** A launch point: a settlement, a named field, a town rooftop or a map pin. */
export interface Site {
  name: string;
  x: number;
  y: number;
  /** Heading in degrees. */
  yaw: number;
  id?: number;
  uk?: string;
  rooftop?: boolean;
  radius?: number;
}
export type Town = Place & { yaw: number; rooftop: boolean };
export const places: Place[] = ([
  [809713, "Nova Serpukhivka", "Нова Серпухівка", 6303, 653],
  [809701, "Vilne", "Вільне", 6184, -1334],
  [712926, "Balakliia", "Балаклія", 16779, 20377],
  [712484, "Biliaivka", "Біляївка", -22574, 408],
  [710857, "Chepil", "Чепіль", 21595, 5341],
  [708005, "Hrushuvakha", "Грушуваха", 19658, -17686],
  [707853, "Husarivka", "Гусарівка", 14655, 9724],
  [809699, "Ivanivka", "Іванівка", 5716, -6688],
  [809696, "Kartamysh", "Картамиш", -5944, 1180],
  [704363, "Krasnopavlivka", "Краснопавлівка", -22466, -13857],
  [705776, "Kyseli", "Киселі", -12681, 18137],
  [702748, "Lozovenka", "Лозовенька", 1456, -45],
  [701473, "Mechebylove", "Мечебилове", 4174, -22576],
  [701178, "Mykhailivka", "Михайлівка", -10592, 6553],
  [700524, "Nadezhdivka", "Надеждівка", -4423, -19229],
  [697828, "Pavlivka Druha", "Павлівка Друга", -2501, -7742],
  [697273, "Petrivske", "Петрівське", 19613, -11046],
  [810218, "Piatyhirske", "П’ятигірське", -294, 19198],
  [696140, "Protopopivka", "Протопопівка", 21185, -3448],
  [695731, "Rozdollia", "Роздолля", -20769, -6909],
  [694114, "Shevelivka", "Шевелівка", 9427, 8377],
  [809601, "Slobidske", "Слобідське", -16448, 9468],
  [809740, "Slobozhanske", "Слобожанське", -2648, 11524],
  [689969, "Verbivka", "Вербівка", 15841, 23859],
] satisfies [number, string, string, number, number][]).map(([id, name, uk, x, y]) => ({ id, name, uk, x, y }));
const [origin, destination] = places;
export const course = Math.atan2(destination.x - origin.x, destination.y - origin.y);
export const courseLength = Math.hypot(destination.x - origin.x, destination.y - origin.y);
export const pad = { ...destination, radius: 12, yaw: 0 };
export const starts: Site[] = [
  { ...origin, yaw: course / DEG },
  { name: "Open fields", x: -40, y: -170, yaw: 12 },
  { name: "Reservoir", x: -12040, y: -17310, yaw: 8 },
  { name: "Meadow", x: -3400, y: -8480, yaw: 24 },
  { name: "Farm track", x: -8700, y: 1170, yaw: 42 },
  pad,
];
export interface ModeLimits {
  /** m/s */
  speed: number;
  climb: number;
  descent: number;
  /** Degrees. */
  tilt: number;
  /** Degrees per second. */
  yaw: number;
}
export type FlightMode = "normal" | "sport" | "fpv";
/** An airframe: limits per flight mode, camera, and sound. */
export interface Drone {
  id: number;
  name: string;
  callsign?: string;
  camera: string;
  lens: number;
  angle: number;
  pitch: number;
  bank: number;
  tone: number;
  zoom: number;
  thermal?: boolean;
  turbine?: boolean;
  altitude?: number;
  drag?: number;
  spool?: number;
  normal: ModeLimits;
  sport: ModeLimits;
  fpv: Pick<ModeLimits, "tilt" | "yaw">;
}
export const drones = {
  scout: {
    id: 0,
    name: "Scout",
    camera: "Horizon",
    lens: 1,
    angle: -9,
    pitch: 0.18,
    bank: 0.53,
    tone: 217,
    zoom: 4,
    normal: { speed: 15, climb: 5, descent: 3, tilt: 29, yaw: 70 },
    sport: { speed: 30, climb: 9, descent: 6, tilt: 48, yaw: 85 },
    fpv: { tilt: 45, yaw: 85 },
  },
  swift: {
    id: 1,
    name: "Swift FPV",
    camera: "Wide",
    lens: 0.76,
    angle: 0,
    pitch: 0.57,
    bank: 1,
    tone: 650,
    zoom: 2,
    normal: { speed: 18, climb: 6, descent: 3, tilt: 36, yaw: 95 },
    sport: { speed: 34, climb: 11, descent: 7, tilt: 55, yaw: 130 },
    fpv: { tilt: 55, yaw: 145 },
  },
  atlas: {
    id: 2,
    name: "Atlas",
    camera: "Survey",
    lens: 1.38,
    angle: -16,
    pitch: 0.035,
    bank: 0.055,
    tone: 133,
    zoom: 8,
    normal: { speed: 10, climb: 4, descent: 2.5, tilt: 20, yaw: 45 },
    sport: { speed: 20, climb: 6, descent: 4, tilt: 34, yaw: 60 },
    fpv: { tilt: 32, yaw: 60 },
  },
  // Published limits: Mavic 3T 15 / 21 m/s with a 7x tele and 56x hybrid zoom; 15-17 inch
  // fiber FPVs cruise about 85 km/h, 110 km/h flat out; MQ-9 loiters near 100 kt and cruises
  // near 170 kt. Tone is the hover blade-pass frequency (blades x rpm / 60), estimated.
  mavic: {
    id: 3,
    name: "Mavic 3T",
    camera: "Wide / 56x zoom / thermal",
    lens: 1.12,
    angle: -20,
    pitch: 0,
    bank: 0,
    tone: 183,
    zoom: 56,
    thermal: true,
    normal: { speed: 15, climb: 6, descent: 6, tilt: 30, yaw: 90 },
    sport: { speed: 21, climb: 8, descent: 6, tilt: 35, yaw: 200 },
    fpv: { tilt: 35, yaw: 200 },
  },
  kolibri: {
    id: 4,
    name: "Kolibri 15 fiber FPV",
    callsign: "KOLIBRI_15_OPTO",
    camera: "Analog",
    lens: 0.72,
    angle: 0,
    pitch: 0.6,
    bank: 1,
    tone: 225,
    zoom: 2,
    spool: 20000,
    normal: { speed: 24, climb: 7, descent: 5, tilt: 42, yaw: 110 },
    sport: { speed: 30, climb: 10, descent: 7, tilt: 55, yaw: 150 },
    fpv: { tilt: 55, yaw: 150 },
  },
  reaper: {
    id: 5,
    name: "MQ-9 Reaper",
    camera: "MTS-B EO/IR",
    lens: 3,
    angle: -35,
    pitch: 0,
    bank: 0,
    tone: 100,
    zoom: 160,
    thermal: true,
    turbine: true,
    // A fixed-wing loiter at a safe height. The quad model stands in for the airframe,
    // with far less drag. shortcut: it can still hover; add a stall speed if that matters.
    altitude: 1500,
    drag: 0.05,
    normal: { speed: 51, climb: 15, descent: 10, tilt: 30, yaw: 6 },
    sport: { speed: 87, climb: 20, descent: 15, tilt: 30, yaw: 8 },
    fpv: { tilt: 30, yaw: 8 },
  },
  shark: {
    id: 6,
    name: "SHARK",
    camera: "Operator feed",
    lens: 1.9,
    angle: -64,
    pitch: 0,
    bank: 0,
    tone: 148,
    zoom: 30,
    altitude: 400,
    drag: 0.3,
    normal: { speed: 21, climb: 5, descent: 4, tilt: 30, yaw: 14 },
    sport: { speed: 36, climb: 7, descent: 6, tilt: 35, yaw: 18 },
    fpv: { tilt: 35, yaw: 18 },
  },
  hornet: {
    id: 7,
    name: "Wild Hornets FPV",
    camera: "Analog pilot HUD",
    lens: 0.8,
    angle: -4,
    pitch: 0.62,
    bank: 1,
    tone: 380,
    zoom: 2,
    normal: { speed: 22, climb: 7, descent: 4, tilt: 40, yaw: 110 },
    sport: { speed: 33, climb: 11, descent: 7, tilt: 54, yaw: 145 },
    fpv: { tilt: 56, yaw: 155 },
  },
} satisfies Record<string, Drone>;
export type DroneName = keyof typeof drones;

// Local metres to an MGRS reference. The map centre is UTM 37U 327000 E, 5460000 N.
export function mgrs(x: number, y: number) {
  const e = 327000 + x,
    n = 5460000 + y;
  const digits = (v: number) => String(Math.floor(v % 100000)).padStart(5, "0");
  return (
    "37U " +
    "ABCDEFGH"[Math.floor(e / 100000) - 1] +
    "ABCDEFGHJKLMNPQRSTUV"[Math.floor(n / 100000) % 20] +
    " " +
    digits(e) +
    " " +
    digits(n)
  );
}

// Roof practice starts use the nearest even scenery cell. Map labels use
// unsnapped place coordinates. The route villages have open starts instead.
export const towns: Town[] = places.slice(2).map((t) => ({
  ...t,
  x: Math.round((t.x - 5) / 20) * 20 + 5,
  y: Math.round((t.y + 5) / 20) * 20 - 5,
  yaw: 30,
  rooftop: true,
}));
export const sites: Site[] = [...starts, ...towns];
export const flatRoof = 0.89;
export const roofHalf: [number, number] = [7.3, 5.4];
export function nearbyTown(x: number, y: number, margin = 450): Town | undefined {
  for (const t of towns) if (Math.abs(x - t.x) < margin && Math.abs(y - t.y) < margin) return t;
}
/** What guidance needs of a flight. The tests pass bare positions. */
export interface GuidanceInput {
  x: number;
  y: number;
  yaw: number;
  aboveRoof?: boolean;
  outcome?: string;
}
export function guidance(f: GuidanceInput) {
  const dx = pad.x - f.x,
    dy = pad.y - f.y;
  const range = Math.hypot(dx, dy);
  const angle = Math.atan2(dx, dy) - f.yaw;
  return {
    range,
    turn: Math.atan2(Math.sin(angle), Math.cos(angle)),
    over: range <= pad.radius,
    complete: range <= pad.radius && !f.aboveRoof && f.outcome === "Landed",
  };
}

// Keep the centre of the lane and the landing circle unobstructed. Streets run
// between rows of cottages. The renderer uses this same layout for ground cover.
export function village(x: number, y: number) {
  const district = nearbyTown(x, y);
  const town = district || (y > (origin.y + pad.y) / 2 ? starts[0] : pad);
  const u = x - town.x + (district ? 25 : 0),
    v = y - town.y + (district ? 25 : 0);
  if (Math.abs(u) > 420 || Math.abs(v) > 420) return;
  const side = u * Math.cos(course) - v * Math.sin(course);
  const d = district ? Math.hypot(u - 25, v - 25) : Math.hypot(u + 88, v + 55);
  if (d > (district ? 388 : 218)) return;
  const road = Math.min(Math.abs(u - Math.round(u / 80) * 80), Math.abs(v - Math.round(v / 70) * 70));
  return {
    d,
    road,
    u,
    v,
    side: district ? 100 : side,
    district,
    circle: town === pad && Math.hypot(u, v) < 14,
  };
}

async function grid<T extends Int16Array | Uint8Array>(
  name: string,
  ArrayType: new (buffer: ArrayBuffer) => T,
  size: number
): Promise<T> {
  const response = await fetch("assets/plains/" + name + ".bin");
  if (!response.ok) throw Error("Could not load " + name + " data.");
  const decoded = response.body!.pipeThrough(new DecompressionStream("gzip"));
  const data = new ArrayType(await new Response(decoded).arrayBuffer());
  if (data.length !== size * size) throw Error("Incomplete " + name + " data.");
  return data;
}

export function seed(i: number, j: number) {
  let a = Math.imul(i, 1597334677) ^ Math.imul(j, 3812015801);
  a = Math.imul(a ^ (a >>> 16), 0x7feb352d);
  a = Math.imul(a ^ (a >>> 15), 0x846ca68b);
  return (a ^ (a >>> 16)) >>> 0;
}

/** Scenery in one 10 m cell: a tree, hedge or house. */
export interface Scenery {
  x: number;
  y: number;
  z: number;
  house: boolean;
  r: number;
  height: number;
}
/** What a flight needs of the ground. live_smoke.cts flies over a flat stand-in. */
export interface Terrain {
  ground(e: number, n: number): number;
  land(e: number, n: number): number;
  collision(x: number, y: number, z: number): string;
  roof?(x: number, y: number): number | null;
}

export class Plains implements Terrain {
  declare z: Int16Array;
  declare cover: Uint8Array;
  declare photo: HTMLImageElement;
  static async load() {
    const photo = new Image();
    photo.src = "assets/plains/fields.webp";
    const [z, cover] = await Promise.all([
      grid("surface", Int16Array, CELLS + 1),
      grid("cover", Uint8Array, WIDTH / 10),
      photo.decode(),
    ]);
    return new Plains(z, cover, photo);
  }
  // The Node tests build terrain without the photo; only the renderer and maps read it.
  constructor(z: Int16Array, cover: Uint8Array, photo?: HTMLImageElement) {
    this.z = z;
    this.cover = cover;
    this.photo = photo!;
  }
  ground(e: number, n: number) {
    const x = clamp((e + HALF) / STEP, 0, CELLS),
      y = clamp((HALF - n) / STEP, 0, CELLS);
    const i = Math.min(CELLS - 1, Math.floor(x)),
      j = Math.min(CELLS - 1, Math.floor(y));
    const u = x - i,
      v = y - j,
      k = j * (CELLS + 1) + i;
    const a = this.z[k],
      b = this.z[k + 1],
      c = this.z[k + CELLS + 1],
      d = this.z[k + CELLS + 2];
    return (u + v < 1 ? a + u * (b - a) + v * (c - a) : d + (1 - v) * (b - d) + (1 - u) * (c - d)) / 10;
  }
  land(e: number, n: number) {
    const i = clamp(Math.floor((e + HALF) / 10), 0, 4999);
    const j = clamp(Math.floor((HALF - n) / 10), 0, 4999);
    return this.cover[j * 5000 + i];
  }
  // Stable scenery from the same 10 m cells for the renderer and collision tests.
  object(i: number, j: number): Scenery | null {
    if (i < 0 || j < 0 || i >= 5000 || j >= 5000) return null;
    const land = this.cover[j * 5000 + i];
    const hash = seed(i, j),
      r = (hash & 255) / 256;
    const ex = i * 10 - HALF + 5,
      ny = HALF - j * 10 - 5;
    const town = village(ex, ny);
    if (town?.district && town.d === 0)
      return { x: ex, y: ny, z: this.ground(ex, ny), house: true, r: 0.94, height: 9.6 };
    if (town && town.d < (town.district ? 359 : 197) && town.side > -10) {
      if (
        Math.abs(town.side) < 20 ||
        town.road < 9 ||
        (!town.district && Math.hypot(town.u, town.v) < 39) ||
        land === 80
      )
        return null;
      const house = !(i % 2 || j % 2) && r > 0.18;
      if (!house && r > 0.35) return null;
      const x = ex + ((hash >>> 8) & 255) / 128 - 1,
        y = ny + ((hash >>> 16) & 255) / 128 - 1;
      return {
        x,
        y,
        z: this.ground(x, y),
        house,
        r,
        height: house
          ? r >= flatRoof
            ? 7 + ((hash >>> 26) % 2) * 3
            : 4.95 + 1.6 * r
          : 4 + ((hash >>> 24) / 255) * 8,
      };
    }
    if (town && !town.district && Math.hypot(town.u, town.v) < 36) return null;
    // An intermittent windbreak on the field side of the training track.
    if (Math.abs(ex - origin.x) < 190 && ny > pad.y + 55 && ny < origin.y - 55) {
      const side = (ex - origin.x) * Math.cos(course) - (ny - origin.y) * Math.sin(course);
      if (Math.abs(side) < 10) return null;
      if (side < -10 && side > -30 && r > 0.16 && land !== 80) {
        return { x: ex, y: ny, z: this.ground(ex, ny), height: 6 + 10 * r, house: false, r };
      }
    }
    if (land !== 10 && land !== 30 && land !== 50) return null;
    const house = land === 50;
    if ((house && (i % 2 || j % 2)) || (land === 30 && r > 0.012)) return null;
    const x = i * 10 - HALF + 2 + (6 * ((hash >>> 8) & 255)) / 255;
    const y = HALF - j * 10 - 2 - (6 * ((hash >>> 16) & 255)) / 255;
    const h = (hash >>> 24) / 255;
    return {
      x,
      y,
      z: this.ground(x, y),
      house,
      r,
      height: house
        ? r >= flatRoof
          ? 7 + Math.floor(h * 2.99) * 3
          : 4.9 + h * 1.65
        : land === 30
          ? 1.5 + 4 * h
          : 7 + 11 * h,
    };
  }
  roof(x: number, y: number) {
    const col = Math.floor((x + HALF) / 10),
      row = Math.floor((HALF - y) / 10);
    // Only even grid cells hold buildings.
    for (let j = row - (row & 1); j <= row + 1; j += 2) {
      for (let i = col - (col & 1); i <= col + 1; i += 2) {
        const b = this.object(i, j);
        if (
          b?.house &&
          b.r >= flatRoof &&
          Math.abs(x - b.x) <= roofHalf[0] &&
          Math.abs(y - b.y) <= roofHalf[1]
        )
          return b.z + b.height;
      }
    }
    return null;
  }
  collision(x: number, y: number, z: number) {
    if (z - this.ground(x, y) > 25) return "";
    const col = Math.floor((x + HALF) / 10),
      row = Math.floor((HALF - y) / 10);
    for (let j = row - 1; j <= row + 1; j++) {
      for (let i = col - 1; i <= col + 1; i++) {
        const obj = this.object(i, j);
        if (!obj) continue;
        const dx = x - obj.x,
          dy = y - obj.y,
          h = (z - obj.z - 0.15) / obj.height;
        if (obj.house) {
          if (obj.r >= flatRoof) {
            if (Math.abs(dx) <= roofHalf[0] + 0.15 && Math.abs(dy) <= roofHalf[1] + 0.15 && h < 1)
              return "Building contact";
          } else {
            const end = Math.max(0, (Math.abs(dx) / 6 - 0.48) / 0.52);
            const slope = Math.max(Math.abs(dy) / 4, end);
            if (slope <= 1.04 && h < 1 - 0.41 * slope) return "Building contact";
            if (Math.abs(dx - 1.68) < 0.47 && Math.abs(dy - 0.72) < 0.42 && h < 1.16)
              return "Chimney contact";
            if (Math.abs(dy + 6.4) < 0.18 && Math.abs(dx) < 8.23 && z - this.ground(x, y) < 1.7)
              return "Fence contact";
          }
        } else {
          if (h > 1) continue;
          const crown = Math.sqrt(Math.max(0, 1 - ((h - 0.64) / 0.36) ** 2));
          if (Math.hypot(dx, dy) < 0.34 + obj.height * 0.29 * crown) return "Tree contact";
        }
      }
    }
    return "";
  }
}

const g = 9.80665,
  skid = 0.2;

// Rotate about the airframe's right axis. Adding the camera mount to Euler pitch
// alone would keep the view pointing straight ahead even in a steep bank.
// Pan turns the view about the vertical, as a gimbal or head tracker does.
export interface CameraPose {
  yaw: number;
  pitch: number;
  roll: number;
  zoom?: number;
}
/** The projection FlightScene.draw returns, with the look state the HUD needs. */
export interface HudView {
  focal: number;
  axes: number[];
  zoom?: number;
  pan?: number;
  yaw?: number;
}
/** The overview map's window: centre and width in metres. */
export interface MapView {
  size: number;
  x: number;
  y: number;
}
/** A clickable town label or marker on the overview map, in canvas pixels. */
export interface MapLabel {
  town: Place;
  x: number;
  y: number;
  width: number;
  height: number;
}
export function cameraPose(
  f: Pick<Flight, "drone" | "mode" | "roll" | "pitch" | "yaw">,
  tilt: number,
  pan = 0
): CameraPose {
  if (f.mode !== "fpv")
    return {
      yaw: f.yaw + pan,
      pitch: clamp(tilt + f.pitch * f.drone.pitch, -Math.PI * 0.499, Math.PI * 0.499),
      roll: f.roll * f.drone.bank,
    };
  const cr = Math.cos(f.roll),
    sr = Math.sin(f.roll);
  const cp = Math.cos(f.pitch),
    sp = Math.sin(f.pitch);
  const ct = Math.cos(tilt),
    st = Math.sin(tilt);
  return {
    yaw: f.yaw + pan + Math.atan2(sr * st, cp * ct - sp * cr * st),
    pitch: Math.asin(clamp(sp * ct + cp * cr * st, -1, 1)),
    roll: Math.atan2(cp * sr, cp * cr * ct - sp * st),
  };
}

/** The flight engine exported by kestrel_live.js (apps/kestrel_live_wasm.cpp). */
export interface PilotWasm {
  _kl_pilot_reset(yaw: number, profile: number): void;
  /** Returns a byte pointer to 8 doubles: acceleration xyz, yaw, pitch, roll, battery, voltage. */
  _kl_pilot_step(tx: number, ty: number, up: number, yaw: number, agl: number, air: number, dt: number): number;
  HEAPF64: Float64Array;
}
/** Stick positions, each -1 to 1. */
export interface Sticks {
  forward: number;
  right: number;
  lift: number;
  turn: number;
}

export class Flight<T extends Terrain = Terrain> {
  declare wasm: PilotWasm;
  declare terrain: T;
  declare drone: Drone;
  declare mission: boolean;
  declare mode: FlightMode;
  declare wind: number;
  declare start: Site;
  declare height: number;
  declare x: number;
  declare y: number;
  declare z: number;
  declare agl: number;
  declare aboveRoof: boolean;
  declare yaw: number;
  declare pitch: number;
  declare roll: number;
  declare battery: number;
  declare voltage: number;
  declare vx: number;
  declare vy: number;
  declare vz: number;
  declare v: number;
  declare trip: number;
  declare time: number;
  declare windX: number;
  declare windY: number;
  declare power: number;
  declare outcome: string;
  declare grounded: boolean;
  declare path: [number, number][];
  constructor(wasm: PilotWasm, terrain: T, start = starts[0], height = 38) {
    this.wasm = wasm;
    this.terrain = terrain;
    this.drone = drones.scout;
    this.mission = false;
    this.mode = "normal";
    this.wind = 0;
    this.reset(start, height);
  }
  reset(start = this.start, height = this.height) {
    this.start = start;
    this.height = height;
    this.x = start.x;
    this.y = start.y;
    this.agl = Math.max(height, this.drone.altitude ?? 0);
    const roof = this.terrain.roof?.(this.x, this.y);
    this.aboveRoof = roof != null;
    this.z = (roof ?? this.terrain.ground(this.x, this.y)) + this.agl + skid;
    this.yaw = start.yaw * DEG;
    this.battery = 100;
    this.voltage = 4.1;
    this.pitch = this.roll = this.vx = this.vy = this.vz = this.v = 0;
    this.trip = this.time = this.windX = this.windY = this.power = 0;
    this.outcome = "";
    this.grounded = this.agl === 0;
    this.path = [[this.x, this.y]];
    this.wasm._kl_pilot_reset(this.yaw, this.drone.id);
  }
  get home() {
    return Math.hypot(this.x - this.start.x, this.y - this.start.y);
  }
  get margin() {
    return HALF - Math.max(Math.abs(this.x), Math.abs(this.y));
  }

  // Fixed simulation ticks. Normal/Sport command ground velocity, FPV commands tilt and
  // collective around hover. All use the same actual rotor lag, attitude, drag and contact.
  step({ forward, right, lift, turn }: Sticks) {
    if (this.outcome) return;
    if (this.grounded) {
      if (lift <= 0.05) return;
      this.grounded = false;
    }
    // FPV reads only tilt and yaw.
    const m = this.drone[this.mode] as ModeLimits,
      c = Math.cos(this.yaw),
      s = Math.sin(this.yaw);
    const input = Math.max(1, Math.hypot(forward, right));
    const east = (forward * s + right * c) / input,
      north = (forward * c - right * s) / input;
    const t = this.time;
    // Westerly mean plus correlated gusts, weak near the surface.
    const wind = this.wind * clamp(Math.log1p(this.agl * 5) / Math.log(51), 0.2, 1.4);
    this.windX = wind * (1 + 0.18 * Math.sin(t * 0.71) + 0.07 * Math.sin(t * 2.1));
    this.windY = wind * (0.19 * Math.sin(t * 1.1) + 0.08 * Math.sin(t * 3.4));
    const ax = this.vx - this.windX,
      ay = this.vy - this.windY;
    const air = Math.hypot(ax, ay);
    const drag = (0.088 + 0.0074 * air) * (this.drone.drag ?? 1);
    const dragZ = this.vz * (0.18 + 0.034 * Math.abs(this.vz));
    let tx: number, ty: number, up: number;
    if (this.mode === "fpv") {
      const angle = Math.hypot(east, north) * m.tilt * DEG;
      const collective = g * (1 + lift * (lift > 0 ? 1.6 : 0.92));
      const k = (collective * Math.sin(angle)) / Math.max(1e-6, Math.hypot(east, north));
      tx = east * k;
      ty = north * k;
      up = collective * Math.cos(angle);
    } else {
      // Normal mode flares over the last few metres on a vertical approach.
      const flare = this.mode === "normal" && this.v < 2 && this.agl < 3.8;
      const target = lift * (lift > 0 ? m.climb : flare ? 0.88 : m.descent);
      up = g + clamp((target - this.vz) * 3.1 + dragZ, -6, 10);
      tx = (m.speed * east - this.vx) * 1.65 + drag * ax;
      ty = (m.speed * north - this.vy) * 1.65 + drag * ay;
      const factor = Math.max(1, Math.hypot(tx, ty) / (up * Math.tan(m.tilt * DEG)));
      tx /= factor;
      ty /= factor;
    }
    // Convert the yaw stick to a heading error for Rotorcraft's 2.5/s yaw loop.
    const yaw = this.yaw + (m.yaw * DEG * turn) / 2.5;
    const ptr = this.wasm._kl_pilot_step(tx, ty, up, yaw, this.agl + skid, air, DT) / 8;
    const a = this.wasm.HEAPF64;
    this.yaw = a[ptr + 3];
    this.pitch = a[ptr + 4];
    this.roll = a[ptr + 5];
    this.battery = a[ptr + 6];
    this.voltage = a[ptr + 7];
    this.power = Math.hypot(a[ptr], a[ptr + 1], a[ptr + 2] + g) / g;
    this.vx += (a[ptr] - drag * ax) * DT;
    this.vy += (a[ptr + 1] - drag * ay) * DT;
    this.vz += (a[ptr + 2] - dragZ) * DT;
    this.v = Math.hypot(this.vx, this.vy);
    const oldX = this.x,
      oldY = this.y,
      oldZ = this.z;
    this.x = clamp(this.x + this.vx * DT, -HALF, HALF);
    this.y = clamp(this.y + this.vy * DT, -HALF, HALF);
    this.z += this.vz * DT;
    // Approaching a roof from the side below its eaves is an impact, never
    // a snap upwards through the building. Use the roof for landing flare too.
    const roof = this.terrain.roof?.(this.x, this.y);
    this.aboveRoof = roof != null && oldZ >= roof + skid - 1e-5;
    const floor = (this.aboveRoof ? roof! : this.terrain.ground(this.x, this.y)) + skid;
    this.z = Math.max(floor, this.z);
    this.agl = this.z - floor;
    this.trip += Math.hypot(this.x - oldX, this.y - oldY, this.z - oldZ);
    this.time += DT;
    const last = this.path.at(-1)!;
    if (Math.hypot(this.x - last[0], this.y - last[1]) > 12) this.path.push([this.x, this.y]);
    this.outcome = this.terrain.collision(this.x, this.y, this.z);
    if (this.margin <= 0) this.outcome = "Map boundary";
    if (this.battery <= 0) this.outcome = "Battery depleted";
    if (this.agl <= 0 && !this.outcome) {
      const gentle = Math.abs(this.vz) <= 1.6 && this.v < 2.5 && Math.hypot(this.pitch, this.roll) < 0.28;
      this.outcome =
        !this.aboveRoof && this.terrain.land(this.x, this.y) === 80
          ? "Water contact"
          : gentle
            ? "Landed"
            : "Hard landing";
    }
  }
  takeoff() {
    if (this.outcome !== "Landed") return;
    this.grounded = true;
    this.vx = this.vy = this.vz = this.v = 0;
    this.outcome = "";
  }
}
