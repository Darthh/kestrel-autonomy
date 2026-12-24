// Paints the streets, paths, squares, water and shadows of ground.bin round the camera, for the ground
// shader and the maps. The satellite photo has 10 m pixels. This has 0.3 m close by and 1.4 m further out.
import { BLOCK, HALF, WIDTH } from "./pilot-model.ts";
import type { Plains, Solid } from "./pilot-model.ts";

/** Towards the sun. The shaders use the same direction. */
export const SUN = [0.831, -0.323, 0.453];
/** Metres across each painted square, and the share of it the camera may cross before it is painted again. */
export const WINDOWS = [620, 2800];
const SLACK = 0.14;

// Strokes [colour, metres wide, dashes] or a fill for each kind, in the order of build_flight_map.py.
type Stroke = [color: string, width: number, dash?: number[]];
const EARTH = "#8d7f63",
  GRIT = "#8b8577";
const GROUND: (string | Stroke[])[] = [
  "#00f", // open water: the shader looks for this blue
  "#837d70c0",
  "#a39c92",
  "#5f7d3f",
  "#b7a27a",
  "#94523f",
  "#6d6c6a",
  [[EARTH, 1.2]],
  [["#8d7f63d0", 2.8], ["#6f7446b0", 0.8]],
  [["#9a958b", 2]],
  [["#8d7f6370", 6.4], [EARTH, 4.4], ["#a3967a90", 1.1]],
  [["#8d7f6350", 4.8], ["#77746e", 3.8]],
  [["#8d7f6360", 7.4], ["#716e68", 5.6]],
  [["#8b857788", 9.4], ["#66645f", 7], ["#e8e6dcb0", 0.14, [3, 9]]],
  [["#a7a39a", 10], ["#605f5c", 9], ["#ece9e0d0", 0.15, [3, 6]]],
  [["#aaa69d", 13], ["#5a5957", 12], ["#ece9e0d8", 0.42], ["#5a5957", 0.14], ["#ece9e0c0", 7.4, [2, 6]], ["#5a5957", 7.1]],
  [["#6f665b", 3.6], ["#4a4038", 2.5, [0.26, 0.34]], ["#a7a4a0", 1.66], ["#6f665b", 1.4], ["#4a4038", 1.4, [0.26, 0.34]]],
];

/** The outlines of one block, ready to paint, in metres east and south of the map's north-west corner. */
interface Sheet {
  kinds: Map<number, Path2D>;
  shadows: Path2D;
  roofs: Path2D;
  /** Paved strips round blocks of flats and halls, and trodden yards round cottages. */
  aprons: Path2D;
  yards: Path2D;
  /** How many buildings and fences are in it so far. */
  done: number;
}

export class GroundPainter {
  declare terrain: Plains;
  declare water: string;
  /** Shared by the painters of the flight view and the maps. There is one terrain per page. */
  static sheets = new Map<number, Sheet>();
  declare windows: number[];
  /** Where each block's words start in ground.bin, and how many it has. */
  index = new Map<number, [at: number, words: number]>();
  canvases: HTMLCanvasElement[] = [];
  /** The middle of each painted square, east and north. */
  declare middles: number[][];
  scratch: CanvasRenderingContext2D;
  /** The last update ran out of time, so the square is still the old one. */
  waiting = false;

  /** `size` is in pixels, `windows` in metres. The maps want water that looks like water. */
  constructor(terrain: Plains, size: number, windows = WINDOWS, water = GROUND[0] as string) {
    this.terrain = terrain;
    this.windows = windows;
    this.water = water;
    this.middles = windows.map(() => [1e6, 1e6]);
    const { flat } = terrain;
    let at = 1 + 3 * flat[0];
    for (let i = 0; i < flat[0]; i++) {
      const [col, row, words] = flat.subarray(1 + 3 * i, 4 + 3 * i);
      this.index.set(terrain.key(col, row), [at, words]);
      at += words;
    }
    if (at !== flat.length) throw Error("Incomplete street data.");
    const canvas = () => Object.assign(document.createElement("canvas"), { width: size, height: size });
    this.canvases = windows.map(canvas);
    this.scratch = canvas().getContext("2d")!;
  }

  /** The outlines of a block, or nothing if they are not ready by the time `until`. */
  sheet(col: number, row: number, until: number): Sheet | undefined {
    const key = this.terrain.key(col, row);
    let sheet = GroundPainter.sheets.get(key);
    if (!sheet) GroundPainter.sheets.set(key, (sheet = this.streets(col, row)));
    const solids = this.terrain.block(col, row)?.solids ?? [];
    while (sheet.done < solids.length) {
      if (sheet.done % 32 === 0 && performance.now() > until) return;
      this.cast(sheet, solids[sheet.done++]);
    }
    return sheet;
  }

  streets(col: number, row: number): Sheet {
    const { terrain } = this,
      key = terrain.key(col, row);
    const sheet: Sheet = { kinds: new Map(), shadows: new Path2D(), roofs: new Path2D(), aprons: new Path2D(), yards: new Path2D(), done: 0 };
    const [start, words] = this.index.get(key) ?? [0, 0];
    const { flat } = terrain;
    const place = (q: number, cell: number) => (q / 65535 - 0.5) * 8000 + (cell + 0.5) * BLOCK;
    for (let at = start; at < start + words; ) {
      const kind = flat[at],
        rings = flat[at + 1];
      let point = at + 2 + rings;
      let path = sheet.kinds.get(kind);
      if (!path) sheet.kinds.set(kind, (path = new Path2D()));
      for (let r = 0; r < rings; r++) {
        const n = flat[at + 2 + r];
        for (let k = 0; k < n; k++, point += 2) path[k ? "lineTo" : "moveTo"](place(flat[point], col), place(flat[point + 1], row));
      }
      at = point;
    }
    return sheet;
  }

