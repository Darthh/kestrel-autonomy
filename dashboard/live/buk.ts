// The Buk-M1 in Ukraine Sim. Metres, x ahead, y up, z to its right. The raised pose and fittings are estimated from photos.
// https://commons.wikimedia.org/wiki/File:9K37_Buk_M1_SA-11_Gadfly.JPG
import { Shape } from "./shapes.ts";
import type { Paint } from "./shapes.ts";

type Point = [number, number];
const cross = (a: number[], b: number[]) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const unit = (v: number[]) => v.map((x) => x / Math.hypot(...v));

// The fragment shader sprays a camouflage pattern over what is olive.
const OLIVE: Paint = [0.33, 0.37, 0.24, 0.6],
  DEEP: Paint = [0.25, 0.29, 0.185, 0.58],
  RADOME: Paint = [0.295, 0.31, 0.235, 0.64],
  STEEL: Paint = [0.19, 0.185, 0.175, 0.62],
  RUBBER: Paint = [0.055, 0.055, 0.055, 0.7],
  GLASS: Paint = [0.05, 0.07, 0.08, 0.45],
  LAMP: Paint = [0.75, 0.75, 0.7, 0.5],
  WHITE: Paint = [0.72, 0.72, 0.69, 0.6],
  HOT: Paint = [0.13, 0.125, 0.12, 1],
  MISSILE: Paint = [0.1, 0.195, 0.115, 0.5],
  FIN: Paint = [0.325, 0.32, 0.27, 0.5],
  BAND: Paint = [0.24, 0.25, 0.25, 0.5],
  NOSE: Paint = [0.91, 0.88, 0.8, 0.48];

class Model extends Shape {
  /** A round body along a line: rings of [metres along, radius], smooth all round. */
  turned(from: number[], way: number[], rings: Point[], paint: Paint, sides = 20) {
    way = unit(way);
    const a = unit(cross(way, Math.abs(way[1]) > 0.9 ? [1, 0, 0] : [0, 1, 0])),
      b = cross(way, a);
    const out = (k: number) => a.map((v, i) => v * Math.cos((2 * Math.PI * k) / sides) + b[i] * Math.sin((2 * Math.PI * k) / sides));
    for (let j = 0; j + 1 < rings.length; j++) {
      const [[l0, r0], [l1, r1]] = [rings[j], rings[j + 1]],
        slope = Math.atan2(r0 - r1, l1 - l0);
      for (let k = 0; k < sides; k++) {
        const corner = (l: number, r: number, turn: number) => {
          const o = out(turn);
          this.data.push(...from.map((v, i) => v + way[i] * l + o[i] * r), ...o.map((v, i) => v * Math.cos(slope) + way[i] * Math.sin(slope)), ...paint);
        };
        for (const [l, r, turn] of [[l0, r0, k], [l1, r1, k], [l1, r1, k + 1], [l0, r0, k], [l1, r1, k + 1], [l0, r0, k + 1]]) corner(l, r, turn);
      }
    }
  }
  /** A side view of [ahead, up] points, as wide as from z0 to z1. `at` may put the points elsewhere. */
  slab(side: Point[], z0: number, z1: number, paint: Paint, at = (x: number, y: number, z: number) => [x, y, z]) {
    for (const z of [z0, z1]) this.face(side.map(([x, y]) => at(x, y, z)), paint);
    side.forEach(([x, y], k) => {
      const [u, v] = side[(k + 1) % side.length];
      this.face([at(x, y, z0), at(u, v, z0), at(u, v, z1), at(x, y, z1)], paint);
    });
  }
  /** A tray with a lid, hinges and two latches on the side away from the middle. */
  locker(x: Point, y: Point, z: Point) {
    this.box(x, y, z, OLIVE, [0.02, 0.02, 0.02]);
    this.box([x[0] - 0.015, x[1] + 0.015], [y[1] - 0.05, y[1] + 0.015], [z[0] - 0.015, z[1] + 0.015], DEEP);
    const away = Math.abs(z[1]) > Math.abs(z[0]) ? z[1] : z[0];
    for (const k of [0.25, 0.75]) {
      const at = x[0] + k * (x[1] - x[0]);
      this.box([at - 0.03, at + 0.03], [y[1] - 0.14, y[1] - 0.03], [away - 0.03, away + 0.03], STEEL);
    }
  }
  /** A row of slats, such as engines breathe through, from x[0] to x[1]. */
  louvres(x: Point, y: Point, z: Point, count: number, paint: Paint) {
    this.box(x, [y[0], y[0] + 0.02], z, HOT);
    const step = (x[1] - x[0]) / count;
    for (let k = 0; k < count; k++) this.slab([[x[0] + k * step, y[0]], [x[0] + (k + 0.3) * step, y[0]], [x[0] + (k + 0.9) * step, y[1]], [x[0] + (k + 0.6) * step, y[1]]], z[0], z[1], paint);
  }
}

