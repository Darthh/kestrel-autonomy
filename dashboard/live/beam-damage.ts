// What bombs do to Florida Sim's map, and how it mends. Each hit tears a ragged hole through whatever stands there: the shaders leave
// that out (torn() in beam.glsl), and the floors, inner walls and rubble that then show are built here.
import { Solid } from "./beam-detail.ts";
import type { Shell, Vec3 } from "./beam-model.ts";

/** ms after a hit until everything stands again, and how long before that it starts to grow back. */
export const MEND = 300_000,
  GROW = 5_000;
/** Metres round a hit that are torn out, and how many holes the shaders take at once. */
export const RADIUS = 13,
  MOST = 32;
/** Metres between floors, between inner walls, and between the strips that a floor is laid in. */
const STOREY = 3.4,
  ROOM = 4.6,
  STRIP = 1;
/** Rows of the materials table (tools/beam_landmarks/kit.py). */
export const PAINTS = { concrete: 4, pale: 5, dark: 6, steel: 8, brick: 17, wood: 18, rust: 30 };

export interface Hit {
  at: Vec3;
  /** ms on the page's clock. */
  since: number;
  /** The ground there, metres. */
  ground: number;
  /** On water, or on a pier over it. */
  wet: boolean;
}

export class Damage {
  hits: Hit[] = [];
  /** How far a hit's hole reaches now. */
  reach(hit: Hit, now: number) {
    return RADIUS * Math.max(0, Math.min(1, (MEND - now + hit.since) / GROW));
  }
  /** Whether what stood over a point is gone. */
  gone(x: number, y: number, now: number) {
    return this.hits.some((hit) => Math.hypot(x - hit.at[0], y - hit.at[1]) < 0.8 * this.reach(hit, now));
  }
  /** Take away what has mended. True while something is growing back. */
  mend(now: number) {
    if (this.hits.some(({ since }) => now - since >= MEND)) this.hits = this.hits.filter(({ since }) => now - since < MEND);
    return this.hits.some(({ since }) => now - since > MEND - GROW);
  }
  /** The nearest holes for the shaders: east, north, ground and reach of each. */
  pack([x, y]: Vec3, now: number) {
    const near = this.hits.map((hit) => ({ hit, away: Math.hypot(hit.at[0] - x, hit.at[1] - y) })).sort((a, b) => a.away - b.away).slice(0, MOST);
    // What lies flat on the ground stays, but over water nothing does.
    return new Float32Array(near.flatMap(({ hit }) => [hit.at[0], hit.at[1], hit.wet ? -5 : hit.ground, this.reach(hit, now)]));
  }
}

/** Repeatable randomness from 0 to 1, so that everyone sees the same rubble. */
const dice = (seed: number) => () => {
  seed = (seed * 16807) % 2147483647;
  return seed / 2147483647;
};
/** Where a line across an outline runs inside it: `level` on one axis, from and to on the other. */
export function spans(ring: number[][], level: number, axis: 0 | 1): [number, number][] {
  const cuts: number[] = [];
  ring.forEach((a, i) => {
    const b = ring[(i + 1) % ring.length];
    if (a[axis] > level !== b[axis] > level) cuts.push(a[1 - axis] + ((level - a[axis]) / (b[axis] - a[axis])) * (b[1 - axis] - a[1 - axis]));
  });
  cuts.sort((a, b) => a - b);
  return Array.from({ length: cuts.length >> 1 }, (_, i) => [cuts[2 * i], cuts[2 * i + 1]]);
}
/** Whether an outline reaches to within `r` metres of a point, or lies round it. */
export function touches(ring: number[][], [x, y]: Vec3, r: number) {
  if (spans(ring, y, 1).some(([a, b]) => a < x && x < b)) return true;
  return ring.some(([ax, ay], i) => {
    const [bx, by] = ring[(i + 1) % ring.length],
      [ex, ey] = [bx - ax, by - ay],
      t = Math.max(0, Math.min(1, ((x - ax) * ex + (y - ay) * ey) / (ex * ex + ey * ey || 1)));
    return Math.hypot(ax + t * ex - x, ay + t * ey - y) < r;
  });
}
/** A broken piece: a box of three lengths, turned and tilted. */
function chunk(solid: Solid, [x, y, z]: number[], [a, b, c]: number[], turn: number, tilt: number, material: number) {
  const [ct, st, cp, sp] = [Math.cos(turn), Math.sin(turn), Math.cos(tilt), Math.sin(tilt)];
  const at = (u: number, v: number, w: number) => {
    const [l, m, n] = [(u * a) / 2, (v * b) / 2, (w * c) / 2],
      [f, up] = [l * cp - n * sp, l * sp + n * cp];
    return [x + f * ct - m * st, y + f * st + m * ct, z + up];
  };
  for (const s of [-1, 1]) {
    solid.quad([at(s, -s, -1), at(s, s, -1), at(s, s, 1), at(s, -s, 1)], material);
    solid.quad([at(s, s, -1), at(-s, s, -1), at(-s, s, 1), at(s, s, 1)], material);
    solid.quad([at(-s, -1, s), at(s, -1, s), at(s, 1, s), at(-s, 1, s)], material);
  }
}

