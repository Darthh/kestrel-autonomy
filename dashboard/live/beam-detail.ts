// What KestrelBeam shows of a tile from close by: its roads with their lanes, what stands about, barriers and freeway signs.
// tools/build_beam_detail.py writes the files.
import { inflate, MARK_STRIDE } from "./landmarks.ts";

/** Metres across which a tile spreads its positions, and metres on each side of it. */
const SPAN = 2000,
  TILE = 1000;
/** The kinds of surface that the page needs to know (tools/beam_roads.py). */
const STALLS = 2,
  FREEWAY = 9,
  RUNWAY = 11,
  BAR = 14;
/** A ribbon on a bridge has this in its code. */
const RAISED = 1024;
/** Metres after which the pattern along a road repeats, and between the cars on a lane of a freeway. */
const CYCLE = 780.288,
  GAP = CYCLE / 16;
/** Metres a side of the squares that what stands about is sorted into. */
export const CELL = 250;
/** Words of a ribbon, of a point, of a thing and of a barrier's point. */
const RIBBON = 5,
  POINT = 2,
  THING = 6,
  RAIL = 3,
  WIRE = 7;

/** A green sign over a freeway. */
export interface Board {
  x: number;
  y: number;
  z: number;
  /** The way the traffic drives, radians from east. */
  turn: number;
  exit: string;
  text: string[];
  /** How wide the road is, metres. */
  wide: number;
}
/** Things of one kind in one square of a tile. */
export interface Stand {
  prop: number;
  /** The middle of the square. */
  x: number;
  y: number;
  /** The first of them in `things`, and how many there are. */
  first: number;
  count: number;
}
export interface Detail {
  /** Corners of the triangles that car parks cover. */
  areas: Uint16Array;
  ribbons: Uint16Array;
  points: Uint16Array;
  /** Decimetres of height for each point of the freeways on bridges. */
  levels: Uint16Array;
  /** Five numbers each: east, north, height, heading and scale. */
  things: Float32Array;
  stands: Stand[];
  /** Barriers as points of east, north and height. */
  walls: Float32Array[];
  /** Seven numbers for each span of wire: east, north and ground height of its two ends, and 1 between pylons. */
  wires: Float32Array;
  boards: Board[];
}

/** detail-RRCC.bin of the tile round (x, y). */
export async function readDetail(packed: ArrayBuffer, x: number, y: number): Promise<Detail> {
  const raw = await inflate(packed),
    counts = new Uint32Array(raw, 0, 9);
  let at = counts.byteLength;
  const words = (n: number) => {
    if (at + 2 * n > raw.byteLength) throw new Error("Incomplete detail");
    at += 2 * n;
    return new Uint16Array(raw, at - 2 * n, n);
  };
  const [areas, ribbons, points, levels, placed, lengths, rail, hung] = [POINT, RIBBON, POINT, 1, THING, 1, RAIL, WIRE].map((width, i) => words(counts[i] * width));
  const boards = JSON.parse(new TextDecoder().decode(new Uint8Array(raw, at))) as Board[];
  if (at + counts[8] !== raw.byteLength) throw new Error("Detail does not match its index");
  const east = (q: number) => x + (q / 65535 - 0.5) * SPAN,
    north = (q: number) => y - (q / 65535 - 0.5) * SPAN,
    height = (q: number) => ((q << 16) >> 16) / 10;
  const things = new Float32Array(5 * counts[4]),
    stands: Stand[] = [];
  let last = NaN;
  for (let i = 0; i < counts[4]; i++) {
    const [prop, u, v, z, turn, scale] = placed.subarray(THING * i, THING * (i + 1));
    things.set([east(u), north(v), height(z), (turn / 65536) * 2 * Math.PI, scale / 256], 5 * i);
    const [middleX, middleY] = [things[5 * i], things[5 * i + 1]].map((v) => (Math.floor(v / CELL) + 0.5) * CELL),
      key = prop + 1000 * middleX + middleY; // the builder sorted them by square, then by kind
    if (key !== last) stands.push({ prop, x: middleX, y: middleY, first: i, count: 0 });
    last = key;
    stands.at(-1)!.count++;
  }
  let first = 0;
  const walls = Array.from(lengths, (n) => {
    const line = new Float32Array(3 * n);
    for (let k = 0; k < n; k++, first++) line.set([east(rail[RAIL * first]), north(rail[RAIL * first + 1]), height(rail[RAIL * first + 2])], 3 * k);
    return line;
  });
  const wires = Float32Array.from(hung, (q, i) => [east, north, height, east, north, height, Number][i % WIRE](q));
  return { areas, ribbons, points, levels, things, stands, walls, wires, boards };
}