/** One side's track, with its wheels. */
function track(s: Model, side: number) {
  const middle = 1.375 * side,
    across = (x: number, y: number, z: number) => [x, y, middle + side * z],
    out = [0, 0, side];
  // Six pairs of wheels with rubber tyres, dished discs and hub caps.
  for (let k = 0; k < 6; k++) {
    const x = -2.3 + 0.921 * k;
    for (const [z, wide] of [[-0.2, 0.15], [0.05, 0.15]]) {
      s.turned(across(x, 0.42, z), out, [[0, 0.27], [0, 0.335], [0.02, 0.35], [wide - 0.02, 0.35], [wide, 0.335], [wide, 0.27]], RUBBER, 22);
      s.turned(across(x, 0.42, z), out, [[wide, 0.275], [wide - 0.05, 0.22], [wide - 0.06, 0.12], [wide + 0.01, 0.1], [wide + 0.02, 0]], DEEP, 22);
    }
    for (let j = 0; j < 6; j++) {
      const turn = (j * Math.PI) / 3;
      s.turned(across(x + 0.16 * Math.cos(turn), 0.42 + 0.16 * Math.sin(turn), 0.13), out, [[0, 0.018], [0.03, 0.018], [0.03, 0]], STEEL, 5);
    }
    // The arm that carries it.
    s.bar(across(x, 0.42, -0.24), across(x + 0.32, 0.66, -0.26), 0.055, STEEL, 0.07, 6);
  }
  for (const x of [-1.85, -0.6, 0.65, 1.9]) s.turned(across(x, 0.95, -0.12), out, [[0, 0.1], [0, 0.12], [0.24, 0.12], [0.24, 0.05], [0.26, 0]], DEEP, 14);
  // Idler in front, and the sprocket that drives the track at the back.
  s.turned(across(3.12, 0.66, -0.17), out, [[0, 0], [0, 0.31], [0.34, 0.31], [0.34, 0.24], [0.27, 0.2], [0.27, 0.09], [0.36, 0.07], [0.36, 0]], DEEP, 20);
  for (const z of [-0.17, 0.12]) {
    s.turned(across(-3.25, 0.69, z), out, [[0, 0], [0, 0.27], [0.05, 0.27], [0.05, 0.13], [0.09, 0.1], [0.09, 0]], STEEL, 20);
    for (let j = 0; j < 13; j++) {
      const turn = (j * 2 * Math.PI) / 13;
      s.bar(across(-3.25 + 0.25 * Math.cos(turn), 0.69 + 0.25 * Math.sin(turn), z + 0.025), across(-3.25 + 0.335 * Math.cos(turn), 0.69 + 0.335 * Math.sin(turn), z + 0.025), 0.035, STEEL, 0.02, 4);
    }
  }
  // The links run round all of that: along the ground, up round the sprocket, back over the rollers and down round the idler.
  const path: Point[] = [[2.35, 0.045], [-2.35, 0.045]];
  for (let k = 0; k <= 10; k++) path.push([-3.25 + 0.355 * Math.cos((-0.76 - 0.076 * k) * Math.PI + 0.35), 0.69 + 0.355 * Math.sin((-0.76 - 0.076 * k) * Math.PI + 0.35)]);
  for (const [x, y] of [[-2.5, 1.02], [-1.85, 1.085], [-1.2, 1.05], [-0.6, 1.085], [0, 1.05], [0.65, 1.085], [1.3, 1.05], [1.9, 1.085], [2.5, 1.04]]) path.push([x, y]);
  for (let k = 0; k <= 8; k++) path.push([3.12 + 0.335 * Math.cos((0.45 - 0.11 * k) * Math.PI), 0.66 + 0.335 * Math.sin((0.45 - 0.11 * k) * Math.PI)]);
  path.push(path[0]);
  let over = 0;
  for (let k = 0; k + 1 < path.length; k++) {
    const [[x0, y0], [x1, y1]] = [path[k], path[k + 1]],
      long = Math.hypot(x1 - x0, y1 - y0),
      [u, v] = [(x1 - x0) / long, (y1 - y0) / long];
    for (; over < long; over += 0.142) {
      const at = (a: number, b: number, z: number) => across(x0 + u * (over + a) + v * b, y0 + v * (over + a) - u * b, z);
      // Seen from the wheels, b points away from them: a plate, its rib and the horn between the tyres.
      s.slab([[-0.06, -0.02], [0.06, -0.02], [0.06, 0.02], [-0.06, 0.02]], -0.22, 0.22, STEEL, (a, b, z) => at(a, -b, z));
      s.slab([[-0.02, -0.045], [0.02, -0.045], [0.02, -0.02], [-0.02, -0.02]], -0.22, 0.22, RUBBER, (a, b, z) => at(a, b, z));
      s.slab([[-0.03, 0.02], [0.03, 0.02], [0, 0.09]], -0.03, 0.03, STEEL, (a, b, z) => at(a, b, z));
    }
    over -= long;
  }
}

