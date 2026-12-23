// KestrelBeam's city data and geometry. x is east, y north and z up, in metres from the middle of
// the square. tools/build_beam_city.py writes the packed file this reads.
import type { SiteMeta } from "./geography.ts";

/** Metres on each side of a square, unless its site.json gives another size. */
export const SIZE = 8000;
export type Vec3 = [number, number, number];

/** The sections of city.bin in file order, with the 16-bit words each record takes. */
const LAYOUT = { prisms: 4, rings: 1, points: 2, triangles: 3, trees: 4, lights: 3, cars: 4, decks: 2, deckPoints: 3 };
type Section = keyof typeof LAYOUT;
export type City = Record<Section, Uint16Array>;
/** A wide city also says how large it is and into how many photo tiles a side it is cut. */
export type CityMeta = SiteMeta & { counts: Record<Section, number>; size?: number; tiles?: number };

export function unpack(data: ArrayBuffer, counts: CityMeta["counts"], skip = 0): City {
  const city = {} as City;
  let at = skip / 2;
  for (const name of Object.keys(LAYOUT) as Section[]) {
    const words = counts[name] * LAYOUT[name];
    if ((at + words) * 2 > data.byteLength) throw new Error("Incomplete city data");
    city[name] = new Uint16Array(data, at * 2, words);
    at += words;
  }
  if (at * 2 !== data.byteLength) throw new Error("City data does not match its index");
  return city;
}

/** The low buildings, trees and cars on one photo tile of a wide city: a block-RC.bin (tools/split_beam_city.py), which starts
 *  with the count of each section in 32 bits. */
export function unpackBlock(data: ArrayBuffer): City {
  const names = Object.keys(LAYOUT) as Section[],
    counts = new Uint32Array(data, 0, names.length);
  return unpack(data, Object.fromEntries(names.map((name, i) => [name, counts[i]])) as CityMeta["counts"], counts.byteLength);
}

/** A ball round a place in the city, metres. */
export interface Ball {
  x: number;
  y: number;
  z: number;
  reach: number;
}
/** How soon a camera needs what is in a ball: the metres to it, which count half as much again to the side of the camera and
 *  double behind it. So what one looks at or flies towards comes first, and what one leaves behind goes first. */
export function apart({ eye, forward }: { eye: Vec3; forward: Vec3 }, { x, y, z, reach }: Ball) {
  const off: Vec3 = [x - eye[0], y - eye[1], z - eye[2]];
  return 1.5 * Math.hypot(...off) - 0.5 * dot(off, forward) - reach;
}

const metres = (q: number, size: number) => (q / 65535 - 0.5) * size;
const signed = (q: number) => (q << 16) >> 16; // decimetres are stored as signed 16-bit words

/** The outline and height of one building part, boat or stretch of bridge deck. */
export interface Footprint {
  /** Corners as [x, y] metres from the middle of the square. */
  ring: [x: number, y: number][];
  /** The outlines of its courtyards. */
  holes?: [x: number, y: number][][];
  /** Metres above NAVD 88. */
  base: number;
  top: number;
  /** How far a hipped roof climbs from the walls to the ridge, which is at top. 0 is a flat roof. */
  rise: number;
}
/** Everything solid in the city, for the simulators. KestrelBeam's treats a courtyard as solid. */
export function footprints(city: City, size = SIZE): Footprint[] {
  const out: Footprint[] = [];
  const xy = (words: Uint16Array, i: number): [number, number] => [metres(words[i], size), -metres(words[i + 1], size)];
  for (let i = 0, ring = 0, point = 0; i < city.prisms.length; i += 4) {
    const loops = city.prisms[i] & 0x7f,
      rise = (city.prisms[i] >> 8) & 0x7f;
    const [outline, ...holes] = Array.from({ length: loops }, () => {
      const start = point;
      point += city.rings[ring];
      return Array.from({ length: city.rings[ring++] }, (_, k) => xy(city.points, 2 * (start + k)));
    });
    out.push({
      ring: outline,
      ...(holes.length && { holes }),
      base: signed(city.prisms[i + 2]) / 10,
      top: (signed(city.prisms[i + 3]) + rise) / 10,
      rise: rise / 10,
    });
  }
  // Decks in stretches of up to 24 m, 1.6 m thick with 0.9 m parapets.
  for (let i = 0, at = 0; i < city.decks.length; i += 2) {
    const [n, width] = city.decks.subarray(i, i + 2);
    for (let k = 0; k + 1 < n; k += 3) {
      const end = Math.min(n - 1, k + 3);
      const [[ax, ay], [bx, by]] = [k, end].map((j) => xy(city.deckPoints, 3 * (at + j)));
      const heights = Array.from({ length: end - k + 1 }, (_, j) => signed(city.deckPoints[3 * (at + k + j) + 2]) / 10);
      const length = Math.hypot(bx - ax, by - ay);
      if (length < 1) continue;
      const [sx, sy] = [(-(by - ay) / length) * (width / 2), ((bx - ax) / length) * (width / 2)];
      out.push({
        ring: [[ax + sx, ay + sy], [bx + sx, by + sy], [bx - sx, by - sy], [ax - sx, ay - sy]],
        base: Math.min(...heights) - 1.6,
        top: Math.max(...heights) + 0.9,
        rise: 0,
      });
    }
    at += n;
  }
  return out.filter((p) => p.top - p.base > 0.2); // the simulator refuses a part with no height
}

