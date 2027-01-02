// The cockpit of a jet as its pilot sees it, drawn into the jet that one flies (Craft in beam-flight.ts). tools/fine_cockpits.py
// builds it, and beam-displays.ts draws what its screens and dials show.
import { decode } from "./airframes.ts";
import type { MeshPart } from "./airframes.ts";
import { dials, screens } from "./beam-displays.ts";
import type { Page, Readings, See } from "./beam-displays.ts";
import { free, upload } from "./beam-flight.ts";
import type { Craft, Flight, Piece } from "./beam-flight.ts";
import type { Program } from "./beam-scene.ts";
import { jets } from "./jets.ts";

/** Where the pilot's eyes are, ahead and up, and boxes round the jet's own plainer cockpit, which makes room: two corners each,
 *  ahead, up and to the right. In the models' own units, as tools/fine_cockpits.py prints them on its SEAT lines. */
interface Seat {
  eye: [ahead: number, up: number];
  cut: [number, number, number, number, number, number][];
}
const eagle: Seat = { eye: [0.9648, 0.1639], cut: [[0.837, -0.0407, -0.0926, 1.2778, 0.126, 0.0926], [1.0519, 0.0833, -0.0713, 1.25, 0.1778, 0.0713], [0.8444, 0.0833, -0.0713, 1.0333, 0.2426, 0.0713], [1.0296, 0.107, -0.17, 1.11, 0.33, 0.17]] };
export const SEATS: Record<string, Seat> = {
  f16: { eye: [0.714, 0.1709], cut: [[0.5465, -0.0535, -0.1093, 1.1, 0.1047, 0.1093], [0.8023, 0.0814, -0.0779, 1.0581, 0.1977, 0.0779], [0.5581, 0.0814, -0.0837, 0.8256, 0.2442, 0.0837]] },
  f35: { eye: [1.0257, 0.1989], cut: [[0.8795, -0.0545, -0.1182, 1.3409, 0.0909, 0.1182], [1.1568, 0.0682, -0.0886, 1.3295, 0.1591, 0.0886], [0.8795, 0.0682, -0.0909, 1.0932, 0.2273, 0.0909]] },
  fa18c: { eye: [0.7688, 0.1969], cut: [[0.65, -0.0167, -0.0979, 1.1125, 0.1458, 0.0979], [0.8917, 0.125, -0.0698, 1.0729, 0.2177, 0.0698], [0.65, 0.125, -0.075, 0.825, 0.2833, 0.075], [0.818, 0.142, -0.18, 0.91, 0.37, 0.18]] },
  fa18e: { eye: [0.8412, 0.1853], cut: [[0.7294, -0.0157, -0.0922, 1.1647, 0.1373, 0.0922], [0.9569, 0.1176, -0.0657, 1.1275, 0.2049, 0.0657], [0.7294, 0.1176, -0.0706, 0.8941, 0.2667, 0.0706], [0.886, 0.133, -0.17, 0.975, 0.35, 0.17]] },
  f15c: eagle, f15e: eagle, f15ex: eagle,
};
/** Nothing of one's own jet is nearer to the eye, or further off, in metres. */
const NEAR = 0.04,
  FAR = 60;
/** The texture unit that the pages take turns on: KestrelBeam and its camera have those below. */
const UNIT = 24;
/** Pixels to a metre of a screen, and how many may be drawn anew for each picture: the head-up display always is. */
const SHARP = 3400,
  PACE = 420_000;
const DEGREE = Math.PI / 180;
const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));
type Vector = [number, number, number];
const dot = (a: ArrayLike<number>, b: ArrayLike<number>) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a: ArrayLike<number>, b: ArrayLike<number>): Vector => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];