function hull(s: Model) {
  s.slab([[-4.3, 0.55], [-4.45, 1.1], [-4.32, 1.74], [3.55, 1.74], [4.12, 1.05], [3.6, 0.48]], -1.12, 1.12, OLIVE);
  s.slab([[-4.4, 1.13], [-4.32, 1.74], [3.55, 1.74], [4.05, 1.13]], -1.6, 1.6, OLIVE);
  for (const side of [-1, 1]) {
    track(s, side);
    const z = (a: number, b: number): Point => [Math.min(a * side, b * side), Math.max(a * side, b * side)];
    // Mudguards with flaps, and what is stowed along them.
    s.box([-4.5, 4.08], [1.1, 1.135], z(1.12, 1.625), DEEP);
    s.slab([[4.08, 1.12], [4.3, 0.86], [4.27, 0.84], [4.05, 1.1]], ...z(1.14, 1.62), RUBBER);
    s.slab([[-4.5, 1.12], [-4.62, 0.74], [-4.59, 0.73], [-4.47, 1.1]], ...z(1.14, 1.62), RUBBER);
    // Recessed doors cover the track guards. The long forward door has three pressed ribs.
    for (const [a, b] of [[-2.67, -1.94], [-1.9, -0.98], [-0.94, 0.07], [0.11, 1.22], [1.26, 2.65], [2.69, 3.08], [3.12, 3.54]]) {
      s.box([a, b], [1.16, 1.69], z(1.59, 1.62), DEEP, [0.04, 0.04, 0]);
      s.box([a + 0.022, b - 0.022], [1.18, 1.665], z(1.62, 1.645), OLIVE, [0.035, 0.035, 0]);
      for (const x of [a + 0.09, b - 0.09]) {
        s.box([x - 0.036, x + 0.036], [1.145, 1.23], z(1.635, 1.67), DEEP);
        s.bar([x, 1.6, 1.64 * side], [x, 1.6, 1.665 * side], 0.019, STEEL, 0.019, 6);
      }
    }
    for (const y of [1.3, 1.42, 1.54]) {
      const inset = y === 1.42 ? 0 : 0.18;
      s.bar([1.35 + inset, y, 1.643 * side], [2.56 - inset, y, 1.643 * side], 0.024, DEEP, 0.024, 4);
    }
    number(s, "243", 0.66, 1.27, side * 1.65);
    // Headlamps in tubular cages, tow eyes, and a stirrup step.
    s.turned([3.66, 1.49, 1.09 * side], [1, 0, 0], [[0, 0.12], [0.26, 0.115], [0.26, 0.094]], DEEP, 16);
    s.turned([3.92, 1.49, 1.09 * side], [1, 0, 0], [[0, 0.094], [0.022, 0.06], [0.026, 0]], LAMP, 16);
    for (const w of [0.94, 1.24]) {
      s.bar([3.63, 1.65, w * side], [3.98, 1.65, w * side], 0.013, STEEL);
      s.bar([3.98, 1.65, w * side], [3.98, 1.18, w * side], 0.013, STEEL);
    }
    s.bar([3.98, 1.65, 0.94 * side], [3.98, 1.65, 1.24 * side], 0.013, STEEL);
    s.turned([4.04, 0.88, 0.88 * side], [0, 0, 1], [[-0.05, 0.045], [-0.05, 0.11], [0.05, 0.11], [0.05, 0.045]], STEEL, 12);
    for (const w of [0.32, 0.56]) s.bar([4.1, 0.97, w * side], [4.05, 0.58, w * side], 0.019, DEEP);
    s.bar([4.05, 0.58, 0.32 * side], [4.05, 0.58, 0.56 * side], 0.019, DEEP);
    // The two armoured windscreen shutters sit flush against the sloped front.
    const cab = (w: number, y: number, depth: number) => [4.12 - (y - 1.05) * 0.82 + depth, y, side * w];
    s.slab([[0.03, 1.17], [0.82, 1.17], [0.82, 1.66], [0.03, 1.66]], 0, 0.035, RUBBER, cab);
    const edge = [[0.06, 1.2], [0.79, 1.2], [0.79, 1.63], [0.06, 1.63]].map(([w, y]) => cab(w, y, 0.045));
    for (let i = 0; i < 4; i++) s.face([edge[i], edge[(i + 1) % 4], cab(0.42, 1.32, 0.15)], OLIVE);
    s.bar(cab(0.08, 1.66, 0.05), cab(0.77, 1.66, 0.05), 0.03, DEEP);
    s.bar([4.18, 1.01, 1.03 * side], [4.22, 0.86, 0.62 * side], 0.025, STEEL);
    s.bar([4.22, 0.86, 0.62 * side], [4.22, 0.82, 0], 0.025, STEEL);
    s.box([4.06, 4.21], [0.95, 1.07], z(0.95, 1.07), DEEP);
    s.box([-4.47, -4.42], [1.42, 1.52], z(1.3, 1.46), [0.4, 0.05, 0.04, 0.6]);
    s.turned([-4.4, 0.85, 0.75 * side], [0, 0, 1], [[-0.05, 0.05], [-0.05, 0.11], [0.05, 0.11], [0.05, 0.05]], STEEL, 12);
  }
  for (const z of [-0.8, 0.8]) {
    s.turned([2.7, 1.74, z], [0, 1, 0], [[0, 0.31], [0.05, 0.31], [0.07, 0.28], [0.07, 0]], DEEP, 20);
    s.bar([2.58, 1.82, z], [2.82, 1.82, z], 0.016, STEEL, 0.016, 5);
  }
  // The engine lies across the back. It breathes through louvres and is the hottest part.
  s.louvres([-4.15, -3.25], [1.75, 1.83], [-1.35, -0.12], 11, STEEL);
  s.louvres([-4.15, -3.25], [1.75, 1.83], [0.12, 1.35], 11, STEEL);
  s.box([-3.15, -2.55], [1.74, 1.86], [-1.3, 1.3], HOT, [0.04, 0.04, 0.04]);
  for (const z of [-0.9, 0, 0.9]) s.turned([-2.85, 1.86, z], [0, 1, 0], [[0, 0.17], [0.04, 0.17], [0.05, 0]], STEEL, 16);
  for (let k = 0; k < 7; k++) s.box([-3.95 + 0.17 * k, -3.86 + 0.17 * k], [1.36, 1.62], [-1.66, -1.6], HOT);
  s.turned([-3.0, 1.5, 1.6], [0.1, 0.15, 1], [[0, 0.11], [0.16, 0.12], [0.16, 0.09], [0.02, 0.08]], HOT, 14);
  // The back plate: a locker, a ladder and a coupling.
  s.box([-4.56, -4.32], [1.15, 1.6], [-0.5, 0.5], DEEP, [0, 0.02, 0.02]);
  for (const z of [-0.46, 0.02]) {
    s.box([-4.59, -4.56], [1.19, 1.56], [z, z + 0.44], OLIVE, [0, 0, 0.02]);
    s.bar([-4.61, 1.44, z + 0.15], [-4.61, 1.44, z + 0.29], 0.021, STEEL);
  }
  s.turned([-4.42, 0.72, 0], [-1, 0, 0], [[0, 0.12], [0.1, 0.1], [0.16, 0.05], [0.16, 0]], STEEL, 12);
  for (const z of [0.72, 1.02]) s.bar([-4.5, 0.75, z], [-4.44, 1.74, z], 0.015, STEEL, 0.015, 5);
  for (let k = 0; k < 4; k++) s.bar([-4.49 + 0.015 * k, 0.86 + 0.25 * k, 0.72], [-4.49 + 0.015 * k, 0.86 + 0.25 * k, 1.02], 0.013, STEEL, 0.013, 5);
}

