// What V-BAT Sim draws: a moonlit sea without edges, the vessels on it and the V-BAT, as the eye, a low-light camera or an infrared one sees them.
// Everything is placed relative to the camera, so nothing shakes 40 km from where the patrol began.
import { decode } from "./airframes.ts";
import { Explosion, blastShaders } from "./explosion.ts";
import * as glsl from "./shaders/vbat.ts";
import type { Program } from "./beam-scene.ts";
import type { Blast } from "./explosion.ts";
import { Shape } from "./shapes.ts";
import type { Paint } from "./shapes.ts";
import type { Vec3 } from "./beam-model.ts";

export interface Axes {
  forward: Vec3;
  right: Vec3;
  up: Vec3;
}
/** A heading clockwise from north, then the nose up, then the right wing down. */
export function axes(yaw: number, pitch = 0, roll = 0): Axes {
  const [sy, cy, sp, cp, sr, cr] = [yaw, pitch, roll].flatMap((a) => [Math.sin(a), Math.cos(a)]);
  const flat = [cy, -sy, 0],
    high = [-sy * sp, -cy * sp, cp];
  return {
    forward: [sy * cp, cy * cp, sp],
    right: flat.map((v, i) => v * cr - high[i] * sr) as Vec3,
    up: high.map((v, i) => v * cr + flat[i] * sr) as Vec3,
  };
}

/** Which picture: the eye, the low-light camera, infrared with heat in white, or in black. */
export type Mode = 0 | 1 | 2 | 3;
export type ModelName = "vbat" | "cutter" | "lri" | "oth" | "helo" | "skiff" | "lpv" | "panga" | "longliner" | "cargo" | "bale";
export interface Thing {
  model: ModelName;
  p: Vec3;
  axes: Axes;
  /** Radians its rotors have turned. */
  spin?: number;
  /** How much its own lights show it. */
  glow?: number;
}
export interface Lamp {
  p: Vec3;
  color: Vec3;
  /** Metres at which it lights the sea and the decks well. 0 is a mark to be seen by. */
  reach: number;
  /** It only lights what is round it: the fire that it comes from is drawn already. */
  bare?: boolean;
}
export interface Wake {
  x: number;
  y: number;
  heading: number;
  speed: number;
  length: number;
  beam: number;
}
export interface Shot {
  eye: Vec3;
  axes: Axes;
  lens: [number, number];
  near: number;
  mode: Mode;
  t: number;
  things: Thing[];
  lamps: Lamp[];
  wakes: Wake[];
  /** A V-BAT that was just lost. */
  blast?: Blast;
}

const WAVES = 18,
  WAKES = 10,
  LAMPS = 4;
/** To the moon, three quarters full, in the west. */
const MOON: Vec3 = [-0.62, 0.46, 0.635];

const common = glsl.common({ LAMPS, moon: MOON.join(",") }),
  seaFragment = glsl.seaFragment({ WAVES, WAKES, LAMPS }),
  thingFragment = glsl.thingFragment({ LAMPS }),
  boom = blastShaders(glsl.world);

const WHITE: Paint = [0.72, 0.74, 0.74, 0.44],
  GREY: Paint = [0.2, 0.22, 0.23, 0.43],
  BUFF: Paint = [0.55, 0.38, 0.18, 0.5],
  DARK: Paint = [0.03, 0.035, 0.04, 0.4],
  RED: Paint = [0.62, 0.05, 0.02, 0.44],
  BLUE: Paint = [0.01, 0.05, 0.22, 0.44],
  WINDOW: Paint = [0.02, 0.03, 0.04, 0.38],
  HOT: Paint = [0.05, 0.05, 0.05, 1.05];
const lampPaint = (r: number, g: number, b: number): Paint => [r, g, b, 2.6];