/** Bytes per vertex: x, y (1/65535 of the square), z, wall base and top (dm), distance along the
 *  wall and its length (dm), wall direction (255 = flat roof) and a per-building seed (0 = concrete).
 *  A length of 0 marks a sloping face: the distance is then its pitch in hundredths of a radian. */
export const STRIDE = 16;
class Mesh {
  bytes = new ArrayBuffer(1 << 16);
  view = new DataView(this.bytes);
  count = 0;
  declare size: number;
  constructor(size: number) {
    this.size = size;
  }
  vertex(x: number, y: number, z: number, base: number, top: number, along: number, length: number, facing: number, seed: number) {
    if ((this.count + 1) * STRIDE > this.bytes.byteLength) {
      const grown = new ArrayBuffer(this.bytes.byteLength * 2);
      new Uint8Array(grown).set(new Uint8Array(this.bytes));
      this.bytes = grown;
      this.view = new DataView(grown);
    }
    // Written out one by one: this runs millions of times while the city is on screen.
    const o = STRIDE * this.count++,
      { view } = this;
    view.setUint16(o, x, true);
    view.setUint16(o + 2, y, true);
    view.setInt16(o + 4, z, true);
    view.setInt16(o + 6, base, true);
    view.setInt16(o + 8, top, true);
    view.setUint16(o + 10, Math.min(65535, along), true);
    view.setUint16(o + 12, Math.min(65535, length), true);
    view.setUint8(o + 14, facing);
    view.setUint8(o + 15, seed);
  }
  /** Direction a wall from a to b faces, in 1/254 turns from east. */
  facing(a: number[], b: number[]) {
    return Math.round(((Math.atan2(a[0] - b[0], a[1] - b[1]) / (2 * Math.PI) + 1) % 1) * 254);
  }
  /** A wall from a to b (packed x, y) between two heights at each end. */
  wall(a: number[], b: number[], low: number[], high: number[], seed: number) {
    const east = ((b[0] - a[0]) * this.size) / 65535,
      north = ((a[1] - b[1]) * this.size) / 65535;
    const length = Math.round(Math.hypot(east, north) * 10);
    if (!length) return;
    const facing = this.facing(a, b);
    const corner = (end: number, up: boolean) =>
      this.vertex(...(end ? b : a) as [number, number], (up ? high : low)[end], low[end], high[end], end * length, length, facing, seed);
    corner(0, false), corner(1, false), corner(1, true);
    corner(0, false), corner(1, true), corner(0, true);
  }
}

/** A hipped roof over four corners, given anticlockwise as seen from above. */
function hip(mesh: Mesh, corners: number[][], base: number, eave: number, rise: number, seed: number) {
  const span = (a: number[], b: number[]) => Math.hypot(b[0] - a[0], b[1] - a[1]);
  // Start on a long side, so the ridge runs from the middle of one short side towards the other.
  const [a, b, c, d] = span(corners[0], corners[1]) >= span(corners[1], corners[2]) ? corners : [...corners.slice(1), corners[0]];
  const long = span(a, b),
    short = span(b, c);
  const mix = (p: number[], q: number[], t: number) => p.map((v, i) => v + (q[i] - v) * t);
  const inset = Math.min(0.5, (0.5 * short) / long);
  const west = mix(a, d, 0.5),
    east = mix(b, c, 0.5);
  const [r, s] = [mix(west, east, inset), mix(west, east, 1 - inset)];
  const pitch = Math.round(100 * Math.atan2(rise / 10, (short / 2) * (mesh.size / 65535)));
  for (const [from, to, face] of [[a, b, [a, b, s, a, s, r]], [b, c, [b, c, s]], [c, d, [c, d, r, c, r, s]], [d, a, [d, a, r]]] as [number[], number[], number[][]][]) {
    const facing = mesh.facing(from, to);
    for (const p of face) {
      const ridge = p === r || p === s;
      mesh.vertex(Math.round(p[0]), Math.round(p[1]), ridge ? eave + rise : eave, base, eave, pitch, 0, facing, seed);
    }
  }
}