/** Numbers of a ribbon's vertex: east and north of the tile's middle in metres, metres to the right of its line and along it, its
 *  direction from east, and its code. */
export const TRACE = 6;
/** The code of a car park's ground: a service road that reaches further than any. */
const PARK = 3 + 16 * 7 + 128 * 7;
/** A tile's car parks and ribbons as triangles, in the order they are painted, as seen from above. Those from corner `raised` on
 *  are on bridges. */
export function ribbonMesh({ areas, ribbons, points }: Pick<Detail, "areas" | "ribbons" | "points">) {
  const corners = areas.length / POINT;
  let segments = 0,
    raised = corners;
  for (let i = 0; i < ribbons.length; i += RIBBON) {
    segments += Math.max(0, ribbons[i] - 1);
    if (ribbons[i + 1] < RAISED) raised = corners + 6 * segments;
  }
  const out = new Float32Array((corners + segments * 6) * TRACE);
  let point = 0,
    o = 0;
  for (; o < corners * TRACE; o += TRACE) {
    const k = (o / TRACE) * POINT;
    out.set([(areas[k] / 65535 - 0.5) * SPAN, (0.5 - areas[k + 1] / 65535) * SPAN, 0, 0, 0, PARK], o);
  }
  for (let i = 0; i < ribbons.length; i += RIBBON) {
    const [n, code, left, right, start] = ribbons.subarray(i, i + RIBBON),
      kind = code & 15;
    // Paint goes on for a little beyond its edge, where the shader draws the gutter and smooths the edge.
    const beyond = kind >= BAR || kind === STALLS ? 0 : kind === RUNWAY ? 1 : 2.2;
    const line = Array.from({ length: n }, (_, k) => [(points[POINT * (point + k)] / 65535 - 0.5) * SPAN, (0.5 - points[POINT * (point + k) + 1] / 65535) * SPAN]);
    point += n;
    const angles: number[] = [];
    for (let k = 0; k + 1 < n; k++) {
      const a = Math.atan2(line[k + 1][1] - line[k][1], line[k + 1][0] - line[k][0]);
      angles.push(k ? a + Math.round((angles[k - 1] - a) / (2 * Math.PI)) * 2 * Math.PI : a);
    }
    let along = start / 80;
    /** The two edges at a point, on the line that halves the bend there. */
    const edge = (k: number) => {
      const [a, b] = [angles[Math.max(0, k - 1)], angles[Math.min(n - 2, k)]],
        half = Math.max(0.6, Math.cos((b - a) / 2)),
        turn = (a + b) / 2;
      const [rx, ry] = [Math.sin(turn) / half, -Math.cos(turn) / half];
      return { turn, sides: [-(left / 50 + beyond), right / 50 + beyond].map((off) => [line[k][0] + rx * off, line[k][1] + ry * off, off]) };
    };
    for (let k = 0; k + 1 < n; k++) {
      const [p, q] = [edge(k), edge(k + 1)],
        next = along + Math.hypot(line[k + 1][0] - line[k][0], line[k + 1][1] - line[k][1]);
      const corner = ({ turn, sides }: typeof p, side: number, s: number) => {
        out.set([...sides[side], s, turn, code], o);
        o += TRACE;
      };
      corner(p, 0, along), corner(p, 1, along), corner(q, 1, next);
      corner(p, 0, along), corner(q, 1, next), corner(q, 0, next);
      along = next;
    }
  }
  return { mesh: out, raised };
}