/** The skin of a hull. t runs from the stern to the bow, v from -1 at the keel over 0 at the water to 1 at the deck. */
type Skin = (t: number, v: number) => [x: number, y: number, half: number];
interface Hull {
  length: number;
  beam: number;
  deck: number;
  draft: number;
  /** How much higher the bow stands, how far it leans out, and how much narrower the stern is. */
  sheer: number;
  rake: number;
  stern: number;
  /** Where the hull begins to narrow to the bow. */
  waist: number;
}
const skin = ({ length, beam, deck, draft, sheer, rake, stern, waist }: Hull): Skin => (t, v) => {
  const tail = Math.min(1, t / 0.35),
    nose = Math.max(0, (t - waist) / (1 - waist));
  const plan = (beam / 2) * (stern + (1 - stern) * tail * (2 - tail)) * Math.pow(1 - Math.pow(nose, 2.3), 0.9),
    water = plan * (0.93 - 0.45 * nose * nose);
  return [(t - 0.5) * length + rake * (v - 1) * nose * nose, v > 0 ? v * deck * (1 + sheer * nose * nose) : v * draft, v > 0 ? water + (plan - water) * v : water * (1 + 0.75 * v)];
};
function hull(shape: Shape, form: Hull, paint: Paint, floor: Paint, low = paint, steps = 30) {
  const at = skin(form),
    rows = [-1, -0.45, 0, 0.12, 0.55, 1];
  for (const side of [-1, 1])
    for (let k = 0; k < steps; k++)
      for (let r = 0; r + 1 < rows.length; r++) {
        const corner = (t: number, v: number) => {
          const [x, y, half] = at(t / steps, v);
          return [x, y, half * side];
        };
        shape.face([corner(k, rows[r]), corner(k + 1, rows[r]), corner(k + 1, rows[r + 1]), corner(k, rows[r + 1])], rows[r] < 0 ? low : paint);
      }
  for (let k = 0; k < steps; k++) {
    const [[x, y, a], [X, Y, b]] = [at(k / steps, 1), at((k + 1) / steps, 1)];
    shape.face([[x, y, -a], [X, Y, -b], [X, Y, b], [x, y, a]], floor);
  }
  const back = rows.map((v) => at(0, v));
  for (let r = 0; r + 1 < rows.length; r++) shape.face([[back[r][0], back[r][1], -back[r][2]], [back[r][0], back[r][1], back[r][2]], [back[r + 1][0], back[r + 1][1], back[r + 1][2]], [back[r + 1][0], back[r + 1][1], -back[r + 1][2]]], paint);
  return at;
}
/** Paint a patch on both sides of a hull: a band that leans forward by `lean` lengths from its foot to its head. */
function band(shape: Shape, at: Skin, from: number, to: number, lean: number, paint: Paint, low = 0.02, high = 0.995) {
  const steps = 8;
  for (const side of [-1, 1])
    for (let r = 0; r < steps; r++) {
      const corner = (t: number, k: number) => {
        const v = low + ((high - low) * k) / steps,
          [x, y, half] = at(t + lean * v, v);
        return [x, y, (half + 0.05) * side];
      };
      shape.face([corner(from, r), corner(to, r), corner(to, r + 1), corner(from, r + 1)], paint);
    }
}
/** Letters on both sides of a hull, read off a small drawing of the text and set as rows of little patches. */
function letters(shape: Shape, at: Skin, text: string, from: number, to: number, low: number, high: number, paint: Paint) {
  const ctx = document.createElement("canvas").getContext("2d", { willReadFrequently: true })!;
  const font = "700 22px Arial, sans-serif";
  ctx.font = font;
  const wide = (ctx.canvas.width = Math.ceil(ctx.measureText(text).width) + 2),
    tall = (ctx.canvas.height = 18);
  ctx.font = font;
  ctx.fillText(text, 1, 17);
  const { data } = ctx.getImageData(0, 0, wide, tall);
  for (const side of [-1, 1])
    for (let row = 0; row < tall; row++)
      for (let col = 0; col < wide; col++) {
        const first = col;
        while (col < wide && data[4 * (row * wide + col) + 3] > 110) col++;
        if (col === first) continue;
        const corner = (c: number, r: number) => {
          const share = c / wide,
            v = high - ((high - low) * r) / tall,
            [x, y, half] = at(side > 0 ? from + (to - from) * share : to - (to - from) * share, v);
          return [x, y, (half + 0.06) * side];
        };
        shape.face([corner(first, row), corner(col, row), corner(col, row + 1), corner(first, row + 1)], paint);
      }
}
/** The Coast Guard's slash: a broad red band, a thin white gap and a blue one, leaning forward. */
function slash(shape: Shape, at: Skin, from: number, wide: number, lean: number) {
  band(shape, at, from, from + wide, lean, BLUE);
  band(shape, at, from + wide * 1.45, from + wide * 4.6, lean, RED);
}