/** A number in white strokes, on the side of the hull. */
function number(s: Model, digits: string, x: number, y: number, z: number) {
  // The strokes of each digit, as on a pocket calculator: top, upper left and right, middle, lower left and right, bottom.
  const on: Record<string, string> = { "2": "1011101", "3": "1011011", "4": "0111010" };
  const way = Math.sign(z); // it reads from left to right from either side
  [...digits].forEach((digit, k) => {
    const left = x + way * 0.23 * (k - (digits.length - 1) / 2),
      put = (a: number, b: number, c: number, d: number) => {
        const [x0, x1] = [left + way * a, left + way * b].sort((p, q) => p - q);
        s.box([x0, x1], [y + c, y + d], [z - 0.004, z + 0.004], WHITE);
      };
    const strokes: [number, number, number, number][] = [[-0.07, 0.07, 0.27, 0.3], [-0.07, -0.04, 0.15, 0.3], [0.04, 0.07, 0.15, 0.3], [-0.07, 0.07, 0.135, 0.165], [-0.07, -0.04, 0, 0.15], [0.04, 0.07, 0, 0.15], [-0.07, 0.07, 0, 0.03]];
    strokes.forEach((stroke, i) => on[digit][i] === "1" && put(...stroke));
  });
}

// The cover has an arched roof, a nearly flat underside and a blunt, swept-back front.
// Side profile and fittings: https://www.kpopov.ru/military/msk_patriot_pvo/buk/dsc_6410.jpg
function radome(s: Model) {
  const half: Point[] = [[0, -0.62], [0.61, -0.61], [0.98, -0.57], [1.12, -0.52], [1.17, -0.45], [1.18, -0.32],
    [1.15, -0.05], [1.08, 0.18], [0.96, 0.37], [0.8, 0.5], [0.59, 0.59], [0.33, 0.64], [0, 0.66]];
  const rim = [...half, ...half.slice(1, -1).reverse().map(([z, y]) => [-z, y])];
  // Distance from the turret centre, size of the section, and rake of the front.
  const sections = [[2.32, 0.93, 0], [2.42, 0.99, 0], [2.65, 1, 0], [3.4, 0.99, 0.08], [3.88, 0.95, 0.21],
    [4.04, 0.91, 0.25], [4.13, 0.84, 0.26], [4.19, 0.7, 0.26], [4.24, 0.45, 0.26], [4.27, 0.21, 0.26], [4.28, 0, 0]];
  const rings = sections.map(([x, size, rake]) => rim.map(([z, y]) => [x - y * size * rake, 2.55 + y * size, z * size]));
  const vertices = rings.map((ring, j) => ring.map((p, i) => {
    const along = rings[Math.min(j + 1, rings.length - 1)][i].map((v, k) => v - rings[Math.max(j - 1, 0)][i][k]),
      around = ring[(i + 1) % ring.length].map((v, k) => v - ring[(i + ring.length - 1) % ring.length][k]),
      normal = j === rings.length - 1 ? unit([1, 0.26, 0]) : unit(cross(along, around));
    return [...p, ...normal, ...RADOME];
  }));
  for (let j = 1; j < vertices.length; j++) {
    const a = vertices[j - 1], b = vertices[j];
    for (let i = 0; i < rim.length; i++) {
      const k = (i + 1) % rim.length;
      s.data.push(...a[i], ...b[i], ...a[k]);
      if (j + 1 < vertices.length) s.data.push(...a[k], ...b[i], ...b[k]);
    }
  }
  const seal = rim.map(([z, y]) => [y, z] as Point);
  s.slab(seal, 2.23, 2.34, RUBBER, (y, z, x) => [x, 2.55 + y, z]);
  s.slab(seal, 2.34, 2.39, DEEP, (y, z, x) => [x, 2.55 + y * 1.02, z * 1.02]);
  for (const [z, y] of rim) s.bar([2.31, 2.55 + y, z], [2.43, 2.55 + y, z], 0.025, STEEL, 0.025, 6);
}

