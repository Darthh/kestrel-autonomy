// The detailed models of a KestrelBeam city's landmarks: reads landmarks.bin (tools/beam_landmarks/kit.py
// writes it) and spreads it out for the graphics card. x is east, y north and z up, in metres.
import type { Vec3 } from "./beam-model.ts";

/** Quads in a row that share [how many, material, level of detail, foot, smooth]. */
type Run = [count: number, material: number, level: number, foot: number, smooth: number];
interface Entry {
  name: string;
  kind: string;
  middle: Vec3;
  /** Metres within which its medium detail shows. */
  near: number;
  runs: Run[];
  parts: Run[][];
  /** Which part, where, turned by how many degrees and how large. */
  placed: [part: number, x: number, y: number, z: number, turn: number, scale: number][];
}
interface Quads {
  runs: Run[];
  /** Twelve numbers a quad, metres. */
  corners: Float32Array;
  along: Float32Array;
}
export interface Landmark {
  name: string;
  kind: string;
  middle: Vec3;
  radius: number;
  near: number;
  /** The first index of each level of detail, and the end: draw from the first up to the level wanted. */
  levels: number[];
}
export interface LandmarkMesh {
  marks: Landmark[];
  /** Red, green, blue and kind; then the four numbers that kind takes. Eight a material. */
  materials: Float32Array;
  vertices: ArrayBuffer;
  indices: Uint32Array;
}
/** Bytes a vertex: place (3 floats), normal (4 signed bytes), metres along and up the wall (2 shorts, 1/20 m), material. */
export const MARK_STRIDE = 24;
export const LEVELS = 3;

export async function inflate(data: ArrayBuffer) {
  return new Response(new Blob([data]).stream().pipeThrough(new DecompressionStream("deflate"))).arrayBuffer();
}

/** Every model's quads, in its own place and part by part. */
export async function readLandmarks(packed: ArrayBuffer) {
  const raw = await inflate(packed);
  const size = new DataView(raw).getUint32(0, true);
  const index = JSON.parse(new TextDecoder().decode(new Uint8Array(raw, 4, size))) as { step: number; materials: number[][]; models: Entry[] };
  const words = new Int16Array(raw, 4 + size);
  let at = 0;
  const take = (runs: Run[]): Quads => {
    const n = runs.reduce((sum, run) => sum + run[0], 0),
      corners = new Float32Array(12 * n),
      along = new Float32Array(n);
    if (at + 13 * n > words.length) throw new Error("Incomplete landmark data");
    for (let q = 0; q < n; q++) {
      for (let axis = 0; axis < 3; axis++) {
        const first = words[at + axis * n + q];
        corners[12 * q + axis] = first / index.step;
        for (let c = 0; c < 3; c++) corners[12 * q + 3 * (c + 1) + axis] = (first + words[at + (3 + 3 * c + axis) * n + q]) / index.step;
      }
      along[q] = words[at + 12 * n + q] / 20;
    }
    at += 13 * n;
    return { runs, corners, along };
  };
  const models = index.models.map((entry) => ({ entry, own: take(entry.runs), parts: entry.parts.map(take) }));
  if (at !== words.length) throw new Error("Landmark data does not match its index");
  return { materials: index.materials, models };
}