/** Repeatable randomness from 0 to 1. */
const chance = (a: number, b: number, c = 0) => {
  const v = Math.sin(a * 12.9898 + b * 78.233 + c * 37.719) * 43758.5453;
  return v - Math.floor(v);
};
/** A line of a ribbon with the metres along it at each point, in metres of the area. */
function* lines({ ribbons, points }: Pick<Detail, "ribbons" | "points">, x: number, y: number) {
  let first = 0;
  for (let i = 0; i < ribbons.length; i += RIBBON) {
    const [n, code, , right, start] = ribbons.subarray(i, i + RIBBON);
    yield {
      code,
      right: right / 50,
      start: start / 80,
      n,
      line: () => {
        const at = first - n,
          xy = new Float32Array(2 * n),
          along = new Float32Array(n);
        for (let k = 0; k < n; k++) {
          xy[2 * k] = x + (points[POINT * (at + k)] / 65535 - 0.5) * SPAN;
          xy[2 * k + 1] = y - (points[POINT * (at + k) + 1] / 65535 - 0.5) * SPAN;
          along[k] = k ? along[k - 1] + Math.hypot(xy[2 * k] - xy[2 * k - 2], xy[2 * k + 1] - xy[2 * k - 1]) : 0;
        }
        return { xy, along };
      },
      after: (first += n),
    };
  }
}

/** Cars in the marked places of the car parks on the tile round (x, y): east, north, height, heading and a number for the looks
 *  of each, below 0 as they are parked, sorted by square. Which places are taken is made up. */
export function lots(detail: Pick<Detail, "ribbons" | "points">, x: number, y: number, height: (x: number, y: number) => number) {
  const wide = CYCLE / 288, // tools/build_beam_detail.py marks them so
    squares = new Map<number, number[]>();
  for (const { code, right, line } of lines(detail, x, y)) {
    if ((code & 15) !== STALLS) continue;
    const { xy, along } = line();
    for (let k = 0, at = wide / 2; at < along[along.length - 1]; at += wide) {
      while (along[k + 1] < at) k++;
      const share = (at - along[k]) / (along[k + 1] - along[k]),
        a = Math.atan2(xy[2 * k + 3] - xy[2 * k + 1], xy[2 * k + 2] - xy[2 * k]);
      const px = xy[2 * k] + (xy[2 * k + 2] - xy[2 * k]) * share + Math.sin(a) * (right / 2),
        py = xy[2 * k + 1] + (xy[2 * k + 3] - xy[2 * k + 1]) * share - Math.cos(a) * (right / 2);
      const luck = chance(Math.round(px), Math.round(py));
      if (luck > 0.62 || Math.abs(px - x) > TILE / 2 || Math.abs(py - y) > TILE / 2) continue;
      const square = Math.floor(px / CELL) * 1000 + Math.floor(py / CELL);
      if (!squares.has(square)) squares.set(square, []);
      squares.get(square)!.push(px, py, height(px, py), a + (luck < 0.45 ? Math.PI / 2 : -Math.PI / 2), -1 - 1000 * luck);
    }
  }
  const places = new Float32Array([...squares.values()].flat()),
    stands: Omit<Stand, "prop">[] = [];
  let first = 0;
  for (const [square, some] of squares) {
    const row = ((square % 1000) + 1500) % 1000 - 500; // the northern square's number, which may be below 0
    stands.push({ x: ((square - row) / 1000 + 0.5) * CELL, y: (row + 0.5) * CELL, first, count: some.length / 5 });
    first += some.length / 5;
  }
  return { places, stands };
}

/** A stretch of freeway for traffic: east, north and height of its points, metres along it at each, and its lanes. */
export interface Stream {
  points: Float32Array;
  along: Float32Array;
  start: number;
  lanes: number;
}
export function streams(detail: Pick<Detail, "ribbons" | "points" | "levels">, x: number, y: number, height: (x: number, y: number) => number): Stream[] {
  const found: Stream[] = [];
  let level = 0;
  for (const { code, start, n, line } of lines(detail, x, y)) {
    if ((code & 15) !== FREEWAY) continue;
    const { xy, along } = line(),
      points = new Float32Array(3 * n);
    for (let k = 0; k < n; k++) points.set([xy[2 * k], xy[2 * k + 1], code >= RAISED ? ((detail.levels[level++] << 16) >> 16) / 10 : height(xy[2 * k], xy[2 * k + 1])], 3 * k);
    found.push({ points, along, start, lanes: (code >> 4) & 7 });
  }
  return found;
}
/** The traffic on a freeway at a time, on the tile round (x, y): calls `put` with east, north, height, heading, a number for the
 *  looks of each vehicle and whether it is a lorry. The metres that freeways count run on from tile to tile, so vehicles do too. */