/** Where the rings, points and triangle corners of each prism start, three numbers a prism. */
export function starts(city: City) {
  const out = new Uint32Array((city.prisms.length / 4) * 3);
  let [ring, point, triangle] = [0, 0, 0];
  for (let i = 0, k = 0; i < city.prisms.length; i += 4) {
    out[k++] = ring;
    out[k++] = point;
    out[k++] = triangle;
    for (const end = ring + (city.prisms[i] & 0x7f); ring < end; ring++) point += city.rings[ring];
    triangle += 3 * city.prisms[i + 1];
  }
  return out;
}

/** A square block of the city: its buildings, the tall ones first. */
export interface Plot {
  /** Its middle, and how far its buildings reach from there. */
  x: number;
  y: number;
  reach: number;
  prisms: number[];
  /** How many of them stand over 14 m, and so show from far off. */
  tall: number;
}
/** The buildings one sees, sorted into square blocks of `cell` metres. */
export function plots(city: City, size: number, cell: number): Plot[] {
  const from = starts(city),
    across = Math.ceil(size / cell),
    found = new Map<number, Plot>();
  const high = (k: number) => signed(city.prisms[4 * k + 3]) - signed(city.prisms[4 * k + 2]);
  for (let k = 0; k < city.prisms.length / 4; k++) {
    if (city.prisms[4 * k] & 0x80) continue;
    const at = 2 * from[3 * k + 1];
    const [col, row] = [0, 1].map((axis) => Math.min(across - 1, Math.floor(((city.points[at + axis] / 65535) * size) / cell)));
    const key = row * across + col;
    if (!found.has(key)) found.set(key, { x: (col + 0.5) * cell - size / 2, y: size / 2 - (row + 0.5) * cell, reach: cell * 0.8, prisms: [], tall: 0 });
    found.get(key)!.prisms.push(k);
  }
  for (const plot of found.values()) {
    plot.prisms.sort((a, b) => high(b) - high(a));
    plot.tall = plot.prisms.findIndex((k) => high(k) <= 140);
    if (plot.tall < 0) plot.tall = plot.prisms.length;
  }
  return [...found.values()];
}

/** What stands over any point of the city, landmarks included, found through cells of 50 m. */
export class Blocks {
  cells = new Map<number, number[]>();
  declare city: City;
  declare size: number;
  declare from: Uint32Array;
  constructor(city: City, size: number, from = starts(city)) {
    Object.assign(this, { city, size, from });
    for (let k = 0; k < city.prisms.length / 4; k++) {
      const [x, y] = [0, 1].map((axis) => {
        let [low, high] = [65535, 0];
        for (let i = from[3 * k + 1]; i < from[3 * k + 1] + city.rings[from[3 * k]]; i++) {
          low = Math.min(low, city.points[2 * i + axis]);
          high = Math.max(high, city.points[2 * i + axis]);
        }
        return [low, high].map((q) => Math.floor(((q / 65535) * size) / 50));
      });
      for (let row = y[0]; row <= y[1]; row++)
        for (let col = x[0]; col <= x[1]; col++) {
          const key = row * 4096 + col;
          if (!this.cells.has(key)) this.cells.set(key, []);
          this.cells.get(key)!.push(k);
        }
    }
  }
  /** Base and top of each part over a point, in metres. */
  parts(x: number, y: number): [base: number, top: number][] {
    const { city, size, from } = this;
    const [u, v] = [x / size + 0.5, 0.5 - y / size].map((share) => share * 65535);
    const found = this.cells.get(Math.floor((v / 65535) * (size / 50)) * 4096 + Math.floor((u / 65535) * (size / 50))) ?? [];
    return found.flatMap((k): [number, number][] => {
      const first = from[3 * k + 1],
        n = city.rings[from[3 * k]];
      let inside = false;
      for (let i = first, j = first + n - 1; i < first + n; j = i++) {
        const [ax, ay, bx, by] = [city.points[2 * i], city.points[2 * i + 1], city.points[2 * j], city.points[2 * j + 1]];
        if (ay > v !== by > v && u < ((bx - ax) * (v - ay)) / (by - ay) + ax) inside = !inside;
      }
      return inside ? [[signed(city.prisms[4 * k + 2]) / 10, (signed(city.prisms[4 * k + 3]) + ((city.prisms[4 * k] >> 8) & 0x7f)) / 10]] : [];
    });
  }
}

