// One of KestrelBeam's areas: its places, its ground, and the files of its 1 km tiles. x is east, y north and z up, in true
// metres from the middle of the area. tools/build_beam_city.py writes the files, and tools/build_florida.py and
// tools/build_hormuz.py those of Florida Sim and Hormuz Sim.
import { inflate } from "./landmarks.ts";
import { SECTIONS, unpack } from "./beam-model.ts";
import type { City } from "./beam-model.ts";
import { readDetail } from "./beam-detail.ts";
import { readStreets } from "./streets.ts";
import type { Loop } from "./streets.ts";

/** Metres on each side of a tile. */
export const TILE = 1000;
/** Metres between the points of a tile's own ground. */
const FINE = 10;
/** Bundles of files that are kept at a time, some 200 KB each. */
const KEPT = 48;

type Kind = "photo" | "far" | "block" | "detail" | "mid";
/** What a bundle called "tile" holds of each tile, one kind after the other: wherever one is wanted, so is the other. */
const PAIR: Kind[] = ["block", "far"];

/** An area's site.json. */
export interface AreaMeta {
  /** Latitude and longitude of its middle. */
  base: [number, number];
  /** The meridian that its map projection follows: its middle's unless told. */
  meridian?: number;
  /** Metres east to west and north to south. */
  size: [number, number];
  /** How far north of the middle of the whole map its middle lies, metres. */
  up: number;
  minM: number;
  maxM: number;
  /** Metres between the points of the coarse ground, which is always there: 50 unless told. */
  step?: number;
  /** Tiles on each side of a detail file: 1 unless told. */
  together?: number;
  /** Files of a kind on each side of a bundle, where the site has them in bundles (tools/kestrel_tools/bundles.py): first the 32-bit size of
   *  each, 0 for one that is not there, and then the files. "tile" stands for both kinds of PAIR. */
  bundles?: Partial<Record<Kind | "tile", number>>;
  /** The coarse ground is height.bin: deflated, each point as the step from the one above it, and that from the one to its left. */
  steps?: boolean;
  /** A digit for each tile, row by row from the north-west: 0 open sea, 1 without the sharpest photo, 2 with it, 3 with nothing but
   *  its share in the photo of 4 km. */
  kinds: string[];
}
/** Buildings and what stands among them, on one square of the map. */
export interface Part {
  /** Its middle. */
  x: number;
  y: number;
  /** Metres across which it spreads its positions. */
  span: number;
  city: City;
}
/** What one tile's file holds. */
export interface Block {
  part: Part;
  loops: Loop[];
  /** Heights in decimetres, FINE metres apart, from one step outside the tile's north-west corner. */
  heights: Int16Array;
  /** How much of each spot is water, 0 to 255, row by row. */
  shore: Uint8Array;
}

/** Metres east and north of a meridian and the equator on a transverse Mercator map of true scale along it (Snyder's series;
 *  better than a millimetre within 3 degrees). */
export function transverse(lat: number, lon: number, meridian: number): [x: number, y: number] {
  const R = 6378137,
    F = 1 / 298.257223563,
    ES = F * (2 - F),
    EP = ES / (1 - ES),
    DEG = Math.PI / 180;
  const phi = lat * DEG,
    s = Math.sin(phi),
    c = Math.cos(phi),
    t = Math.tan(phi);
  const n = R / Math.sqrt(1 - ES * s * s),
    T = t * t,
    C = EP * c * c,
    A = c * (lon - meridian) * DEG;
  const e4 = ES * ES,
    e6 = e4 * ES;
  const m =
    R *
    ((1 - ES / 4 - (3 * e4) / 64 - (5 * e6) / 256) * phi -
      ((3 * ES) / 8 + (3 * e4) / 32 + (45 * e6) / 1024) * Math.sin(2 * phi) +
      ((15 * e4) / 256 + (45 * e6) / 1024) * Math.sin(4 * phi) -
      ((35 * e6) / 3072) * Math.sin(6 * phi));
  return [
    n * (A + ((1 - T + C) * A ** 3) / 6 + ((5 - 18 * T + T * T + 72 * C - 58 * EP) * A ** 5) / 120),
    m + n * t * ((A * A) / 2 + ((5 - T + 9 * C + 4 * C * C) * A ** 4) / 24 + ((61 - 58 * T + T * T + 600 * C - 330 * EP) * A ** 6) / 720),
  ];
}

