// Local east / north / up metres. Land cover cells are 10 m wide.
// The surface is a vertex grid. Contacts must interpolate the triangles actually drawn.
import { cityMesh, footprints, unpack } from "./beam-model.ts";
import type { City, CityMeta, Footprint } from "./beam-model.ts";

export const WIDTH = 20000,
  HALF = WIDTH / 2,
  CELLS = 640,
  STEP = WIDTH / CELLS,
  /** Land cover cells per side. */
  COVER = WIDTH / 10;
/** Buildings, streets and trees come in blocks of this many metres. */
export const BLOCK = 1000;
/** The photo and the buildings come in this many files along each side, numbered row by row from the north-west. */
export const TILES = 10;
export const TILE = WIDTH / TILES;
/** Metres round the start whose buildings the first picture waits for. The others follow as the camera needs them. */
const FIRST = 1500;
/** A tile's row and column, as its files are called. */
export const tileName = (tile: number) => String(tile).padStart(2, "0");
/** The tiles that reach within `reach` metres of a point, east and north. */
export function tilesAt(x: number, y: number, reach: number) {
  const cells = (v: number) => [v - reach, v + reach].map((edge) => clamp(Math.floor((edge + HALF) / TILE), 0, TILES - 1));
  const [[west, east], [north, south]] = [cells(x), cells(-y)];
  const tiles: number[] = [];
  for (let row = north; row <= south; row++) for (let col = west; col <= east; col++) tiles.push(row * TILES + col);
  return tiles;
}
export const DT = 1 / 120,
  DEG = Math.PI / 180;