/** A Legend-class national security cutter: 418 ft long and 54 ft wide, a 57 mm gun ahead and a flight deck behind two hangars. */
function cutter() {
  const s = new Shape();
  const at = hull(s, { length: 127.4, beam: 16.5, deck: 7.4, draft: 6, sheer: 0.45, rake: 9, stern: 0.86, waist: 0.5 }, WHITE, GREY, [0.2, 0.03, 0.02, 0.42], 48);
  slash(s, at, 0.765, 0.0125, 0.075);
  letters(s, at, "U.S. COAST GUARD", 0.3, 0.66, 0.36, 0.78, DARK);
  letters(s, at, "758", 0.875, 0.93, 0.62, 0.9, DARK);
  const y = 7.4;
  // The house, with sides that lean in, and the hangars at its end.
  s.box([-24, 26], [y, y + 5.6], [-7.6, 7.6], WHITE, [1, 0, 0.7]);
  s.box([-24.08, -23.9], [y + 0.2, y + 4.8], [-6.2, -0.6], [0.3, 0.32, 0.33, 0.5]);
  s.box([-24.08, -23.9], [y + 0.2, y + 4.8], [0.6, 6.2], [0.3, 0.32, 0.33, 0.5]);
  s.box([-24.12, -23.88], [y + 5, y + 5.25], [-5.5, 5.5], lampPaint(0.9, 0.75, 0.5));
  s.box([-2, 24], [y + 5.6, y + 8.6], [-6.4, 6.4], WHITE, [1.2, 1, 0.5]);
  // The bridge, its windows right round.
  s.box([10, 23], [y + 8.6, y + 9.7], [-7, 7], WHITE);
  s.box([10.4, 22.9], [y + 9.7, y + 10.9], [-6.8, 6.8], WINDOW, [-0.3, 0, -0.1]);
  s.box([10, 23.2], [y + 10.9, y + 11.6], [-7, 7], WHITE, [0.5, 0.3, 0.5]);
  // The mast with its radars, buff as on all white cutters, and the funnel.
  s.box([6, 10], [y + 8.6, y + 17], [-1.8, 1.8], BUFF, [1.2, 0.9, 1]);
  s.bar([8, y + 17, 0], [8, y + 27, 0], 0.45, BUFF, 0.15);
  s.box([6.8, 9.2], [y + 19.5, y + 19.8], [-4, 4], BUFF);
  s.bar([8, y + 17, 0], [8, y + 18.8, 0], 1.3, WHITE, 1.1, 14);
  s.bar([15, y + 11.6, 0], [15, y + 14.4, 0], 1.5, WHITE, 0.9, 14);
  s.box([-10, -2.5], [y + 5.6, y + 13], [-3, 3], WHITE, [1, 1.6, 0.6]);
  s.box([-8.6, -4], [y + 13, y + 14], [-2, 2], [0.04, 0.04, 0.04, 1], [0.5, 0.5, 0.3]);
  band(s, (t, v) => [-10 + 7.5 * t + (t < 0.5 ? 1.6 : -1) * v, y + 5.6 + 7.4 * v, 3 - 0.6 * v], 0.3, 0.6, 0.16, RED, 0.3, 0.8);
  // The gun, and the one that guards the stern on top of the hangar.
  s.bar([39, y + 1.2, 0], [39, y + 3.4, 0], 2, WHITE, 1.4, 12);
  s.bar([40, y + 3, 0], [45, y + 3.9, 0], 0.16, GREY);
  s.box([26, 34], [y, y + 2.6], [-5, 5], WHITE, [1.5, 0, 0.8]);
  s.bar([-19, y + 5.6, 0], [-19, y + 8.6, 0], 0.9, WHITE, 0.8, 12);
  s.bar([-19, y + 8.6, 0], [-19, y + 9.6, 0], 0.8, WHITE, 0.2, 12);
  for (const side of [-1, 1]) {
    s.bar([2, y + 8.6, 4.6 * side], [2, y + 10, 4.6 * side], 0.9, WHITE, 0.9, 12);
    // Rails along the foredeck.
    for (let k = 0; k < 12; k++) {
      const [x, h, half] = at(0.79 + k * 0.016, 1);
      s.bar([x, h, half * side], [x, h + 1.1, half * side], 0.035, GREY, 0.035, 4);
    }
  }
  // The flight deck: a circle, its middle line, and the open stern where the boats run out on a ramp.
  const middle = -40,
    line: Paint = [0.75, 0.75, 0.7, 0.44];
  for (let k = 0; k < 40; k++) {
    const p = (r: number, a: number) => [middle + r * Math.cos((a * Math.PI) / 20), y + 0.04, r * Math.sin((a * Math.PI) / 20)];
    s.face([p(5.6, k), p(5.6, k + 1), p(6, k + 1), p(6, k)], line);
  }
  s.face([[-54, y + 0.04, -0.15], [-24.5, y + 0.04, -0.15], [-24.5, y + 0.04, 0.15], [-54, y + 0.04, 0.15]], line);
  for (const side of [-1, 1]) s.face([[-54, y + 0.04, side * 6.6], [-24.5, y + 0.04, side * 6.6], [-24.5, y + 0.04, side * 6.9], [-54, y + 0.04, side * 6.9]], line);
  s.box([-63.8, -63.6], [0.4, 6.4], [-3, 3], DARK);
  for (let k = 0; k < 10; k++) for (const side of [-1, 1]) s.box([-55 + 3.2 * k, -54.8 + 3.2 * k], [y, y + 0.12], [side * 7.05 - 0.1, side * 7.05 + 0.1], lampPaint(0.1, 0.5, 0.25));
  return s;
}
/** The boats that chase: the 35 ft Long Range Interceptor with a cabin and the 26 ft Over the Horizon boat with a console. */
function chaser(long: boolean) {
  const s = new Shape(),
    length = long ? 10.7 : 7.9,
    beam = long ? 3 : 2.6,
    alloy: Paint = [0.34, 0.36, 0.37, 0.46];
  const at = hull(s, { length, beam, deck: 0.95, draft: 0.5, sheer: 0.35, rake: 1.3, stern: 0.94, waist: 0.45 }, alloy, GREY, GREY, 18);
  slash(s, at, 0.68, 0.02, 0.06);
  letters(s, at, "COAST GUARD", 0.18, 0.62, 0.3, 0.75, DARK);
  const tube: Paint = [0.05, 0.05, 0.055, 0.42];
  for (const side of [-1, 1])
    for (let k = 0; k < 12; k++) {
      const [[x, y, a], [X, Y, b]] = [at(k / 12, 1), at((k + 1) / 12, 1)];
      s.bar([x, y, a * side], [X, Y, b * side], 0.21, tube);
    }
  const front = long ? 1.6 : 0.9;
  if (long) {
    s.box([-1.8, front], [0.9, 1.9], [-1, 1], alloy, [0.25, 0, 0.05]);
    s.box([-1.7, front - 0.25], [1.9, 2.55], [-0.95, 0.95], WINDOW, [0.4, 0.05, 0.08]);
    s.box([-2.4, front - 0.5], [2.55, 2.68], [-0.95, 0.95], alloy);
  } else {
    s.box([-0.4, front], [0.9, 2], [-0.5, 0.5], alloy, [0.35, 0, 0.05]);
    s.box([-1, front], [2.6, 2.7], [-0.8, 0.8], GREY);
    for (const side of [-1, 1]) s.bar([-0.6, 0.9, 0.7 * side], [-0.6, 2.6, 0.7 * side], 0.04, GREY);
  }
  s.bar([-1.6, 2.6, 0], [-1.6, 3.5, 0], 0.05, GREY);
  s.box([-1.75, -1.45], [3.4, 3.55], [-0.45, 0.45], WHITE);
  for (const [x, z] of long ? [[-2.6, 0.6], [-2.6, -0.6], [-3.4, 0], [2.6, 0.4]] : [[-0.9, 0.35], [-0.9, -0.35], [-1.9, 0.5], [-1.9, -0.5]]) s.person(x, 0.9, z);
  for (const side of [-0.45, 0.45]) long ? s.box([-length / 2 + 0.2, -length / 2 + 1.7], [0.9, 1.4], [side - 0.4, side + 0.4], [0.1, 0.1, 0.1, 0.85], [0.1, 0.1, 0.05]) : s.outboard(-length / 2, 0.9, side);
  return s;
}
/** What fishermen and smugglers both use: a long open skiff with a high bow. */
function skiff(smuggler: boolean) {
  const s = new Shape(),
    length = smuggler ? 12 : 8;
  hull(s, { length, beam: smuggler ? 2.6 : 2, deck: 0.85, draft: 0.35, sheer: 0.75, rake: 1.6, stern: 0.8, waist: 0.35 }, smuggler ? [0.07, 0.1, 0.13, 0.42] : [0.5, 0.55, 0.5, 0.42], smuggler ? [0.06, 0.08, 0.1, 0.43] : [0.35, 0.35, 0.3, 0.43], undefined, 18);
  if (!smuggler) {
    s.outboard(-length / 2, 0.85, 0);
    s.person(-2.4, 0.8, 0.2);
    s.person(0.6, 0.8, -0.5);
    s.box([-0.6, 1.4], [0.85, 1.15], [0.1, 0.8], [0.1, 0.22, 0.14, 0.38], [0.2, 0.3, 0.2]);
    s.bar([-1.2, 0.85, 0], [-1.2, 2.6, 0], 0.04, GREY);
    return s;
  }
  for (const z of [-0.62, 0, 0.62]) s.outboard(-length / 2, 0.85, z);
  for (const [x, z] of [[-4.6, 0.3], [-3.6, -0.4], [0.6, 0.5], [3.4, 0]]) s.person(x, 0.8, z);
  for (let k = 0; k < 6; k++) s.bar([-2.8 + 0.7 * (k % 3), 0.85, k < 3 ? -0.45 : 0.45], [-2.8 + 0.7 * (k % 3), 1.6, k < 3 ? -0.45 : 0.45], 0.28, [0.02, 0.08, 0.2, 0.5], 0.28, 10);
  for (let k = 0; k < 14; k++) {
    const [x, y, z] = [1.2 + 0.62 * (k % 4), 0.85 + 0.36 * Math.floor(k / 8), (k % 8 < 4 ? -0.36 : 0.36) * (k < 8 ? 1 : 0.7)];
    s.box([x - 0.27, x + 0.27], [y, y + 0.34], [z - 0.3, z + 0.3], [0.3, 0.27, 0.2, 0.36], [0.03, 0.03, 0.03]);
  }
  return s;
}
/** A low-profile vessel: a sealed hull that barely shows, with a cabin one can just see out of. */
function lowProfile() {
  const s = new Shape(),
    paint: Paint = [0.05, 0.09, 0.12, 0.4];
  hull(s, { length: 15, beam: 2.8, deck: 0.34, draft: 0.9, sheer: 0.5, rake: 2.2, stern: 0.7, waist: 0.4 }, paint, paint, undefined, 20);
  s.box([-3.6, 0.2], [0.3, 1.05], [-0.75, 0.75], [0.05, 0.09, 0.12, 0.5], [0.7, 0.4, 0.2]);
  s.box([-1.4, -0.42], [0.7, 0.92], [-0.62, 0.62], WINDOW);
  for (const side of [-0.5, 0.5]) {
    s.bar([-5.6, 0.3, side], [-5.6, 1.2, side], 0.09, HOT);
    s.bar([-5.6, 1.2, side], [-6.1, 1.25, side], 0.09, HOT);
  }
  s.box([-6.6, -4.6], [0.33, 0.4], [-0.7, 0.7], [0.05, 0.09, 0.12, 0.78]);
  s.person(-2.9, 0.75, 0);
  return s;
}
function longliner() {
  const s = new Shape();
  hull(s, { length: 24, beam: 6.4, deck: 2.4, draft: 2, sheer: 0.7, rake: 2.6, stern: 0.8, waist: 0.5 }, [0.1, 0.25, 0.4, 0.43], [0.35, 0.3, 0.22, 0.44], [0.3, 0.05, 0.03, 0.42], 22);
  s.box([-9, -2.5], [2.4, 5], [-2.2, 2.2], WHITE, [0.4, 0.1, 0.1]);
  s.box([-6, -2.6], [5, 7], [-1.8, 1.8], WHITE, [0.4, 0.1, 0.1]);
  s.box([-5.6, -2.55], [5.8, 6.6], [-1.72, 1.72], lampPaint(0.5, 0.4, 0.22), [0.32, 0.1, 0.05]);
  s.bar([-8, 5, 0], [-8, 8, 0], 0.4, [0.1, 0.1, 0.1, 1]);
  s.bar([2, 2.4, 0], [2, 11, 0], 0.16, GREY, 0.08);
  s.bar([2, 5, 0], [9, 8.5, 0], 0.1, GREY);
  s.bar([-3.5, 7, 0], [-3.5, 11, 0], 0.09, GREY);
  for (const [x, z] of [[1, 1.8], [3.5, -1.6], [5, 1.4], [-10.5, 0.8]]) s.person(x, 2.4, z);
  for (let k = 0; k < 6; k++) s.box([-1.6 + 1.1 * k, -0.8 + 1.1 * k], [2.4, 3], [-0.6, 0.6], [0.5, 0.22, 0.05, 0.42]);
  return s;
}
function cargo() {
  const s = new Shape();
  hull(s, { length: 200, beam: 32, deck: 12, draft: 10, sheer: 0.25, rake: 9, stern: 0.85, waist: 0.72 }, [0.04, 0.12, 0.1, 0.43], GREY, [0.3, 0.05, 0.04, 0.42], 40);
  s.box([-82, -66], [12, 40], [-14, 14], WHITE);
  s.box([-81, -65.9], [35, 37.5], [-15, 15], WINDOW);
  s.box([-80, -74], [40, 48], [-4, 4], [0.05, 0.1, 0.3, 0.95], [0.8, 0.8, 0.4]);
  const colors = [[0.35, 0.06, 0.03], [0.04, 0.12, 0.3], [0.05, 0.22, 0.12], [0.45, 0.42, 0.36], [0.4, 0.18, 0.03]];
  for (let row = 0; row < 11; row++)
    for (let stack = 0; stack < 5; stack++) {
      const high = 3 + ((row * 7 + stack * 3) % 4),
        x = -60 + 12.8 * row,
        z = -13.5 + 5.4 * stack;
      for (let k = 0; k < high; k++) s.box([x, x + 12.2], [12 + 2.6 * k, 14.55 + 2.6 * k], [z, z + 5.2], [...colors[(row * 3 + stack * 5 + k * 2) % 5], 0.42] as Paint);
    }
  return s;
}
/** The MH-65: a red-orange cabin, a tail with its fan inside the fin, and four blades. */
function helicopter() {
  const s = new Shape(),
    red: Paint = [0.62, 0.09, 0.03, 0.46];
  const ribs = [[4, 0.1, 0.1, -0.4], [3.4, 0.6, 0.55, -0.25], [2.4, 0.95, 0.95, 0], [0.8, 1.05, 1.12, 0.08], [-1.4, 1, 1.05, 0.12], [-2.8, 0.5, 0.6, 0.35], [-6.6, 0.22, 0.28, 0.55]];
  const ring = ([x, wide, tall, up]: number[]) => Array.from({ length: 12 }, (_, k) => [x, up + tall * Math.sin((k * Math.PI) / 6), wide * Math.cos((k * Math.PI) / 6)]);
  for (let r = 0; r + 1 < ribs.length; r++)
    for (let k = 0; k < 12; k++) {
      const [a, b] = [ring(ribs[r]), ring(ribs[r + 1])];
      s.face([a[k], a[(k + 1) % 12], b[(k + 1) % 12], b[k]], r === 1 && k > 0 && k < 5 ? WINDOW : r === 5 ? WHITE : red);
    }
  s.box([-2, 1.6], [1, 1.75], [-0.6, 0.6], [0.62, 0.09, 0.03, 0.7], [0.5, 0.6, 0.15]);
  s.box([-2.5, -1.9], [1.05, 1.5], [-0.45, 0.45], HOT);
  s.box([-7.6, -6.3], [0.1, 2.5], [-0.14, 0.14], red, [0.5, 0.1, 0]);
  s.box([-6.9, -6.2], [0.6, 0.72], [-1.5, 1.5], red);
  s.bar([-6.95, 0.95, -0.16], [-6.95, 0.95, 0.16], 0.42, DARK, 0.42, 14);
  for (const side of [-1, 1]) s.box([-1.4, 1], [-1.05, -0.75], [side * 1.05 - 0.15, side * 1.05 + 0.15], DARK);
  s.bar([0, 1.7, 0], [0, 2.2, 0], 0.16, GREY);
  s.box([1.6, 2.1], [-1.15, -0.8], [0.4, 0.8], WHITE);
  return s;
}
function blades() {
  const s = new Shape();
  for (let k = 0; k < 4; k++) {
    const [c, d] = [Math.cos((k * Math.PI) / 2), Math.sin((k * Math.PI) / 2)],
      p = (r: number, w: number) => [r * c - w * d, 0, r * d + w * c];
    s.face([p(0.3, -0.19), p(5.95, -0.19), p(5.95, 0.19), p(0.3, 0.19)], [0.06, 0.06, 0.06, 0.45]);
  }
  return s;
}
function bale() {
  const s = new Shape();
  s.box([-0.35, 0.35], [-0.12, 0.26], [-0.25, 0.25], [0.32, 0.29, 0.22, 0.62], [0.04, 0.04, 0.04]);
  return s;
}