/** A city's bridge decks and piers without its buildings. */
export const bridges = (city: City): City => ({ ...city, prisms: city.prisms.subarray(0, 0) });

/** Every building, bridge deck and bridge pier as one list of triangles, or only some of the buildings. */
export function cityMesh(city: City, ground: (x: number, y: number) => number, size = SIZE, some?: number[], from = starts(city)) {
  const mesh = new Mesh(size);
  const all = city.prisms.length / 4;
  /** The survey gives a building on a slope one level foot. Its walls go on down to the lowest ground round it. */
  const footing = (base: number, corners: number[][]) => {
    const around = corners.flatMap(([x, y], k) => {
      const [u, v] = corners[(k + 1) % corners.length];
      return [0, 0.5].map((f) => 10 * ground(metres(x + (u - x) * f, size), -metres(y + (v - y) * f, size)));
    });
    // A part that starts 2 m above all the ground round it stands on another part.
    return base > Math.max(...around) + 20 ? base : Math.min(base, Math.floor(Math.min(...around)) - 2);
  };
  for (let j = 0; j < (some ? some.length : all); j++) {
    const which = some ? some[j] : j,
      i = 4 * which;
    let [ring, point, triangle] = from.subarray(3 * which, 3 * which + 3);
    const [head, faces] = city.prisms.subarray(i, i + 2);
    const loops = head & 0x7f,
      rise = (head >> 8) & 0x7f; // a hipped roof, in decimetres; the top bit marks walls without windows
    // This stands in for a landmark in the simulator. The landmark's own model is what one sees.
    if (head & 0x80) continue;
    const top = signed(city.prisms[i + 3]);
    const first = point;
    const at = (k: number) => [city.points[2 * k], city.points[2 * k + 1]];
    const base = footing(signed(city.prisms[i + 2]), Array.from({ length: city.rings[ring] }, (_, k) => at(point + k)));
    // The podium and tower of one building start at nearly the same corner, but may differ in style.
    const seed = head >> 15 ? 0 : 1 + (((city.points[2 * first] * 73856093) ^ (city.points[2 * first + 1] * 19349663)) >>> 0) % 255;
    // A parapet runs round every flat roof above two storeys.
    const edge = seed && !rise && top - base > 65 ? top + 9 : top;
    for (let r = 0; r < loops; r++) {
      const n = city.rings[ring++];
      // Rows run south, so a ring that is counter-clockwise in the file is clockwise on the ground.
      for (let k = 0; k < n; k++) mesh.wall(at(point + ((k + 1) % n)), at(point + k), [base, base], [edge, edge], seed);
      point += n;
    }
    if (rise) hip(mesh, [0, 1, 2, 3].map((k) => at(first + 3 - k)), base, top, rise, seed);
    for (let k = 0; k < faces * 3; k++) {
      const [x, y] = at(first + city.triangles[triangle++]);
      mesh.vertex(x, y, top, base, top, 0, 0, 255, seed);
    }
  }
  for (let i = 0, at = 0; i < (some ? 0 : city.decks.length); i += 2) {
    const [n, width] = city.decks.subarray(i, i + 2);
    const line = Array.from({ length: n }, (_, k) => {
      const [x, y, z] = city.deckPoints.subarray(3 * (at + k), 3 * (at + k) + 3);
      return [x, y, signed(z)];
    });
    at += n;
    const half = ((width / 2) * 65535) / size;
    const sides = line.map(([x, y], k) => {
      const [p, q] = [line[Math.max(0, k - 1)], line[Math.min(n - 1, k + 1)]];
      const d = Math.hypot(q[0] - p[0], q[1] - p[1]) || 1;
      const sx = ((q[1] - p[1]) / d) * half,
        sy = ((q[0] - p[0]) / d) * half;
      const inside = (v: number) => Math.max(0, Math.min(65535, Math.round(v)));
      return [[inside(x - sx), inside(y + sy)], [inside(x + sx), inside(y - sy)]];
    });
    for (let k = 0; k + 1 < n; k++) {
      const [a, b] = sides[k],
        [d, c] = sides[k + 1];
      const [z, w] = [line[k][2], line[k + 1][2]];
      // The top carries its own coordinates for lane markings: metres along, and across from the
      // right edge (plus 0.1). Its wall height holds the width of the deck.
      const step = 80 * (k % 100);
      for (const [p, h, along, across] of [[a, z, 0, 1], [b, z, 0, 1 + 10 * width], [c, w, 80, 1 + 10 * width], [a, z, 0, 1], [c, w, 80, 1 + 10 * width], [d, w, 80, 1]] as [number[], number, number, number][])
        mesh.vertex(p[0], p[1], h, h - 10 * width, h, step + along, across, 255, 0);
      for (const [p, h] of [[a, z], [b, z], [c, w], [a, z], [c, w], [d, w]] as [number[], number][])
        mesh.vertex(p[0], p[1], h - 16, h - 16, h, 314, 0, 0, 0);
      mesh.wall(a, d, [z - 16, w - 16], [z + 9, w + 9], 0);
      mesh.wall(c, b, [w - 16, z - 16], [w + 9, z + 9], 0);
      if (k % 5 !== 2 || width < 8) continue;
      const floor = Math.round(ground(metres(line[k][0], size), -metres(line[k][1], size)) * 10) - 10;
      if (z - floor < 60) continue;
      const pier = [[a, 0.55, -1], [a, 0.55, 1], [b, 0.55, -1], [b, 0.55, 1]].map(([side, reach, along]) => {
        const s = side as number[];
        const [dx, dy] = [s[0] - line[k][0], s[1] - line[k][1]];
        return [0, 1].map((axis) =>
          Math.max(0, Math.min(65535, Math.round(line[k][axis] + [dx, dy][axis] * (reach as number) + ([dy, -dx][axis] * (along as number) * 1.2) / (width / 2)))));
      });
      const spin = (pier[1][0] - pier[0][0]) * (pier[2][1] - pier[0][1]) - (pier[1][1] - pier[0][1]) * (pier[2][0] - pier[0][0]);
      if (spin > 0) pier.reverse();
      for (let s = 0; s < 4; s++) mesh.wall(pier[s], pier[(s + 1) % 4], [floor, floor], [z - 16, z - 16], 0);
    }
  }
  return { data: new Uint8Array(mesh.bytes, 0, mesh.count * STRIDE), count: mesh.count };
}