/** A screen and where it stands in the model: its lower left corner and the ways along its foot and up its side, all of it. */
export interface Frame {
  corner: Vector;
  across: Vector;
  up: Vector;
}
/** Write into a screen's vertices, in place of their colour, where on its page each lies. Its `axis` is the way to the right. */
export function frame({ vertices: v, axis, pivot }: MeshPart): Frame {
  const out = [v[3], v[4], v[5]],
    ways = [axis, cross(out, axis)];
  const ends = ways.map((way) => {
    const along = Array.from({ length: v.length / 10 }, (_, i) => dot(way, v.subarray(10 * i, 10 * i + 3)));
    return [Math.min(...along), Math.max(...along)];
  });
  const deep = dot(out, v);
  for (let i = 0; i < v.length; i += 10)
    ways.forEach((way, k) => {
      const [a, b] = ends[k],
        t = (dot(way, v.subarray(i, i + 3)) - a) / (b - a);
      v[i + 6 + k] = k ? 1 - t : t; // a page begins at the top
    });
  return {
    corner: [0, 1, 2].map((i) => pivot[i] + out[i] * deep + ways[0][i] * ends[0][0] + ways[1][i] * ends[1][0]) as Vector,
    across: [0, 1, 2].map((i) => ways[0][i] * (ends[0][1] - ends[0][0])) as Vector,
    up: [0, 1, 2].map((i) => ways[1][i] * (ends[1][1] - ends[1][0])) as Vector,
  };
}
/** Where the line of sight from an eye along `way` goes through a frame: from 0 to 1 along its foot and up its side. */
export function through({ corner, across, up }: Frame, eye: Vector, way: ArrayLike<number>): [number, number] | null {
  const to = corner.map((v, i) => v - eye[i]) as Vector,
    flat = cross(across, up),
    t = dot(to, flat) / dot(way, flat);
  if (!(t > 0)) return null;
  const at = to.map((v, i) => way[i] * t - v) as Vector;
  return [dot(at, across) / dot(across, across), dot(at, up) / dot(up, up)];
}
/** The visor of the F-35's helmet, which shows what a head-up display would: a pane before the eye that only its symbols are seen of. */
function visor([x, y]: Seat["eye"]): MeshPart {
  const [far, wide, low, high] = [0.5, 0.17, -0.15, 0.1],
    at = [[low, -wide], [low, wide], [high, wide], [high, -wide]];
  return {
    name: "Screen_hud", pivot: [0, 0, 0], axis: [0, 0, 1], reach: 0, indices: new Uint16Array([0, 1, 2, 0, 2, 3]),
    vertices: new Float32Array(at.flatMap(([up, side]) => [x + far, y + up, side, -1, 0, 0, 0, 0, 0, 0])),
  };
}

interface Pane {
  piece: Piece;
  page: Page;
  kind: number;
  frame: Frame;
  ink: CanvasRenderingContext2D;
  texture: WebGLTexture;
}
export class Cabin {
  declare gl: WebGL2RenderingContext;
  declare seat: Seat;
  /** Where the eyes are, in metres. */
  declare eye: [number, number];
  declare cut: Float32Array;
  declare solids: Piece[];
  declare panes: Pane[];
  readings: Readings | null = null;
  /** The pane to draw next. */
  private turn = 0;

  /** `metre`: how many metres a unit of the model is. */
  constructor(gl: WebGL2RenderingContext, id: string, parts: MeshPart[], metre: number) {
    const seat = SEATS[id];
    Object.assign(this, { gl, seat, eye: seat.eye.map((v) => v * metre), cut: new Float32Array(24) });
    this.cut.set(seat.cut.flat().map((v) => v * metre));
    const shown = parts.filter(({ name }) => name.startsWith("Screen_"));
    this.solids = parts.filter((part) => !shown.includes(part)).map((part) => upload(gl, part));
    if (!shown.some(({ name }) => name === "Screen_hud")) shown.push(visor(seat.eye));
    this.panes = shown.map((part) => {
      const name = part.name.slice(7),
        place = frame(part),
        [wide, high] = [place.across, place.up].map((way) => Math.hypot(...way) * metre * SHARP),
        ink = document.createElement("canvas").getContext("2d", { alpha: false })!,
        texture = gl.createTexture();
      const fit = Math.min(1, (name === "hud" ? 1280 : 2048) / wide);
      [ink.canvas.width, ink.canvas.height] = [wide, high].map((v) => Math.round(Math.max(v * fit, 64)));
      gl.activeTexture(gl.TEXTURE0 + UNIT);
      gl.bindTexture(gl.TEXTURE_2D, texture);
      for (const p of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, p, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      return { piece: upload(gl, part), page: screens[name] ?? dials[name], kind: name === "hud" ? 2 : Number(name in dials), frame: place, ink, texture };
    });
  }
  clear() {
    free(this.gl, [...this.solids, ...this.panes.map(({ piece }) => piece)]);
    for (const { texture } of this.panes) this.gl.deleteTexture(texture);
  }

  /** Draw the pages anew: the symbols that lie over the world every time, the others in turn. */
  update(readings: Readings) {
    const { panes } = this,
      first = !this.readings;
    this.readings = readings;
    let left = first ? Infinity : PACE;
    for (const pane of panes) if (pane.kind === 2) this.write(pane);
    for (let k = 0; k < panes.length && left > 0; k++) {
      const pane = panes[(this.turn = (this.turn + 1) % panes.length)];
      if (pane.kind === 2) continue;
      this.write(pane);
      left -= pane.ink.canvas.width * pane.ink.canvas.height;
    }
  }
  private write({ page, ink, texture, frame: place }: Pane) {
    const { gl, seat } = this,
      { width, height } = ink.canvas,
      w = (50 * width) / height,
      { forward, right, up } = this.readings!.flight.axes();
    const see: See = (way) => {
      const spot = through(place, [...seat.eye, 0], [dot(way, forward), dot(way, up), dot(way, right)]);
      return spot && [(2 * spot[0] - 1) * w, 50 - 100 * spot[1]];
    };
    ink.setTransform(height / 100, 0, 0, height / 100, width / 2, height / 2);
    ink.lineJoin = "round";
    page(ink, w, this.readings!, see);
    gl.activeTexture(gl.TEXTURE0 + UNIT);
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, ink.canvas);
    gl.generateMipmap(gl.TEXTURE_2D);
  }