interface Part {
  vao: WebGLVertexArrayObject;
  count: number;
  /** The kind of its indices. 0: it has none. */
  type: number;
  rotor: number;
  pivot: number[];
  axis: number[];
}

export class NightScene {
  declare canvas: HTMLCanvasElement;
  declare gl: WebGL2RenderingContext;
  private models = new Map<ModelName, { parts: Part[]; scale: number }>();
  private declare sea: ReturnType<NightScene["link"]>;
  private declare thing: ReturnType<NightScene["link"]>;
  private declare lamp: ReturnType<NightScene["link"]>;
  private declare explosion: Explosion;
  private declare empty: WebGLVertexArrayObject;
  private declare lampArray: { vao: WebGLVertexArrayObject; buffer: WebGLBuffer };
  /** Length, direction, steepness and speed of each wave: a long swell from the south-west under a light wind from the south-east. */
  private waves = Array.from({ length: WAVES }, (_, i) => {
    const long = 74 * Math.pow(0.74, i),
      k = (2 * Math.PI) / long,
      from = (i < 3 ? 0.75 : -0.6) + Math.sin(i * 12.9898) * (i < 3 ? 0.25 : 0.95);
    return { kx: k * Math.sin(from), ky: k * Math.cos(from), steep: i < 3 ? 0.075 : 0.085 + 0.055 * Math.min(1, (i - 3) / 8), rate: Math.sqrt(9.81 * k) };
  });