export function drive({ points, along, start, lanes }: Stream, seconds: number, x: number, y: number, put: (x: number, y: number, z: number, turn: number, looks: number, lorry: boolean) => void) {
  const long = along[along.length - 1];
  for (let lane = 0; lane < lanes; lane++) {
    const speed = 31 - 1.7 * lane, // the left lane is the fastest
      moved = (speed * seconds + 17.3 * lane) % CYCLE,
      off = (lane - (lanes - 1) / 2) * 3.66;
    for (let i = Math.floor((start - moved) / GAP) - 1, k = 0; ; i++) {
      const car = ((i % 16) + 16) % 16,
        looks = chance(car, lane, 5);
      const at = i * GAP + moved + 22 * chance(car, lane, 2) - start;
      if (at >= long) break;
      if (at < 0 || looks > 0.6) continue;
      while (along[k + 1] < at) k++;
      const share = (at - along[k]) / (along[k + 1] - along[k]),
        [ax, ay, az, bx, by, bz] = points.subarray(3 * k, 3 * k + 6),
        turn = Math.atan2(by - ay, bx - ax);
      const px = ax + (bx - ax) * share + Math.sin(turn) * off,
        py = ay + (by - ay) * share - Math.cos(turn) * off;
      if (Math.abs(px - x) > TILE / 2 || Math.abs(py - y) > TILE / 2) continue;
      put(px, py, az + (bz - az) * share, turn, 97 * looks + car, looks < 0.07 && lane >= lanes - 2 && lane > 0);
    }
  }
}

/** The size of a freeway sign in metres, and how high its lower edge hangs over the road. */
export const boardSize = ({ text }: Board) => ({ wide: Math.min(8.4, 1.6 + 0.36 * Math.max(...text.map((line) => line.length))), high: 0.9 + 0.75 * text.length, over: 5.6 });

/** Where wires hang on a pole and on a pylon (tools/beam_landmarks/props.py): metres to the side and up. */
const HOOKS = [
  [[-1.15, 11.75], [-0.46, 11.75], [0.46, 11.75], [1.15, 11.75], [-0.9, 10.55], [0.9, 10.55]],
  [[-6, 20.4], [6, 20.4], [-7.2, 24.4], [7.2, 24.4], [-5.4, 28.4], [5.4, 28.4], [0, 34]],
];
/** The wires as pairs of points for lines, each hanging in eight straight pieces. */
export function hang(wires: Float32Array) {
  const out: number[] = [];
  for (let i = 0; i < wires.length; i += WIRE) {
    const [ax, ay, az, bx, by, bz, tall] = wires.subarray(i, i + WIRE),
      long = Math.hypot(bx - ax, by - ay),
      [sx, sy] = [(by - ay) / long, (ax - bx) / long],
      sag = 0.25 + long * long * 6e-5;
    for (const [side, up] of HOOKS[tall]) {
      const at = (s: number) => [ax + (bx - ax) * s + sx * side, ay + (by - ay) * s + sy * side, az + (bz - az) * s + up - 4 * sag * s * (1 - s)];
      for (let k = 0; k < 8; k++) out.push(...at(k / 8), ...at((k + 1) / 8));
    }
  }
  return new Float32Array(out);
}

