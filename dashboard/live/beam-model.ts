// KestrelBeam's city data and geometry. x is east, y north and z up, in metres from the middle of
// the square. tools/build_beam_city.py writes the packed file this reads.
import type { SiteMeta } from "./geography.ts";

export const SIZE = 5000;
export type Vec3 = [number, number, number];

/** The sections of city.bin in file order, with the 16-bit words each record takes. */
const LAYOUT = { prisms: 4, rings: 1, points: 2, triangles: 3, trees: 4, lights: 3, decks: 2, deckPoints: 3 };
type Section = keyof typeof LAYOUT;
export type City = Record<Section, Uint16Array>;
export type CityMeta = SiteMeta & { counts: Record<Section, number> };

export function unpack(data: ArrayBuffer, counts: CityMeta["counts"]): City {
  const city = {} as City;
  let at = 0;
  for (const name of Object.keys(LAYOUT) as Section[]) {
    const words = counts[name] * LAYOUT[name];
    if ((at + words) * 2 > data.byteLength) throw new Error("Incomplete city data");
    city[name] = new Uint16Array(data, at * 2, words);
    at += words;
  }
  if (at * 2 !== data.byteLength) throw new Error("City data does not match its index");
  return city;
}

const metres = (q: number) => (q / 65535 - 0.5) * SIZE;
const signed = (q: number) => (q << 16) >> 16; // decimetres are stored as signed 16-bit words

/** Bytes per vertex: x, y (1/65535 of the square), z, wall base and top (dm), distance along the
 *  wall and its length (dm), wall direction (255 = roof) and a per-building seed (0 = concrete). */
export const STRIDE = 16;
class Mesh {
  bytes = new ArrayBuffer(1 << 20);
  view = new DataView(this.bytes);
  count = 0;
  vertex(x: number, y: number, z: number, base: number, top: number, along: number, length: number, facing: number, seed: number) {
    if ((this.count + 1) * STRIDE > this.bytes.byteLength) {
      const grown = new ArrayBuffer(this.bytes.byteLength * 2);
      new Uint8Array(grown).set(new Uint8Array(this.bytes));
      this.bytes = grown;
      this.view = new DataView(grown);
    }
    const o = STRIDE * this.count++;
    [x, y].forEach((v, i) => this.view.setUint16(o + 2 * i, v, true));
    [z, base, top].forEach((v, i) => this.view.setInt16(o + 4 + 2 * i, v, true));
    [along, length].forEach((v, i) => this.view.setUint16(o + 10 + 2 * i, Math.min(65535, v), true));
    this.view.setUint8(o + 14, facing);
    this.view.setUint8(o + 15, seed);
  }
  /** A wall from a to b (packed x, y) between two heights at each end. */
  wall(a: number[], b: number[], low: number[], high: number[], seed: number) {
    const east = ((b[0] - a[0]) * SIZE) / 65535,
      north = ((a[1] - b[1]) * SIZE) / 65535;
    const length = Math.round(Math.hypot(east, north) * 10);
    if (!length) return;
    const facing = Math.round(((Math.atan2(-east, north) / (2 * Math.PI) + 1) % 1) * 254);
    const corner = (end: number, up: boolean) =>
      this.vertex(...(end ? b : a) as [number, number], (up ? high : low)[end], low[end], high[end], end * length, length, facing, seed);
    corner(0, false), corner(1, false), corner(1, true);
    corner(0, false), corner(1, true), corner(0, true);
  }
}

/** Every building, bridge deck and bridge pier as one list of triangles. */
export function cityMesh(city: City, ground: (x: number, y: number) => number) {
  const mesh = new Mesh();
  let ring = 0,
    point = 0,
    triangle = 0;
  for (let i = 0; i < city.prisms.length; i += 4) {
    const [head, faces] = city.prisms.subarray(i, i + 2);
    const loops = head & 0x7fff; // the top bit marks walls without windows
    const base = signed(city.prisms[i + 2]),
      top = signed(city.prisms[i + 3]);
    const first = point;
    const at = (k: number) => [city.points[2 * k], city.points[2 * k + 1]];
    // The podium and tower of one building start at nearly the same corner, but may differ in style.
    const seed = head >> 15 ? 0 : 1 + (((city.points[2 * first] * 73856093) ^ (city.points[2 * first + 1] * 19349663)) >>> 0) % 255;
    for (let r = 0; r < loops; r++) {
      const n = city.rings[ring++];
      // Rows run south, so a ring that is counter-clockwise in the file is clockwise on the ground.
      for (let k = 0; k < n; k++) mesh.wall(at(point + ((k + 1) % n)), at(point + k), [base, base], [top, top], seed);
      point += n;
    }
    for (let k = 0; k < faces * 3; k++) {
      const [x, y] = at(first + city.triangles[triangle++]);
      mesh.vertex(x, y, top, base, top, 0, 0, 255, seed);
    }
  }
  for (let i = 0, at = 0; i < city.decks.length; i += 2) {
    const [n, width] = city.decks.subarray(i, i + 2);
    const line = Array.from({ length: n }, (_, k) => {
      const [x, y, z] = city.deckPoints.subarray(3 * (at + k), 3 * (at + k) + 3);
      return [x, y, signed(z)];
    });
    at += n;
    const half = ((width / 2) * 65535) / SIZE;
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
      for (const drop of [0, 16])
        for (const [p, h] of [[a, z], [b, z], [c, w], [a, z], [c, w], [d, w]] as [number[], number][])
          mesh.vertex(p[0], p[1], h - drop, h - 16, h, 0, 0, drop ? 254 : 255, 0);
      mesh.wall(a, d, [z - 16, w - 16], [z + 9, w + 9], 0);
      mesh.wall(c, b, [w - 16, z - 16], [w + 9, z + 9], 0);
      if (k % 5 !== 2 || width < 8) continue;
      const floor = Math.round(ground(metres(line[k][0]), -metres(line[k][1])) * 10) - 10;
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

/** Column-major matrix that maps the whole square, as the sun sees it, onto the shadow map. */
export function sunMatrix(sun: Vec3, minZ: number, maxZ: number) {
  const flat = Math.hypot(sun[0], sun[1]) || 1;
  const right: Vec3 = [-sun[1] / flat, sun[0] / flat, 0];
  const axes = [right, cross(sun, right), sun.map((v) => -v) as Vec3];
  const h = SIZE / 2;
  const corners = [-h, h].flatMap((x) => [-h, h].flatMap((y) => [minZ, maxZ].map((z): Vec3 => [x, y, z])));
  const m = new Float32Array(16);
  axes.forEach((axis, row) => {
    const reach = corners.map((c) => dot(axis, c));
    const lo = Math.min(...reach),
      hi = Math.max(...reach);
    axis.forEach((v, col) => (m[4 * col + row] = (2 * v) / (hi - lo)));
    m[12 + row] = -(hi + lo) / (hi - lo);
  });
  m[15] = 1;
  return m;
}