/** The insides of the buildings round a hit, which show where the hole cuts them: floors and walls out to a little beyond its edge. */
export function insides({ at: [x, y] }: Hit, shells: Shell[]) {
  const solid = new Solid(),
    reach = 1.5 * RADIUS;
  for (const { ring, base, top } of shells) {
    const cut = (level: number, axis: 0 | 1) =>
      spans(ring, level, axis).flatMap(([a, b]): [number, number][] => {
        const [from, to] = [Math.max(a + 0.5, (axis ? x : y) - reach), Math.min(b - 0.5, (axis ? x : y) + reach)]; // not out through the walls
        return to - from > 0.4 ? [[from, to]] : [];
      });
    for (let z = base + STOREY; z < Math.min(top - 0.6, base + 80); z += STOREY)
      for (let v = y - reach; v < y + reach; v += STRIP)
        for (const [a, b] of cut(v + STRIP / 2, 1))
          for (const down of [0, 0.28]) solid.quad([[a, v, z - down], [b, v, z - down], [b, v + STRIP, z - down], [a, v + STRIP, z - down]], PAINTS.concrete);
    const high = Math.min(top - 0.3, base + 80);
    for (const axis of [0, 1] as const) {
      const middle = axis ? y : x;
      for (let v = Math.ceil((middle - reach) / ROOM) * ROOM; v < middle + reach; v += ROOM)
        for (const [a, b] of cut(v, axis)) solid.quad((axis ? [[a, v, base], [b, v, base], [b, v, high], [a, v, high]] : [[v, a, base], [v, b, base], [v, b, high], [v, a, high]]), PAINTS.pale);
    }
  }
  return solid;
}

/** What lies about after a hit: a heap where a building stood, broken deck round a hole in a pier, clods round a crater. */
export function rubble({ at: [x, y], ground, wet }: Hit, shells: Shell[]) {
  const solid = new Solid(),
    roll = dice(1 + (Math.abs(Math.round(x * 8) * 7919 + Math.round(y * 8) * 104729) % 2147483000)),
    built = Math.max(0, ...shells.map(({ base, top }) => top - Math.max(base, ground))),
    high = wet ? 0 : built > 2 ? Math.min(3.6, 0.8 + 0.14 * built) : 0.35;
  const swell = (far: number) => high * Math.max(0, 1 - (far / (0.95 * RADIUS)) ** 2);
  if (!wet) {
    // The heap itself, or the low rim of a crater.
    const SIDES = 16,
      rows = [0, 0.3, 0.6, 0.85, 1].map((share, j) => Array.from({ length: SIDES }, (_, k) => {
        const a = ((k + 0.5 * (j % 2)) / SIDES) * 2 * Math.PI,
          far = share * 0.95 * RADIUS * (0.86 + 0.24 * roll());
        return [x + far * Math.cos(a), y + far * Math.sin(a), ground - 0.15 + (built > 2 ? swell(far) * (0.7 + 0.6 * roll()) : share > 0.35 && share < 0.7 ? 0.5 * roll() : -0.1)];
      }));
    for (let j = 0; j + 1 < rows.length; j++)
      for (let k = 0; k < SIDES; k++) solid.quad([rows[j][k], rows[j + 1][k], rows[j + 1][(k + 1) % SIDES], rows[j][(k + 1) % SIDES]], built > 2 ? (roll() < 0.3 ? PAINTS.brick : PAINTS.concrete) : PAINTS.dark);
  }
  const { concrete, pale, brick, rust, wood, dark, steel } = PAINTS;
  for (let i = 0; i < (wet ? 16 : built > 2 ? 110 : 34); i++) {
    const a = roll() * 2 * Math.PI,
      far = RADIUS * (wet ? 0.72 + 0.35 * roll() : Math.sqrt(roll()) * (built > 2 ? 1.25 : 1.1)),
      size = built > 2 || wet ? 0.35 + 2.3 * roll() ** 3 : 0.2 + 0.7 * roll() ** 2,
      flat = 0.25 + 0.6 * roll();
    const paint = built > 2 || wet ? [concrete, concrete, pale, brick, concrete, wood][Math.floor(6 * roll())] : [dark, dark, concrete][Math.floor(3 * roll())];
    chunk(solid, [x + far * Math.cos(a), y + far * Math.sin(a), ground + swell(far) + 0.3 * size * flat], [size * (1 + roll()), size, size * flat], roll() * 6.3, (roll() - 0.5) * 1.1, paint);
    if (built > 2 && i % 6 === 0) // bent beams and reinforcing bars
      chunk(solid, [x + 0.8 * far * Math.cos(a), y + 0.8 * far * Math.sin(a), ground + swell(far) + 0.9], [2 + 3.5 * roll(), 0.12, 0.12], roll() * 6.3, (roll() - 0.2) * 1.2, i % 12 ? rust : steel);
  }
  return solid;
}