  // --- what Craft.draw calls

  /** Draw from so near the eye as a switch is. */
  lens(at: Program["at"], lens: ArrayLike<number>) {
    this.gl.uniform4f(at("lens"), lens[0], lens[1], (FAR + NEAR) / (FAR - NEAR), (-2 * FAR * NEAR) / (FAR - NEAR));
  }
  carve(at: Program["at"]) {
    this.gl.uniform3fv(at("cut"), this.cut);
  }
  /** The cockpit itself, or its `glass`. */
  draw({ at }: Program, flight: Flight, glass: boolean) {
    const { gl } = this;
    gl.uniform1i(at("seat"), 1);
    gl.uniform2f(at("iris"), 0, 0);
    gl.uniform1f(at("hot"), 0);
    for (const piece of this.solids) {
      if ((piece.name === "Glass") !== glass) continue;
      const { axis, angle } = this.hold(piece, flight);
      gl.uniform3fv(at("pivot"), piece.pivot);
      gl.uniform3fv(at("axis"), axis);
      gl.uniform2f(at("turn"), Math.cos(angle), Math.sin(angle));
      gl.bindVertexArray(piece.vao);
      gl.drawElements(gl.TRIANGLES, piece.count, piece.type, 0);
    }
  }
  /** How the stick and the throttle stand. A stick on the right hardly moves: it feels how hard it is pushed. */
  private hold({ name, axis }: Piece, { hands, throttle }: Flight): { axis: number[]; angle: number } {
    if (name.startsWith("Hinge_throttle")) return { axis, angle: DEGREE * (throttle < 0.7 ? -19 + 47 * throttle : 14 + 50 * (throttle - 0.7)) }; // idle, full dry power, afterburner
    if (!name.startsWith("Hinge_stick") || !hands) return { axis, angle: 0 };
    const { roll, pull } = hands.controls,
      most = this.side ? 4 : 15,
      long = Math.hypot(roll, pull);
    return long < 1e-3 ? { axis, angle: 0 } : { axis: [roll / long, 0, pull / long], angle: DEGREE * most * Math.min(1, long) };
  }
  /** Whether the stick stands beside the pilot. */
  private get side() {
    return this.solids.some(({ name, pivot }) => name.startsWith("Hinge_stick") && Math.abs(pivot[2]) > 0.02);
  }
  /** The screens, or the symbols on the `glass`. */
  show({ at }: Program, glass: boolean) {
    const { gl } = this;
    gl.uniform1i(at("page"), UNIT);
    gl.uniform2f(at("turn"), 1, 0);
    gl.activeTexture(gl.TEXTURE0 + UNIT);
    if (glass) gl.blendFuncSeparate(gl.ONE, gl.ONE_MINUS_SRC_ALPHA, gl.ZERO, gl.ONE_MINUS_SRC_ALPHA);
    for (const { piece, kind, texture } of this.panes) {
      if ((kind === 2) !== glass) continue;
      gl.uniform1i(at("kind"), kind);
      gl.uniform3fv(at("pivot"), piece.pivot);
      gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.bindVertexArray(piece.vao);
      gl.drawElements(gl.TRIANGLES, piece.count, piece.type, 0);
    }
  }
}

/** Fetch the cockpit of a jet. Until it is there, or without it, one looks out from the nose. */
export async function sit(craft: Craft) {
  const { id } = craft;
  if (craft.cabin || !craft.parts.length || !Object.hasOwn(SEATS, id)) return;
  const response = await fetch(`assets/aircraft/${id}-cockpit.glb`);
  if (!response.ok) throw new Error(`The cockpit did not load (${response.status})`);
  const parts = decode(await response.arrayBuffer());
  if (craft.id === id && !craft.cabin) craft.cabin = new Cabin(craft.gl, id, parts, jets[id].size / craft.span);
}