  /** Add what one building leaves on the ground: its shadow, and the paving or trodden earth round it. */
  cast(sheet: Sheet, { ring, holes, top, rise, fence, across }: Solid) {
    const add = (path: Path2D, points: number[][]) => {
      points.forEach(([x, y], i) => path[i ? "lineTo" : "moveTo"](x, y));
      path.closePath();
    };
    // Everything turns the same way, so that overlaps never cancel out. Courtyards turn the other way.
    const turned = (points: number[][], way: number) => {
      const corners = points.map(([x, y]) => [x + HALF, HALF - y]);
      const area = corners.reduce((sum, [x, y], i) => sum + x * corners[(i + 1) % corners.length][1] - y * corners[(i + 1) % corners.length][0], 0);
      return area * way < 0 ? corners.reverse() : corners;
    };
    const corners = turned(ring, 1);
    const tall = Math.max(0, top - rise * 0.4 - this.terrain.ground(...ring[0])) / SUN[2];
    const [dx, dy] = [-SUN[0] * tall, SUN[1] * tall];
    // A shadow is the outline and what its sides away from the sun sweep over.
    add(sheet.shadows, corners);
    corners.forEach(([x, y], i) => {
      const [u, v] = corners[(i + 1) % corners.length];
      if (dx * (v - y) > dy * (u - x)) add(sheet.shadows, [[x, y], [x + dx, y + dy], [u + dx, v + dy], [u, v]]);
    });
    if (fence) return;
    add(sheet.roofs, corners);
    for (const hole of holes ?? []) add(sheet.roofs, turned(hole, -1));
    if (across > 3) add(rise ? sheet.yards : sheet.aprons, corners);
  }

  /** Paint one square again if the camera has come near its edge. Returns whether it has. Without the time to
   *  prepare all its blocks before `until`, the old square stays and a later call goes on. */
  update(level: number, x: number, y: number, until = Infinity) {
    this.waiting = false;
    const size = this.windows[level],
      [oldX, oldY] = this.middles[level];
    if (Math.max(Math.abs(x - oldX), Math.abs(y - oldY)) < SLACK * size) return false;
    // The buildings' shadows and yards belong to the picture. It is painted once they are here.
    if (!this.terrain.built(x, y, size / 2 + 60)) return false;
    const canvas = this.canvases[level],
      c = canvas.getContext("2d")!;
    const west = x + HALF - size / 2,
      north = HALF - y - size / 2,
      k = canvas.width / size;
    const sheets: Sheet[] = [];
    const cells = (from: number) => [Math.floor((from - 60) / BLOCK), Math.floor((from + size + 60) / BLOCK)].map((v) => Math.max(0, Math.min(WIDTH / BLOCK - 1, v)));
    const [[col0, col1], [row0, row1]] = [cells(west), cells(north)];
    for (let row = row0; row <= row1; row++) for (let col = col0; col <= col1; col++) {
      const sheet = this.sheet(col, row, until);
      if (sheet) sheets.push(sheet);
      else this.waiting = true;
    }
    if (this.waiting) return false;
    this.middles[level] = [x, y];
    for (const context of [c, this.scratch]) {
      context.setTransform(1, 0, 0, 1, 0, 0);
      context.clearRect(0, 0, canvas.width, canvas.height);
      context.setTransform(k, 0, 0, k, -west * k, -north * k);
      context.lineJoin = "round";
    }
    const stroke = (path: Path2D, color: string, width: number, dash: number[] = []) => {
      c.strokeStyle = color;
      c.lineWidth = width;
      c.setLineDash(dash);
      c.lineCap = dash.length ? "butt" : "round";
      c.stroke(path);
    };
    for (const { yards } of sheets) stroke(yards, "#8d7f6358", 7);
    for (const { yards } of sheets) stroke(yards, "#8f867490", 2.6);
    for (const { aprons } of sheets) stroke(aprons, "#8b857780", 5);
    for (const { aprons } of sheets) stroke(aprons, GRIT, 2.2);
    for (const [kind, style] of GROUND.entries()) {
      if (typeof style === "string") {
        c.fillStyle = kind ? style : this.water;
        for (const { kinds } of sheets) if (kinds.has(kind)) c.fill(kinds.get(kind)!, "evenodd");
        continue;
      }
      // Paint each layer of every block before the next, so that crossings join up.
      for (const [color, width, dash] of style) {
        if (width * k < 0.25 || (dash && dash[0] * k < 0.6)) continue;
        for (const { kinds } of sheets) if (kinds.has(kind)) stroke(kinds.get(kind)!, color, width, dash);
      }
    }
    c.setLineDash([]);
    // Shadows meet on a sheet of their own, so that two of them are no darker than one.
    this.scratch.fillStyle = "#0a0f1c";
    for (const { shadows } of sheets) this.scratch.fill(shadows);
    c.save();
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.globalAlpha = 0.56;
    c.drawImage(this.scratch.canvas, 0, 0);
    c.restore();
    c.fillStyle = "#77716a";
    for (const { roofs } of sheets) c.fill(roofs);
    return true;
  }
}