function turret(s: Model) {
  s.turned([0, 1.74, 0], [0, 1, 0], [[0, 1.36], [0.09, 1.36], [0.12, 1.3], [0.18, 1.3]], STEEL, 36);
  s.box([-3.28, 2.29], [1.89, 2.05], [-1.24, 1.24], DEEP, [0.03, 0.05, 0.04]);
  s.box([-3.24, -0.47], [2.03, 2.51], [-1.23, 1.23], OLIVE);
  s.box([-0.57, 2.27], [2.04, 3.16], [-1.37, 1.37], OLIVE, [0.04, 0.27, 0.32]);
  for (const side of [-1, 1]) {
    // Three low stowage bins behind the sloping equipment doors.
    for (const x of [-3.22, -2.35, -1.48]) {
      s.locker([x, x + 0.83], [2, 2.54], [1.2 * side, 1.42 * side]);
      s.box([x + 0.1, x + 0.73], [2.09, 2.42], [1.42 * side, 1.44 * side], DEEP);
      s.bar([x + 0.62, 2.18, 1.455 * side], [x + 0.62, 2.34, 1.455 * side], 0.024, STEEL);
    }
    const panel = (x: number, y: number, depth = 0) => [x, y, side * (1.37 - (y - 2.04) * 0.286 + depth)];
    for (const x of [-0.55, 0.86]) {
      const door: Point[] = [[x, 2.05], [x + 1.37, 2.05], [x + 1.35, 3.13], [x < 0 ? x + 0.29 : x, 3.13]];
      s.slab(door, 0, 0.035, DEEP, panel);
      s.slab(door.map(([u, v]) => [u + (x + 0.68 - u) * 0.055, v + (2.59 - v) * 0.065]), 0.035, 0.06, OLIVE, panel);
      for (const u of [x + 0.19, x + 1.18]) {
        s.bar(panel(u, 2.12, 0.07), panel(u + 0.105, 2.12, 0.07), 0.028, STEEL, 0.028, 6);
        s.bar(panel(u + 0.14, 3.03, 0.06), panel(u + 0.14, 3.03, 0.092), 0.023, STEEL, 0.023, 6);
      }
    }
    for (const y of [2.23, 2.87]) s.bar(panel(-0.25, y, 0.064), panel(0.67, 5.1 - y, 0.064), 0.029, DEEP, 0.029, 4);
    s.bar(panel(0.08, 2.55, 0.103), panel(0.29, 2.55, 0.103), 0.025, STEEL);
    // Tubular guards bend around the corners above the doors.
    const rail: Point[] = [[0.54, 3.14], [0.41, 3.26], [0.41, 3.66], [0.46, 3.74], [0.55, 3.77],
      [1.94, 3.77], [2.03, 3.74], [2.08, 3.66], [2.08, 3.25], [2.21, 3.14]];
    for (let i = 1; i < rail.length; i++) s.bar([...rail[i - 1], side], [...rail[i], side], 0.019, DEEP, 0.019, 6);
    s.bar([0.41, 3.43, side], [2.08, 3.43, side], 0.016, DEEP);
  }
  // Raised ribs on the exposed back of the equipment housing.
  for (const z of [-0.72, 0, 0.72]) {
    s.bar([-0.47, 2.5, z], [-0.31, 3.15, z], 0.035, DEEP, 0.035, 4);
    s.bar([-0.31, 3.15, z], [0.15, 3.16, z], 0.035, DEEP, 0.035, 4);
  }
  s.box([-3.4, -3.22], [2.05, 2.5], [0.3, 0.9], HOT, [0, 0.03, 0.03]);
  for (let k = 0; k < 5; k++) s.box([-3.43, -3.39], [2.09 + 0.08 * k, 2.12 + 0.08 * k], [0.32, 0.88], STEEL);
  s.locker([-3.42, -3.22], [2.02, 2.46], [-0.95, 0.1]);
  s.bar([-3.16, 2.48, -1.38], [-3.16, 2.56, -1.66], 0.047, DEEP);
  s.turned([-3.16, 2.54, -1.66], [-0.07, 1, 0], [[0, 0.065], [0.14, 0.05], [0.23, 0.016], [2.4, 0.006]], RUBBER, 7);
  radome(s);
  // Raised sight with twin lenses, a hood and a cable loop.
  s.turned([1.89, 3.16, 0], [0, 1, 0], [[0, 0.2], [0.1, 0.19], [0.13, 0.09], [0.35, 0.09]], DEEP);
  s.box([1.77, 2.16], [3.42, 3.7], [-0.23, 0.23], DEEP, [0.04, 0.05, 0.03]);
  for (const z of [-0.105, 0.105]) {
    s.turned([2.12, 3.56, z], [1, 0, 0], [[0, 0.097], [0.14, 0.097], [0.14, 0.075], [0.1, 0.075]], STEEL, 12);
    s.turned([2.22, 3.56, z], [1, 0, 0], [[0, 0.075], [0.02, 0]], GLASS, 12);
  }
  s.box([1.88, 2.31], [3.69, 3.72], [-0.24, 0.24], OLIVE);
  s.bar([1.78, 3.55, 0], [1.59, 3.26, 0], 0.018, RUBBER);
  s.bar([1.59, 3.26, 0], [1.86, 3.19, 0], 0.018, RUBBER);
  for (const z of [-0.5, 0.5]) {
    s.turned([0.63, 3.16, z], [0, 1, 0], [[0, 0.32], [0.055, 0.32], [0.075, 0.29], [0.075, 0]], DEEP);
    s.bar([0.52, 3.24, z], [0.74, 3.24, z], 0.018, STEEL);
  }
}