export const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));
// Settlements, districts, parks, waters and hills from Overture Maps (OpenStreetMap, ODbL), in metres from
// the map centre. tools/build_flight_map.py prints the settlements and the flat roof nearest to each.
export type PlaceKind = "city" | "town" | "village" | "district" | "park" | "water" | "hill";
/** A named place, in local metres. */
export interface Place {
  id: number;
  name: string;
  uk: string;
  kind: PlaceKind;
  x: number;
  y: number;
}
/** A launch point: a named place, a field, a town rooftop or a map pin. */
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
type Row = [name: string, uk: string, kind: PlaceKind, x: number, y: number, roofX?: number, roofY?: number];
const gazetteer: Row[] = [
  ["Kramatorsk", "Краматорськ", "city", 0, 0, -63.9, -16.3],
  ["Bilenke", "Біленьке", "town", 2495, 2210, 2518.1, 2073.5],
  ["Krasnotorka", "Красноторка", "town", -4785, -6471, -4990, -6391.1],
  ["Malotaranivka", "Малотаранівка", "town", -5367, -7833, -5182.6, -7986.4],
  ["Oleksandrivka", "Олександрівка", "town", -7277, 720, -7205.7, 1001.9],
  ["Shabelkivka", "Шабельківка", "town", -6856, 1435, -6866.8, 1275.2],
  ["Sofiivka", "Софіївка", "town", -5203, 343, -5152.3, 443.4],
  ["Yasna Poliana", "Ясна Поляна", "town", -4166, 636, -4356.1, 363.1],
  ["Yasnohirka", "Ясногірка", "town", -2176, 4460, -2035.9, 4540.8],
  ["Ashurkove", "Ашуркове", "village", 3554, -9132],
  ["Bilokuzmynivka", "Білокузьминівка", "village", 6601, -9582, 6615.5, -9584.8],
  ["Novoselivka", "Новоселівка", "village", -8551, 9249, -8490.7, 9259],
  ["Pershomarivka", "Першомар’ївка", "village", 8598, -603],
  ["Semenivka", "Семенівка", "village", 4612, -7975, 3982.4, -7940.3],
  ["Sukhanivka", "Суханівка", "village", -2060, 8855, -1846.1, 9464.1],
  ["Vasylivska Pustosh", "Василівська Пустош", "village", 8462, 2281, 8629.3, 2049.4],
  ["Cherevkivka", "Черевківка", "district", 4258, 9455, 4289.4, 9518],
  ["Damanskyi", "Даманський", "district", 1001, -1880, 1033.4, -1926.5],
  ["Ivanivka", "Іванівка", "district", -4648, -3883, -4481, -3785.5],
  ["Lazurnyi", "Лазурний", "district", 2285, 1093, 2286.7, 1043.5],
  ["Novyi Svit", "Новий Світ", "district", -538, -2309, -349.5, -2384.4],
  ["Old Town", "Старе місто", "district", -4140, -925, -4104.6, -868.2],
  ["Partyzanskyi", "Партизанський", "district", -2530, -3048, -2518.2, -2860],
  ["Sotsmistechko", "Соцмістечко", "district", 811, -299, 795.5, -258.5],
  ["Stankobud", "Станкобуд", "district", 519, 2692, 520.7, 2719.9],
  ["Stara Petrivka", "Стара Петрівка", "district", -1856, -1734, -1762.1, -1838.7],
  ["Bernatskyi Garden", "Сад Бернацького", "park", -2458, -2305],
  ["Family Park", "Парк культури і відпочинку", "park", 130, 1058],
  ["Jubilee Park", "Ювілейний парк", "park", 13, -1201],
  ["Myru Square", "Площа Миру", "park", 34, -15],
  ["Abazivka Reservoir", "Абазівка", "water", 1553, -5810],
  ["Kazennyi Torets", "Казенний Торець", "water", -2175, 575],
  ["Pustosh Pond", "Ставок Пустош", "water", 8976, 3288],
  ["Shvachky Reservoir", "Швачки", "water", 4488, 7598],
  ["Trykutne Lake", "Трикутне озеро", "water", -3697, 5317],
  ["Dragon’s Ridge", "Хребет дракона", "hill", 3706, 3670],
  ["Karachun Hill", "Карачун", "hill", -2137, 8125],
  ["Lypova Valley", "Липова балка", "hill", 5211, -2611],
  ["Morozova Hill", "Морозова гора", "hill", 5316, 2519],
];
export const places: Place[] = gazetteer.map(([name, uk, kind, x, y], i) => ({ id: i + 1, name, uk, kind, x, y }));
const origin = { ...places.find((p) => p.name === "Sotsmistechko")!, rooftop: false };
export const pad = { name: "Lazurnyi Field", x: 2654, y: 600, radius: 12, yaw: 0 };
export const course = Math.atan2(pad.x - origin.x, pad.y - origin.y);
export const courseLength = Math.hypot(pad.x - origin.x, pad.y - origin.y);
export const starts: Site[] = [
  { name: origin.name + " streets", x: origin.x, y: origin.y, yaw: course / DEG },
  { name: "Farm fields", x: -8000, y: -3000, yaw: 60 },
  { name: "Chalk hills", x: 3000, y: 3300, yaw: 20 },
  { name: "Reservoir shore", x: 2055, y: -5985, yaw: 289 },
  { name: "Lake meadow", x: -3605, y: 5585, yaw: 199 },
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

// Local metres to an MGRS reference. The map centre is UTM 37U 395920 E, 5399400 N.
export function mgrs(x: number, y: number) {
  const e = 395920 + x,
    n = 5399400 + y;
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

// Roof practice starts stand on the flat roof nearest to the settlement. The other places start over open ground.
export const towns: Town[] = places.flatMap((place, i) => {
  const [, , , , , x, y] = gazetteer[i];
  return x === undefined || y === undefined ? [] : [{ ...place, x, y, yaw: 30, rooftop: true }];
});
const open: Site[] = places.filter((p) => !towns.some((t) => t.id === p.id)).map(({ id, name, uk, x, y }) => ({ id, name, uk, x, y, yaw: 0 }));
export const sites: Site[] = [...starts, ...open, ...towns];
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

/** Phones and tablets have less memory and slower graphics: they get a smaller photo, fewer pixels and thinner grass. */
export const touch = () => matchMedia("(pointer: coarse)").matches;

async function data(name: string) {
  const response = await fetch("assets/plains/" + name + ".bin");
  if (!response.ok) throw Error("Could not load " + name + " data.");
  return new Response(response.body!.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
}

/** The sharp photo of one tile. */
export const photoFile = (tile: number) => `assets/plains/photo-${tileName(tile)}.webp`;
async function picture(url: string) {
  const image = new Image();
  image.src = url;
  await image.decode();
  return image;
}

export function seed(i: number, j: number) {
  let a = Math.imul(i, 1597334677) ^ Math.imul(j, 3812015801);
  a = Math.imul(a ^ (a >>> 16), 0x7feb352d);
  a = Math.imul(a ^ (a >>> 15), 0x846ca68b);
  return (a ^ (a >>> 16)) >>> 0;
}

/** A tree or shrub in one 10 m cell. */
export interface Tree {
  x: number;
  y: number;
  z: number;
  r: number;
  height: number;
}
/** A building, a fence or a bridge deck, in local metres. */
export interface Solid extends Footprint {
  box: [west: number, south: number, east: number, north: number];
  /** Metres across its first four corners: the ridge of a hipped roof stands over the middle. */
  across: number;
  fence: boolean;
}
/** One square kilometre of the map. */
export interface Block {
  /** Its middle. */
  x: number;
  y: number;
  city: City | null;
  solids: Solid[];
}
/** What a flight needs of the ground. live_smoke.cts flies over a flat stand-in. */
export interface Terrain {
  ground(e: number, n: number): number;
  land(e: number, n: number): number;
  collision(x: number, y: number, z: number): string;
  roof?(x: number, y: number): number | null;
}

/** How far a point inside a ring lies from its nearest side, or -1 outside. */
function inset(ring: Footprint["ring"], x: number, y: number) {
  let inside = false,
    near = Infinity;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [ax, ay] = ring[j],
      [bx, by] = ring[i];
    if (ay > y !== by > y && x < ax + ((y - ay) / (by - ay)) * (bx - ax)) inside = !inside;
    const dx = bx - ax,
      dy = by - ay;
    const t = clamp(((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy || 1), 0, 1);
    near = Math.min(near, Math.hypot(x - ax - t * dx, y - ay - t * dy));
  }
  return inside ? near : -1;
}

// A city file opens with an index: how many blocks, then the column, row and section counts of each.
const SECTIONS = ["prisms", "rings", "points", "triangles", "trees", "lights", "cars", "decks", "deckPoints"] as const;
const WORDS = [4, 1, 2, 3, 4, 3, 4, 2, 3];

export class Plains implements Terrain {
  declare z: Int16Array;
  declare cover: Uint8Array;
  /** The flat shapes of ground.bin, which only the page paints (pilot-ground.ts). */
  declare flat: Uint16Array;
  /** The whole map, 10 m to a pixel. The sharp photos come in tiles. */
  declare photo: HTMLImageElement;
  /** Each block's words, and how many each section has. */
  index = new Map<number, { words: Uint16Array; counts: CityMeta["counts"] }>();
  blocks = new Map<number, Block>();
  /** Tiles whose buildings are here. shortcut: kept once loaded, as all of them take 4 MB. */
  settled = new Set<number>();
  /** Sharp photos for the maps. The browser unpacks and drops their pixels as it sees fit. */
  photos = new Map<number, HTMLImageElement>();
  /** Files on their way. */
  fetching = new Set<string>();
  /** No file is asked for before this time, after one did not load. */
  quiet = 0;
  /** Called when a file has arrived, so that a still picture can be drawn again. */
  arrived = () => {};
  static async load() {
    const first = tilesAt(starts[0].x, starts[0].y, FIRST);
    const [z, cover, flat, photo, cities] = await Promise.all([
      data("surface"), data("cover"), data("ground"), picture("assets/plains/fields-preview.webp"), Promise.all(first.map((tile) => data("city-" + tileName(tile)))),
    ]);
    const plains = new Plains(new Int16Array(z), new Uint8Array(cover), new Uint16Array(flat), photo);
    first.forEach((tile, i) => plains.settle(tile, new Uint16Array(cities[i])));
    return plains;
  }
  // The Node tests build terrain without the photo; only the renderer and maps read it.
  constructor(z: Int16Array, cover: Uint8Array, flat = new Uint16Array(1), photo?: HTMLImageElement) {
    if (z.length !== (CELLS + 1) ** 2 || cover.length !== COVER * COVER) throw Error("Incomplete map data.");
    this.z = z;
    this.cover = cover;
    this.flat = flat;
    this.photo = photo!;
  }
  /** Take in the buildings of one tile. */
  settle(tile: number, city: Uint16Array) {
    const head = 2 + SECTIONS.length;
    let at = 1 + head * city[0];
    for (let i = 0; i < city[0]; i++) {
      const [col, row, ...counts] = city.subarray(1 + head * i, 1 + head * (i + 1));
      const words = city.subarray(at, (at += counts.reduce((sum, count, k) => sum + count * WORDS[k], 0)));
      this.index.set(this.key(col, row), { words, counts: Object.fromEntries(SECTIONS.map((name, k) => [name, counts[k]])) as CityMeta["counts"] });
    }
    if (at !== city.length) throw Error("Incomplete city data.");
    this.settled.add(tile);
  }
  /** Start on a file, unless it is on its way, six others are, or one has just failed. A later picture asks again. */
  bring(name: string, load: () => Promise<unknown>) {
    if (this.fetching.has(name) || this.fetching.size >= 6 || performance.now() < this.quiet) return;
    this.fetching.add(name);
    load()
      .catch((e) => {
        console.warn(e.message);
        this.quiet = performance.now() + 4000;
        setTimeout(() => this.arrived(), 4100);
      })
      .finally(() => {
        this.fetching.delete(name);
        this.arrived();
      });
  }
  /** Whether the buildings within `reach` metres of a point are here. Asks for those that are not. One stands up to 250 m
   *  outside the block that holds it. */
  built(x: number, y: number, reach = 250) {
    const missing = tilesAt(x, y, reach).filter((tile) => !this.settled.has(tile));
    for (const tile of missing) this.bring("city-" + tileName(tile), async () => this.settle(tile, new Uint16Array(await data("city-" + tileName(tile)))));
    return !missing.length;
  }
  /** One tile's sharp photo for the maps, or nothing yet. */
  sharp(tile: number) {
    const url = photoFile(tile);
    if (!this.photos.has(tile)) this.bring("map " + url, async () => this.photos.set(tile, await picture(url)));
    return this.photos.get(tile);
  }
  key = (col: number, row: number) => row * (WIDTH / BLOCK) + col;
  /** Whether a block's tile is here. */
  here = (col: number, row: number) => this.settled.has(Math.floor((row * BLOCK) / TILE) * TILES + Math.floor((col * BLOCK) / TILE));
  /** A block by its column from the west and row from the north, or nothing before its tile is here. Its solids are kept
   *  until the renderer leaves it. */
  block(col: number, row: number): Block | undefined {
    if (col < 0 || row < 0 || col >= WIDTH / BLOCK || row >= WIDTH / BLOCK) return;
    const key = this.key(col, row);
    let block = this.blocks.get(key);
    if (block) return block;
    const x = (col + 0.5) * BLOCK - HALF,
      y = HALF - (row + 0.5) * BLOCK;
    if (!this.here(col, row)) return;
    const entry = this.index.get(key);
    block = { x, y, city: null, solids: [] };
    if (entry) {
      block.city = unpack(entry.words.slice().buffer, entry.counts);
      block.solids = footprints(block.city).map((part) => {
        const place = ([u, v]: [number, number]): [number, number] => [u + x, v + y];
        const ring = part.ring.map(place);
        const xs = ring.map((p) => p[0]),
          ys = ring.map((p) => p[1]);
        const side = (i: number) => Math.hypot(ring[i + 1][0] - ring[i][0], ring[i + 1][1] - ring[i][1]);
        const across = Math.min(side(0), side(1));
        return { ...part, ring, holes: part.holes?.map((hole) => hole.map(place)), across, fence: ring.length === 4 && across < 0.6, box: [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)] };
      });
    }
    this.blocks.set(key, block);
    return block;
  }
  /** Everything solid over or under a point. A block also holds what reaches out of it by up to 250 m. */
  *under(x: number, y: number): Generator<[solid: Solid, inset: number]> {
    const [west, east] = [x - 250, x + 250].map((v) => Math.floor((v + HALF) / BLOCK)),
      [north, south] = [y + 250, y - 250].map((v) => Math.floor((HALF - v) / BLOCK));
    for (let row = north; row <= south; row++)
      for (let col = west; col <= east; col++)
        for (const solid of this.block(col, row)?.solids ?? []) {
          const [x0, y0, x1, y1] = solid.box;
          if (x < x0 || x > x1 || y < y0 || y > y1) continue;
          const d = inset(solid.ring, x, y);
          if (d >= 0 && !solid.holes?.some((hole) => inset(hole, x, y) >= 0)) yield [solid, d];
        }
  }
  /** One block's triangles for the renderer. */
  mesh(block: Block) {
    return block.city && cityMesh(block.city, (x, y) => this.ground(x + block.x, y + block.y));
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
    const i = clamp(Math.floor((e + HALF) / 10), 0, COVER - 1);
    const j = clamp(Math.floor((HALF - n) / 10), 0, COVER - 1);
    return this.cover[j * COVER + i];
  }
  // Stable trees from the same 10 m cells for the renderer and collision tests: 10 is woodland, 12 a garden
  // tree and 30 grassland with a rare shrub. The builder has cleared the cells whose tree would stand in a
  // street or a house, so this scatter must stay as it is.
  object(i: number, j: number): Tree | null {
    if (i < 0 || j < 0 || i >= COVER || j >= COVER) return null;
    const land = this.cover[j * COVER + i];
    if (land !== 10 && land !== 12 && land !== 30) return null;
    const hash = seed(i, j),
      r = (hash & 255) / 256;
    if (land === 30 && r > 0.012) return null;
    const x = i * 10 - HALF + 2 + (6 * ((hash >>> 8) & 255)) / 255;
    const y = HALF - j * 10 - 2 - (6 * ((hash >>> 16) & 255)) / 255;
    if (Math.hypot(x - pad.x, y - pad.y) < pad.radius + 8) return null;
    const h = (hash >>> 24) / 255;
    return { x, y, z: this.ground(x, y), r, height: land === 30 ? 1.5 + 4 * h : land === 12 ? 3.5 + 6 * h : 7 + 11 * h };
  }
  /** The flat roof under a point. */
  roof(x: number, y: number) {
    let top: number | null = null;
    for (const [solid] of this.under(x, y)) if (!solid.rise && !solid.fence && (top === null || solid.top > top)) top = solid.top;
    return top;
  }
  collision(x: number, y: number, z: number) {
    if (z - this.ground(x, y) > 120) return "";
    for (const [solid, d] of this.under(x, y)) {
      const top = solid.top - solid.rise * (1 - Math.min(1, d / (solid.across / 2)));
      if (z < top + 0.1 && z > solid.base) return solid.fence ? "Fence contact" : "Building contact";
    }
    const col = Math.floor((x + HALF) / 10),
      row = Math.floor((HALF - y) / 10);
    for (let j = row - 1; j <= row + 1; j++) {
      for (let i = col - 1; i <= col + 1; i++) {
        const tree = this.object(i, j);
        if (!tree) continue;
        const h = (z - tree.z - 0.15) / tree.height;
        if (h > 1) continue;
        const crown = Math.sqrt(Math.max(0, 1 - ((h - 0.64) / 0.36) ** 2));
        if (Math.hypot(x - tree.x, y - tree.y) < 0.34 + tree.height * 0.29 * crown) return "Tree contact";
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