/** Quads as landmarks have them (landmarks.ts): four corners each, with a material. */
export class Solid {
  bytes = new ArrayBuffer(1 << 12);
  count = 0;
  quad(corners: number[][], material: number) {
    if ((this.count + 1) * 4 * MARK_STRIDE > this.bytes.byteLength) {
      const grown = new ArrayBuffer(2 * this.bytes.byteLength);
      new Uint8Array(grown).set(new Uint8Array(this.bytes));
      this.bytes = grown;
    }
    const [a, b, c, d] = corners,
      [u, v] = [0, 1].map((k) => [0, 1, 2].map((i) => (k ? d : c)[i] - (k ? b : a)[i]));
    const n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]],
      long = Math.hypot(...n) || 1,
      view = new DataView(this.bytes);
    const width = Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]),
      height = Math.hypot(d[0] - a[0], d[1] - a[1], d[2] - a[2]);
    corners.forEach((p, k) => {
      const o = (4 * this.count + k) * MARK_STRIDE;
      p.forEach((value, i) => view.setFloat32(o + 4 * i, value, true));
      n.forEach((value, i) => view.setInt8(o + 12 + i, Math.round((127 * value) / long)));
      view.setInt16(o + 16, k === 1 || k === 2 ? 20 * width : 0, true);
      view.setInt16(o + 18, k > 1 ? 20 * height : 0, true);
      view.setUint8(o + 20, material);
    });
    this.count++;
  }
  /** A box between two points, so wide and so high, with its top at the points. */
  bar([ax, ay, az]: number[], [bx, by, bz]: number[], wide: number, high: number, material: number) {
    const long = Math.hypot(bx - ax, by - ay) || 1,
      [sx, sy] = [((by - ay) / long) * (wide / 2), (-(bx - ax) / long) * (wide / 2)];
    const at = (end: number, side: number, up: number) => [(end ? bx : ax) + side * sx, (end ? by : ay) + side * sy, (end ? bz : az) - (up ? 0 : high)];
    for (const side of [1, -1]) this.quad(side > 0 ? [at(0, 1, 0), at(1, 1, 0), at(1, 1, 1), at(0, 1, 1)] : [at(1, -1, 0), at(0, -1, 0), at(0, -1, 1), at(1, -1, 1)], material);
    this.quad([at(0, 1, 1), at(1, 1, 1), at(1, -1, 1), at(0, -1, 1)], material);
    this.quad([at(0, 1, 0), at(0, -1, 0), at(1, -1, 0), at(1, 1, 0)], material);
    this.quad([at(0, -1, 0), at(0, 1, 0), at(0, 1, 1), at(0, -1, 1)], material);
    this.quad([at(1, 1, 0), at(1, -1, 0), at(1, -1, 1), at(1, 1, 1)], material);
  }
  /** Six indices a quad. */
  indices() {
    return Uint32Array.from({ length: 6 * this.count }, (_, i) => 4 * Math.floor(i / 6) + [0, 1, 2, 0, 2, 3][i % 6]);
  }
}

/** The concrete barriers and the gantries of a tile's signs. `concrete` and `steel` are numbers of materials. */
export function solids({ walls, boards }: Pick<Detail, "walls" | "boards">, concrete: number, steel: number) {
  const solid = new Solid();
  for (const line of walls)
    for (let k = 0; k + 5 < line.length; k += 3) {
      const [a, b] = [line.subarray(k, k + 3), line.subarray(k + 3, k + 6)],
        long = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1,
        [sx, sy] = [(b[1] - a[1]) / long, (a[0] - b[0]) / long];
      // Wide at the foot, steep above it, and flat on top.
      const profile = [[0.31, -0.2], [0.31, 0.08], [0.19, 0.33], [0.1, 0.86]];
      const at = (p: Float32Array, side: number, [off, up]: number[]) => [p[0] + side * sx * off, p[1] + side * sy * off, p[2] + up];
      for (let j = 0; j + 1 < profile.length; j++) {
        solid.quad([at(a, 1, profile[j]), at(b, 1, profile[j]), at(b, 1, profile[j + 1]), at(a, 1, profile[j + 1])], concrete);
        solid.quad([at(b, -1, profile[j]), at(a, -1, profile[j]), at(a, -1, profile[j + 1]), at(b, -1, profile[j + 1])], concrete);
      }
      solid.quad([at(a, 1, profile[3]), at(b, 1, profile[3]), at(b, -1, profile[3]), at(a, -1, profile[3])], concrete);
    }
  for (const board of boards) {
    const { x, y, z, turn } = board,
      { wide, high, over } = boardSize(board);
    // The post stands on the right shoulder. Two arms reach over the lanes, to the left.
    const left = [-Math.sin(turn), Math.cos(turn)],
      reach = wide + 1.2;
    solid.bar([x - 0.2, y, z + over + high], [x + 0.2, y, z + over + high], 0.4, over + high + 0.5, steel);
    for (const up of [over + 0.35, over + high - 0.15]) solid.bar([x, y, z + up], [x + left[0] * reach, y + left[1] * reach, z + up], 0.22, 0.22, steel);
  }
  return solid;
}