  constructor(canvas: HTMLCanvasElement) {
    this.canvas = canvas;
    const gl = canvas.getContext("webgl2", { alpha: false, antialias: true, powerPreference: "high-performance" });
    if (!gl) throw Error("V-BAT Sim needs WebGL 2. Turn on graphics acceleration in the browser and reload.");
    this.gl = gl;
    this.sea = this.link(glsl.seaVertex, seaFragment);
    this.thing = this.link(glsl.thingVertex, thingFragment);
    this.lamp = this.link(glsl.lampVertex, glsl.lampFragment);
    this.explosion = new Explosion(gl, { fire: this.link(...boom.fire), spark: this.link(...boom.spark) });
    this.empty = gl.createVertexArray();
    const vao = gl.createVertexArray(),
      buffer = gl.createBuffer();
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    for (const [slot, size, offset] of [[0, 3, 0], [1, 4, 12]]) {
      gl.enableVertexAttribArray(slot);
      gl.vertexAttribPointer(slot, size, gl.FLOAT, false, 28, offset);
    }
    this.lampArray = { vao, buffer };
    const own: [ModelName, Shape][] = [["cutter", cutter()], ["lri", chaser(true)], ["oth", chaser(false)], ["skiff", skiff(true)], ["panga", skiff(false)], ["lpv", lowProfile()], ["longliner", longliner()], ["cargo", cargo()], ["helo", helicopter()], ["bale", bale()]];
    for (const [name, shape] of own) this.models.set(name, { parts: [this.part(new Float32Array(shape.data))], scale: 1 });
    this.models.get("helo")!.parts.push({ ...this.part(new Float32Array(blades().data)), rotor: 1, pivot: [0, 2.2, 0], axis: [0, 1, 0] });
  }
  /** The V-BAT is the hangar's own model, drawn to its length of 9 ft. */
  async load() {
    const response = await fetch("assets/aircraft/vbat.glb");
    if (!response.ok) throw new Error("The V-BAT did not load. Reload the page to try again.");
    const parts = decode(await response.arrayBuffer()).filter((part) => part.name !== "Stowed");
    let [low, high] = [Infinity, -Infinity];
    for (const { vertices, pivot } of parts) for (let i = 0; i < vertices.length; i += 10) (low = Math.min(low, vertices[i] + pivot[0])), (high = Math.max(high, vertices[i] + pivot[0]));
    this.models.set("vbat", {
      scale: 2.74 / (high - low),
      parts: parts.map(({ name, vertices, indices, pivot, axis }) => ({ ...this.part(vertices, indices), pivot, axis, rotor: name.startsWith("Rotor_") ? (name.includes("CCW") ? -1 : 1) : 0 })),
    });
  }
  private link(vertex: string, fragment: string): Program {
    const { gl } = this,
      program = gl.createProgram();
    for (const [kind, text] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, glsl.film + fragment]] as const) {
      const stage = gl.createShader(kind)!;
      gl.shaderSource(stage, common + text);
      gl.compileShader(stage);
      if (!gl.getShaderParameter(stage, gl.COMPILE_STATUS) && !gl.isContextLost()) throw Error(gl.getShaderInfoLog(stage)!);
      gl.attachShader(program, stage);
      gl.deleteShader(stage);
    }
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS) && !gl.isContextLost()) throw Error(gl.getProgramInfoLog(program)!);
    const places = new Map<string, WebGLUniformLocation | null>();
    return {
      program,
      at: (name: string) => {
        if (!places.has(name)) places.set(name, gl.getUniformLocation(program, name));
        return places.get(name)!;
      },
    };
  }
  private part(vertices: Float32Array<ArrayBuffer>, indices?: Uint16Array<ArrayBuffer> | Uint32Array<ArrayBuffer>): Part {
    const { gl } = this,
      vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, vertices, gl.STATIC_DRAW);
    if (indices) {
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, indices, gl.STATIC_DRAW);
    }
    for (const [slot, size, offset] of [[0, 3, 0], [1, 3, 12], [2, 4, 24]]) {
      gl.enableVertexAttribArray(slot);
      gl.vertexAttribPointer(slot, size, gl.FLOAT, false, 40, offset);
    }
    gl.bindVertexArray(null);
    return { vao, count: indices ? indices.length : vertices.length / 10, type: !indices ? 0 : indices instanceof Uint32Array ? gl.UNSIGNED_INT : gl.UNSIGNED_SHORT, rotor: 0, pivot: [0, 0, 0], axis: [0, 1, 0] };
  }

  draw({ eye, axes: { forward, right, up }, lens, near, mode, t, things, lamps, wakes, blast }: Shot) {
    const { gl, canvas } = this,
      from = (p: Vec3) => p.map((v, i) => v - eye[i]) as Vec3;
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.clear(gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LEQUAL); // the sky lies at the far end of the depth range
    const flood = lamps
      .filter((l) => l.reach)
      .sort((a, b) => Math.hypot(...from(a.p)) / a.reach - Math.hypot(...from(b.p)) / b.reach)
      .slice(0, LAMPS);
    const use = ({ program, at }: typeof this.sea) => {
      gl.useProgram(program);
      gl.uniformMatrix3fv(at("axes"), false, [...right, ...up, ...forward]);
      gl.uniform2fv(at("lens"), lens);
      gl.uniform1f(at("near"), near);
      gl.uniform1f(at("seconds"), t % 3600);
      gl.uniform1i(at("mode"), mode);
      gl.uniform4fv(at("lampAt"), Array.from({ length: LAMPS }, (_, i) => (flood[i] ? [...from(flood[i].p), flood[i].reach] : [0, 0, 0, 0])).flat());
      gl.uniform3fv(at("lampOf"), Array.from({ length: LAMPS }, (_, i) => flood[i]?.color ?? [0, 0, 0]).flat());
      return at;
    };

    let at = use(this.thing);
    for (const { model, p, axes: body, spin = 0, glow = 0 } of things) {
      const found = this.models.get(model);
      if (!found) continue;
      gl.uniformMatrix3fv(at("body"), false, [...body.forward, ...body.up, ...body.right].map((v) => v * found.scale));
      gl.uniform3fv(at("place"), from(p));
      gl.uniform1f(at("glow"), glow);
      gl.uniform1i(at("craft"), Number(model === "vbat"));
      for (const part of found.parts) {
        gl.uniform3fv(at("pivot"), part.pivot);
        gl.uniform3fv(at("axis"), part.axis);
        gl.uniform2f(at("turn"), Math.cos(spin * part.rotor), Math.sin(spin * part.rotor));
        gl.bindVertexArray(part.vao);
        if (part.type) gl.drawElements(gl.TRIANGLES, part.count, part.type, 0);
        else gl.drawArrays(gl.TRIANGLES, 0, part.count);
      }
    }

    at = use(this.sea);
    gl.uniform1f(at("height"), Math.max(0.5, eye[2]));
    gl.uniform1f(at("pixel"), 2 / (lens[1] * canvas.height));
    // The phase at the camera is worked out here, where numbers are exact far from the start.
    gl.uniform4fv(at("waves"), this.waves.flatMap(({ kx, ky, steep, rate }) => [kx, ky, (kx * eye[0] + ky * eye[1] - rate * t) % (2 * Math.PI), steep]));
    const closest = wakes.filter((w) => w.speed > 1).sort((a, b) => Math.hypot(a.x - eye[0], a.y - eye[1]) - Math.hypot(b.x - eye[0], b.y - eye[1])).slice(0, WAKES);
    // shortcut: a wake runs straight back from the boat, record its path if tight turns ever look wrong.
    gl.uniform4fv(at("wakeAt"), Array.from({ length: WAKES }, (_, i) => (closest[i] ? [closest[i].x - eye[0], closest[i].y - eye[1], Math.sin(closest[i].heading), Math.cos(closest[i].heading)] : [0, 0, 0, 1])).flat());
    gl.uniform4fv(at("wakeOf"), Array.from({ length: WAKES }, (_, i) => (closest[i] ? [closest[i].speed, closest[i].length, closest[i].beam, 0] : [0, 0, 0, 0])).flat());
    gl.bindVertexArray(this.empty);
    gl.drawArrays(gl.TRIANGLES, 0, 3);

    if (blast) this.explosion.draw({ ...blast, at: from(blast.at as Vec3) }, use);
    const marks = lamps.filter((l) => !l.bare);
    if (!marks.length || mode > 1) return;
    at = use(this.lamp);
    gl.uniform1f(at("tall"), canvas.height / 2);
    gl.bindVertexArray(this.lampArray.vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.lampArray.buffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(marks.flatMap((l) => [...from(l.p), ...l.color, l.reach ? 0.5 : 0.18])), gl.DYNAMIC_DRAW);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE);
    gl.depthMask(false);
    gl.drawArrays(gl.POINTS, 0, marks.length);
    gl.depthMask(true);
    gl.disable(gl.BLEND);
  }
}