export function landmarkMesh({ materials, models }: Awaited<ReturnType<typeof readLandmarks>>): LandmarkMesh {
  const quads = models.reduce((sum, m) => sum + m.own.along.length + m.entry.placed.reduce((s, p) => s + m.parts[p[0]].along.length, 0), 0);
  const vertices = new ArrayBuffer(4 * quads * MARK_STRIDE),
    places = new Float32Array(vertices),
    bytes = new Int8Array(vertices),
    shorts = new Int16Array(vertices),
    indices = new Uint32Array(6 * quads);
  let next = 0;
  const short = (v: number) => Math.max(-32768, Math.min(32767, Math.round(20 * v)));

  /** Adds the quads of one level, turned and moved to their place. */
  const add = ({ runs, corners, along }: Quads, level: number, [x, y, z]: number[], foot: number, turn: number, scale: number) => {
    const c = Math.cos((turn * Math.PI) / 180) * scale,
      s = Math.sin((turn * Math.PI) / 180) * scale;
    let q = 0;
    for (const [count, material, detail, height, smooth] of runs) {
      if (detail !== level) {
        q += count;
        continue;
      }
      const start = next;
      const met = new Map<number, number[]>(); // for round shapes: the corners that meet at a point
      for (const end = q + count; q < end; q++, next++) {
        const p = [0, 1, 2, 3].map((k) => {
          const o = 12 * q + 3 * k;
          return [corners[o] * c - corners[o + 1] * s + x, corners[o] * s + corners[o + 1] * c + y, corners[o + 2] * scale + z];
        });
        // The diagonals cross even where two corners fall together.
        const d = [0, 1, 2].map((i) => p[2][i] - p[0][i]),
          e = [0, 1, 2].map((i) => p[3][i] - p[1][i]);
        const n = [d[1] * e[2] - d[2] * e[1], d[2] * e[0] - d[0] * e[2], d[0] * e[1] - d[1] * e[0]];
        const length = Math.hypot(...n) || 1;
        n.forEach((v, i) => (n[i] = v / length));
        // Along the wall to the right, and up; on level ground, east and north.
        const level2 = Math.abs(n[2]) > 0.95,
          flat = Math.hypot(n[0], n[1]) || 1,
          right = [-n[1] / flat, n[0] / flat];
        for (let k = 0; k < 4; k++) {
          const v = 4 * next + k,
            o = v * MARK_STRIDE;
          places.set(p[k], o / 4);
          bytes.set([Math.round(127 * n[0]), Math.round(127 * n[1]), Math.round(127 * n[2])], o + 12);
          const u = level2 ? p[k][0] - x : along[q] * scale + (p[k][0] - p[0][0]) * right[0] + (p[k][1] - p[0][1]) * right[1];
          shorts[o / 2 + 8] = short(u);
          shorts[o / 2 + 9] = short(level2 ? p[k][1] - y : p[k][2] - foot - height * scale);
          bytes[o + 20] = material;
          if (smooth) {
            const o2 = 12 * q + 3 * k;
            const key = Math.round(corners[o2] * 50) * 73856093 + Math.round(corners[o2 + 1] * 50) * 19349663 + Math.round(corners[o2 + 2] * 50) * 83492791;
            if (!met.has(key)) met.set(key, []);
            met.get(key)!.push(v);
          }
        }
        indices.set([0, 1, 2, 0, 2, 3].map((k) => 4 * next + k), 6 * next);
      }
      if (!smooth) continue;
      const faces = bytes.slice(4 * start * MARK_STRIDE, 4 * next * MARK_STRIDE);
      const normal = (v: number) => [12, 13, 14].map((i) => faces[(v - 4 * start) * MARK_STRIDE + i]);
      for (const corner of met.values())
        for (const v of corner) {
          const own = normal(v),
            sum = [0, 0, 0];
          for (const w of corner) {
            const other = normal(w);
            if (own[0] * other[0] + own[1] * other[1] + own[2] * other[2] > 0.5 * 127 * 127) other.forEach((value, i) => (sum[i] += value));
          }
          const size = Math.hypot(...sum) || 1;
          bytes.set(sum.map((value) => Math.round((127 * value) / size)), v * MARK_STRIDE + 12);
        }
    }
  };
  const marks = models.map(({ entry, own, parts }) => {
    const levels = [6 * next];
    for (let level = 0; level < LEVELS; level++) {
      add(own, level, entry.middle, entry.middle[2], 0, 1);
      for (const [k, x, y, z, turn, scale] of entry.placed) {
        const spot = [entry.middle[0] + x, entry.middle[1] + y, entry.middle[2] + z];
        add(parts[k], level, spot, spot[2], turn, scale);
      }
      levels.push(6 * next);
    }
    let radius = 0;
    for (let v = (4 * levels[0]) / 6; v < 4 * next; v++)
      radius = Math.max(radius, Math.hypot(...[0, 1, 2].map((i) => places[(v * MARK_STRIDE) / 4 + i] - entry.middle[i])));
    return { name: entry.name, kind: entry.kind, middle: entry.middle, near: entry.near, radius, levels };
  });
  const table = new Float32Array(8 * materials.length);
  materials.forEach((row, i) => table.set(row.map((v, k) => (k < 3 ? v / 255 : v)), 8 * i));
  return { marks, materials: table, vertices, indices };
}