/** Raised launch frame. The hinge and paired cradles stay below the missile bodies. */
function missiles(s: Model) {
  const [c, d] = [Math.cos(0.52), Math.sin(0.52)],
    at = (x: number, y: number, z: number) => [-2.94 + x * c - y * d, 3.46 + x * d + y * c, z],
    way = [c, d, 0];
  s.bar(at(-0.25, -0.54, -1.36), at(-0.25, -0.54, 1.36), 0.105, STEEL, 0.105, 14);
  for (const z of [-0.8, 0.8]) {
    s.slab([[-3.2, 2.51], [-2.35, 2.51], [-2.77, 2.96], [-3.1, 2.96]], z - 0.11, z + 0.11, DEEP);
    const base = [-1.83, 2.51, z], top = at(1.8, -0.55, z);
    s.bar(base, top, 0.056, LAMP, 0.056, 10);
    s.bar(base, base.map((v, i) => v + (top[i] - v) * 0.65), 0.11, DEEP, 0.105, 12);
    s.slab([[-0.48, -0.61], [2.66, -0.61], [2.94, -0.46], [-0.48, -0.46]], z - 0.085, z + 0.085, DEEP, at);
    for (const x of [-0.24, 0.86, 1.96, 2.74]) {
      s.bar(at(x, -0.49, z - 0.51), at(x, -0.49, z + 0.51), 0.077, OLIVE, 0.077, 4);
      for (const offset of [-0.4, 0.4]) s.bar(at(x, -0.59, z), at(x, -0.31, z + offset), 0.047, STEEL, 0.047, 4);
    }
    const edge = z * 1.91;
    for (const sign of [-1, 1]) {
      s.bar(at(-0.72, -0.46, edge), at(-0.72 + sign * 0.35, 0, edge), 0.019, DEEP);
      s.bar(at(-0.72 + sign * 0.35, 0, edge), at(-0.72, 0.33, edge), 0.019, DEEP);
    }
    s.bar(at(-0.72, -0.46, edge), at(-0.72, -0.46, z), 0.035, DEEP);
  }
  for (const z of [-1.2, -0.4, 0.4, 1.2]) {
    // The upper and lower chords of each open rail, with diagonal webs between them.
    for (const y of [-0.48, -0.265]) s.slab([[-0.86, y], [3.02, y], [3.02, y + 0.045], [-0.86, y + 0.045]], z - 0.074, z + 0.074, DEEP, at);
    for (let k = 0; k < 14; k++) {
      const x = -0.85 + k * 0.275, y = k % 2 ? -0.25 : -0.46;
      s.bar(at(x, y, z), at(x + 0.275, -0.71 - y, z), 0.028, STEEL, 0.028, 4);
    }
    for (const x of [-0.63, 1.84, 2.83]) s.slab([[x, -0.26], [x + 0.16, -0.26], [x + 0.13, -0.17], [x + 0.03, -0.17]], z - 0.07, z + 0.07, STEEL, at);
    s.bar(at(-0.85, -0.37, z), at(-1.02, -0.1, z), 0.035, RUBBER, 0.05, 7);
    const tail = at(-1, 0, z);
    s.turned(tail, way, [[0.13, 0], [0.12, 0.1], [0, 0.14], [0, 0.184]], RUBBER, 20);
    s.turned(tail, way, [[0, 0.184], [0.05, 0.2], [4.55, 0.2]], MISSILE, 24);
    s.turned(tail, way, [[4.54, 0.201], [4.75, 0.19], [4.96, 0.164], [5.18, 0.12], [5.39, 0.062], [5.55, 0]], NOSE, 24);
    for (const [from, to] of [[0.04, 0.095], [0.62, 0.64], [1.14, 1.16], [3.05, 3.07], [4.42, 4.55]])
      s.turned(tail, way, [[from, 0.2], [from, 0.204], [to, 0.204], [to, 0.2]], BAND, 24);
    for (const turn of [0.25, 0.75, 1.25, 1.75]) {
      const [v, w] = [Math.sin(turn * Math.PI), Math.cos(turn * Math.PI)];
      const fin = (shape: Point[], paint: Paint) =>
        s.slab(shape, -0.011, 0.011, paint, (x, r, off) => at(x - 1, r * v + off * w, z + r * w - off * v));
      fin([[1.45, 0.19], [1.55, 0.43], [2.61, 0.43], [3.14, 0.19]], FIN);
      fin([[0.06, 0.19], [0.02, 0.43], [0.3, 0.43], [0.5, 0.19]], FIN);
    }
  }
}
/** All its corners, ten numbers each, and how many belong to the hull and to the hull and turret. */
export function launcher() {
  const s = new Model();
  hull(s);
  const lower = s.data.length / 10;
  turret(s);
  const bare = s.data.length / 10;
  missiles(s);
  return { data: new Float32Array(s.data), hull: lower, bare };
}