async function get(url: string) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Could not load ${url.split("/").pop()} (${response.status})`);
  return response;
}

/** city.bin: what shows from far off, in squares of 2 km: tall buildings, the blocks that stand in for landmarks, bridge decks and
 *  street lights. */
export async function readDistricts(packed: ArrayBuffer, [east, north]: [number, number]): Promise<Part[]> {
  const raw = await inflate(packed),
    count = new Uint32Array(raw, 0, 1)[0],
    wide = 2 + SECTIONS.length,
    heads = new Uint32Array(raw, 4, count * wide),
    side = 2 * TILE;
  let at = 4 + heads.byteLength;
  const parts = Array.from({ length: count }, (_, i) => {
    const [col, row, ...counts] = heads.subarray(i * wide, (i + 1) * wide);
    const { city, end } = unpack(raw, counts, at);
    at = end;
    return { x: (col + 0.5) * side - east / 2, y: north / 2 - (row + 0.5) * side, span: 2 * side, city };
  });
  if (at !== raw.byteLength) throw new Error("City data does not match its index");
  return parts;
}

/** block-RRCC.bin: the low buildings, trees, parked cars, traffic, ground and shore of a tile. */
export async function readBlock(packed: ArrayBuffer, x: number, y: number, tile: number): Promise<Block> {
  const raw = await inflate(packed),
    head = new Uint32Array(raw, 0, SECTIONS.length + 3),
    [moving, side, wet] = head.subarray(SECTIONS.length);
  const { city, end } = unpack(raw, head, head.byteLength);
  const loops = readStreets(new Uint16Array(raw, end, moving), x, y, tile * 1000);
  const heights = new Int16Array(raw.slice(end + 2 * moving, end + 2 * (moving + side * side)));
  if (heights.length !== side * side || end + 2 * (moving + side * side) + wet * wet !== raw.byteLength) throw new Error("Incomplete tile");
  // Each height is kept as the step from the one before it.
  for (let k = 0; k < heights.length; k++) if (k) heights[k] += heights[k % side ? k - 1 : k - side];
  return { part: { x, y, span: 2 * TILE, city }, loops, heights, shore: new Uint8Array(raw, end + 2 * (moving + side * side)) };
}

export class Area {
  declare name: string;
  declare path: string;
  declare meta: AreaMeta;
  declare coarse: Int16Array;
  /** Tiles east to west and north to south. */
  declare cols: number;
  declare rows: number;
  /** Metres between the points of the coarse ground. */
  declare step: number;
  /** The tiles' own ground, for those that are loaded, and how much of each spot there is water. */
  fine = new Map<number, Int16Array>();
  shores = new Map<number, Uint8Array>();
  private corner: [number, number];
  /** Bundles by their address, the latest last. */
  private kept = new Map<string, Promise<ArrayBuffer>>();

  static async read(name: string) {
    const path = `assets/beam/${name}/`;
    const meta = (await (await get(path + "site.json")).json()) as AreaMeta,
      data = await (await get(path + (meta.steps ? "height.bin" : "height.i16"))).arrayBuffer();
    return new Area(name, meta, meta.steps ? climbed(new Int16Array(await inflate(data)), meta.size[0] / meta.step! + 1) : new Int16Array(data));
  }
  constructor(name: string, meta: AreaMeta, coarse: Int16Array) {
    Object.assign(this, { name, path: `assets/beam/${name}/`, meta, coarse });
    [this.cols, this.rows] = meta.size.map((v) => v / TILE);
    this.step = meta.step ?? 50;
    if (coarse.length !== (meta.size[0] / this.step + 1) * (meta.size[1] / this.step + 1)) throw new Error("Incomplete terrain data");
    this.corner = transverse(...meta.base, meta.meridian ?? meta.base[1]);
  }

  /** Metres east and north of the middle for a latitude and longitude, inside the area or not. */
  place(lat: number, lon: number): [x: number, y: number] {
    const [x, y] = transverse(lat, lon, this.meta.meridian ?? this.meta.base[1]);
    return [x - this.corner[0], y - this.corner[1]];
  }
  /** The latitude and longitude of a point, place() the other way round: each step leaves a hundredth of the error. */
  where(x: number, y: number): [lat: number, lon: number] {
    let [lat, lon] = this.meta.base;
    for (let k = 0; k < 5; k++) {
      const [east, north] = this.place(lat, lon);
      lat += (y - north) / 110900;
      lon += (x - east) / (111320 * Math.cos((lat * Math.PI) / 180));
    }
    return [lat, lon];
  }
  has(x: number, y: number) {
    return Math.abs(x) < this.meta.size[0] / 2 && Math.abs(y) < this.meta.size[1] / 2;
  }
  /** The number of the tile at a column and row. */
  tile = (col: number, row: number) => row * this.cols + col;
  middle(tile: number): [x: number, y: number] {
    return [((tile % this.cols) + 0.5) * TILE - this.meta.size[0] / 2, this.meta.size[1] / 2 - (Math.floor(tile / this.cols) + 0.5) * TILE];
  }
  /** The tiles whose middles lie within so many metres of a point, east to west and north to south, row by row. */
  round(x: number, y: number, metres: number) {
    const [west, north] = [x + this.meta.size[0] / 2 - TILE / 2, this.meta.size[1] / 2 - TILE / 2 - y],
      tiles: number[] = [];
    const [left, right] = [Math.max(0, Math.ceil((west - metres) / TILE)), Math.min(this.cols - 1, Math.floor((west + metres) / TILE))];
    for (let row = Math.max(0, Math.ceil((north - metres) / TILE)); row <= Math.min(this.rows - 1, Math.floor((north + metres) / TILE)); row++)
      for (let col = left; col <= right; col++) tiles.push(this.tile(col, row));
    return tiles;
  }
  kind = (tile: number) => Number(this.meta.kinds[Math.floor(tile / this.cols)][tile % this.cols]);
  /** Whether a tile has files of its own. */
  built = (tile: number) => [1, 2].includes(this.kind(tile));
  /** What a tile's file of a kind is in: a file or a bundle of its own kind, or one of both kinds of PAIR. */
  private held(kind: Kind) {
    const { bundles } = this.meta,
      whole = bundles?.tile && PAIR.includes(kind) ? "tile" : kind;
    return { whole, n: bundles?.[whole] ?? 1 };
  }
  /** The address of a tile's file, or of the bundle that holds it. */
  file(kind: Kind, col: number, row: number) {
    const digits = Math.max(this.cols, this.rows) > 100 ? 3 : 2,
      { whole, n } = this.held(kind);
    [col, row] = [Math.floor(col / n), Math.floor(row / n)];
    return `${this.path}${whole}-${[row, col].map((v) => String(v).padStart(digits, "0")).join("")}.${whole === "tile" || whole === "block" || whole === "detail" ? "bin" : "avif"}`;
  }
  /** What a tile's file holds. Where the site has bundles, it is cut out of one, and the last few of those are kept: their other tiles are
   *  wanted next. */
  async load(kind: Kind, col: number, row: number): Promise<ArrayBuffer> {
    const url = this.file(kind, col, row),
      { whole, n } = this.held(kind),
      count = n * n * (whole === "tile" ? PAIR.length : 1);
    if (count === 1) return (await get(url)).arrayBuffer();
    const bundle = this.kept.get(url) ?? get(url).then((r) => r.arrayBuffer());
    this.kept.delete(url);
    this.kept.set(url, bundle); // the latest last
    if (this.kept.size > KEPT) this.kept.delete(this.kept.keys().next().value!);
    try {
      return cut(await bundle, count, (whole === "tile" ? PAIR.indexOf(kind) * n * n : 0) + (row % n) * n + (col % n));
    } catch (error) {
      this.kept.delete(url);
      throw error;
    }
  }
  /** The same as a picture that an image can show. */
  async picture(kind: Kind, col: number, row: number) {
    return new Blob([await this.load(kind, col, row)], { type: "image/avif" });
  }
  async block(tile: number) {
    const data = await this.load("block", tile % this.cols, Math.floor(tile / this.cols));
    const block = await readBlock(data, ...this.middle(tile), tile);
    this.fine.set(tile, block.heights);
    this.shores.set(tile, block.shore);
    return block;
  }
  /** A tile's roads and what stands about on it. */
  async detail(tile: number) {
    const n = this.meta.together ?? 1,
      [col, row] = [tile % this.cols, Math.floor(tile / this.cols)];
    const data = await this.load("detail", Math.floor(col / n), Math.floor(row / n));
    return readDetail(n > 1 ? cut(data, n * n, (row % n) * n + (col % n)) : data, ...this.middle(tile));
  }
  /** Forget a tile's own ground. */
  leave(tile: number) {
    this.fine.delete(tile);
    this.shores.delete(tile);
  }
  /** Whether a point lies on water, by the shore of its tile, or undefined where that is not loaded. */
  wet(x: number, y: number) {
    const [u, v] = [x + this.meta.size[0] / 2, this.meta.size[1] / 2 - y],
      own = this.shores.get(this.tile(Math.floor(u / TILE), Math.floor(v / TILE))),
      side = own && Math.sqrt(own.length);
    return side ? own[Math.floor(((v % TILE) / TILE) * side) * side + Math.floor(((u % TILE) / TILE) * side)] > 127 : undefined;
  }
  async districts() {
    return readDistricts(await (await get(this.path + "city.bin")).arrayBuffer(), this.meta.size);
  }

  /** Ground height in metres above NAVD 88, held at its edge value outside the area. */
  height(x: number, y: number) {
    const [width, height] = this.meta.size;
    const u = Math.max(0, Math.min(width, x + width / 2)),
      v = Math.max(0, Math.min(height, height / 2 - y));
    const col = Math.min(this.cols - 1, Math.floor(u / TILE)),
      row = Math.min(this.rows - 1, Math.floor(v / TILE)),
      own = this.fine.get(this.tile(col, row));
    return own ? between(own, TILE / FINE + 3, (u - col * TILE) / FINE + 1, (v - row * TILE) / FINE + 1) : between(this.coarse, width / this.step + 1, u / this.step, v / this.step);
  }
}

/** One of the files in a bundle of so many. */
function cut(data: ArrayBuffer, count: number, k: number) {
  const sizes = new Uint32Array(data, 0, count),
    from = sizes.subarray(0, k).reduce((sum, size) => sum + size, sizes.byteLength);
  if (!sizes[k]) throw new Error("Part of the map is missing");
  return data.slice(from, from + sizes[k]);
}

/** Heights from their steps, in place. */
function climbed(z: Int16Array, across: number) {
  for (let i = 0; i < z.length; i++) if (i % across) z[i] += z[i - 1];
  for (let i = across; i < z.length; i++) z[i] += z[i - across];
  return z;
}

/** Metres between four of a grid's points, which are in decimetres. */
function between(z: Int16Array, side: number, x: number, y: number) {
  const col = Math.min(side - 2, Math.floor(x)),
    row = Math.min(z.length / side - 2, Math.floor(y)),
    [dx, dy, i] = [x - col, y - row, row * side + col];
  return ((z[i] * (1 - dx) + z[i + 1] * dx) * (1 - dy) + (z[i + side] * (1 - dx) + z[i + side + 1] * dx) * dy) / 10;
}