/** Unit vector to the sun over San Diego at a local solar hour, for a day in mid April or late August. */
export function sunAt(hour: number): Vec3 {
  const lat = (32.7089 * Math.PI) / 180,
    tilt = (10 * Math.PI) / 180,
    turn = ((hour - 12) * Math.PI) / 12;
  return [
    -Math.cos(tilt) * Math.sin(turn),
    Math.cos(lat) * Math.sin(tilt) - Math.sin(lat) * Math.cos(tilt) * Math.cos(turn),
    Math.sin(lat) * Math.sin(tilt) + Math.cos(lat) * Math.cos(tilt) * Math.cos(turn),
  ];
}

export const cross = (a: Vec3, b: Vec3): Vec3 => [
  a[1] * b[2] - a[2] * b[1],
  a[2] * b[0] - a[0] * b[2],
  a[0] * b[1] - a[1] * b[0],
];
export const dot = (a: Vec3, b: Vec3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];

/** Column-major matrix that maps a square of ground, as the sun sees it, onto a shadow map. The
 *  depth always spans the whole city, so buildings outside the square still cast into it. */
export function sunMatrix(sun: Vec3, minZ: number, maxZ: number, middle = [0, 0], half = SIZE / 2, size = SIZE) {
  const flat = Math.hypot(sun[0], sun[1]) || 1;
  const right: Vec3 = [-sun[1] / flat, sun[0] / flat, 0];
  const axes = [right, cross(sun, right), sun.map((v) => -v) as Vec3];
  const box = ([cx, cy]: number[], h: number) =>
    [cx - h, cx + h].flatMap((x) => [cy - h, cy + h].flatMap((y) => [minZ, maxZ].map((z): Vec3 => [x, y, z])));
  const near = box(middle, half),
    all = box([0, 0], size / 2);
  const m = new Float32Array(16);
  axes.forEach((axis, row) => {
    const reach = (row === 2 ? all : near).map((c) => dot(axis, c));
    const lo = Math.min(...reach),
      hi = Math.max(...reach);
    axis.forEach((v, col) => (m[4 * col + row] = (2 * v) / (hi - lo)));
    m[12 + row] = -(hi + lo) / (hi - lo);
  });
  m[15] = 1;
  return m;
}
