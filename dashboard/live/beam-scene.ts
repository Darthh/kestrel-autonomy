// KestrelBeam's WebGL 2 renderer: aerial photos on USGS terrain, lidar-height buildings, bridges,
// trees and street lights, with the land around the area. All but the skyline comes and goes in tiles as the camera moves.
import { Area, TILE } from "./beam-area.ts";
import type { Part } from "./beam-area.ts";
import { Blocks, SIZE, STRIDE, apart, bridges, cityMesh, cross, plots, starts, sunAt, sunMatrix } from "./beam-model.ts";
import type { Ball, City, Shell, Vec3 } from "./beam-model.ts";
import { Near } from "./beam-near.ts";
import * as shader from "./beam-shaders.ts";
import { shadowMap, skyFragment, skyVertex, surfaces } from "./lighting.ts";
import type { ShadowMap } from "./lighting.ts";
import { LEVELS, MARK_STRIDE, landmarkMesh } from "./landmarks.ts";
import type { Landmark, LandmarkMesh, LandmarkNews } from "./landmarks.ts";
import { photoLayers, putPhoto, slanted } from "./photo-layers.ts";
import { place } from "./streets.ts";
import type { Loop } from "./streets.ts";

/** Cells of a tile's own ground a side, and metres between the points of the land around unless its site.json tells. */
const OWN = 100,
  WIDE_STEP = 300;
/** The coarse ground is drawn in blocks of this many of its cells a side, and so is the land around. */
const BLOCK = 40,
  /** Blocks on each side of a tract, which far off is drawn at once. */
  TRACT = 4,
  WIDE_BLOCK = 20;
/** The land around an area: a folder like its own. Both of San Diego's share one. */
const AROUND: Record<string, string> = { florida: "florida-around", hormuz: "hormuz-around" };
/** Low buildings, trees and sharper photos are loaded out to this many metres ahead of the camera, by apart(). A phone gets
 *  less. */
const NEAR = 5000;
/** Tall buildings, bridges and landmarks make the skyline out to here. */
const SKYLINE = 25000;
/** Files that are on their way at a time. Two of them, a tile's buildings and its photo, come in one. */
const FETCHES = 16;
/** What no camera has been near for this many milliseconds is freed. Several cameras may take turns. */
const LINGER = 3000;
/** How many times load() tells that something has ended. */
export const LOADS = 7;
/** Milliseconds in each picture for sending the city to the graphics card. */
const BUDGET = 5;
/** The first shadow map covers this many metres each way round the view. */
const SHADED = SIZE / 2;
/** What casts a shadow stands within this many metres, each way. */
const DEEP = 10000;
/** Tiles that can have ground and a shore of their own at a time, and the points of the shore a side. */
const PLOTS = 200,
  SHORE = 400;
/** The most cars and the most people on the move in one picture. */
const CROWD = [5000, 2500];

export interface View {
  /** The point the camera circles, in metres. */
  target: Vec3;
  yaw: number;
  pitch: number;
  distance: number;
}

/** A camera anywhere in the city. */
export interface Shot {
  eye: Vec3;
  right: Vec3;
  up: Vec3;
  forward: Vec3;
  /** Half-widths to clip space, across and up. */
  lens: [number, number];
  /** What is being looked at, for the mesh view, the close shadows and the sharp photos. */
  focus: Vec3;
  distance: number;
  /** Nothing nearer than this is drawn, metres. */
  near?: number;
  /** Centre of the shadow map that follows the aircraft. */
  aircraft?: Vec3;
  /** From the seat of a jet: that map lies round the eye alone, as sharp as a switch. */
  seated?: boolean;
}

export type Program = { program: WebGLProgram; at: (name: string) => WebGLUniformLocation | null };

async function get(url: string) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Could not load ${url.split("/").pop()} (${response.status})`);
  return response;
}
const sized = (blob: Blob, size?: number) => createImageBitmap(blob, size ? { resizeWidth: size, resizeQuality: "high" } : {});
export const picture = async (url: string, size?: number) => sized(await (await get(url)).blob(), size);

/** Whether a ball at a place may be in the picture. */
type Seen = (x: number, y: number, z: number, reach: number) => boolean;

/** A trunk below a crown lathed from rings of [radius, height], as triangles (z below 0: trunk). */
function treeShape(rings: number[][], sides: number) {
  const points: number[] = [];
  const at = (r: number[], k: number) => {
    const a = ((k % sides) * 2 * Math.PI) / sides;
    return [r[0] * Math.cos(a), r[0] * Math.sin(a), r[1]];
  };
  for (let j = 0; j + 1 < rings.length; j++)
    for (let k = 0; k < sides; k++) {
      const [a, b, c, d] = [at(rings[j], k), at(rings[j], k + 1), at(rings[j + 1], k + 1), at(rings[j + 1], k)];
      // The first and last rings are single points.
      if (j) points.push(...a, ...b, ...c);
      if (j < rings.length - 2) points.push(...a, ...c, ...d);
    }
  return trunk(points);
}
function trunk(points: number[]) {
  for (let k = 0; k < 3; k++) {
    const [p, q] = [k, (k + 1) % 3].map((i) => [Math.cos((i * 2 * Math.PI) / 3), Math.sin((i * 2 * Math.PI) / 3)]);
    points.push(...p, -1, ...q, -1, ...q, -0.5, ...p, -1, ...q, -0.5, ...p, -0.5);
  }
  return new Float32Array(points);
}
/** A palm: fronds that rise from the top of the trunk and droop. */
function palmShape(fronds: number) {
  const points: number[] = [];
  for (let k = 0; k < fronds; k++) {
    const a = (k * 2 * Math.PI) / fronds,
      lift = k % 2 ? 0.25 : 0;
    const at = (r: number, z: number, side: number) => [
      r * Math.cos(a) - side * Math.sin(a),
      r * Math.sin(a) + side * Math.cos(a),
      Math.max(0, z + lift),
    ];
    const [root, l, r, tip] = [at(0, 0.55, 0), at(0.55, 0.75, 0.17), at(0.55, 0.75, -0.17), at(1, 0.05, 0)];
    points.push(...root, ...r, ...l, ...l, ...r, ...tip);
  }
  return trunk(points);
}
/** The same from close by: each frond bends over in four pieces, and old ones hang down along the trunk. */
function finePalm(fronds: number) {
  const points: number[] = [];
  const curve = [[0, 0.5, 0.03], [0.3, 0.86, 0.1], [0.62, 0.84, 0.12], [0.88, 0.48, 0.08], [1, 0.12, 0]];
  for (let k = 0; k < fronds; k++) {
    const a = (k * 2.4) % (2 * Math.PI), // no two in line
      young = k / fronds,
      at = ([r, z, wide]: number[], side: number) => {
        const out = r * (0.72 + 0.28 * young),
          up = k % 5 ? z * (0.55 + 0.6 * young) : 0.45 - 0.9 * r;
        // The leaflets hang from the middle rib.
        return [out * Math.cos(a) - side * wide * Math.sin(a), out * Math.sin(a) + side * wide * Math.cos(a), Math.max(0, up - Math.abs(side) * 0.1)];
      };
    for (let i = 0; i + 1 < curve.length; i++)
      for (const side of [-1, 1]) {
        const [p, q, u, v] = [at(curve[i], 0), at(curve[i + 1], 0), at(curve[i + 1], side), at(curve[i], side)];
        points.push(...p, ...q, ...u, ...p, ...u, ...v);
      }
  }
  return trunk(points);
}
/** Boxes of five faces: metres forward, left and up, the part, and the way each faces. */
function blocks(build: (box: (x: number[], y: number[], z: number[], part: number, taper?: number) => void) => void) {
  const points: number[] = [];
  build(([x0, x1], [y0, y1], [z0, z1], part, taper = 0) => {
    const v = (x: number, y: number, z: number) => [x ? x1 - z * taper : x0 + z * taper, y ? y1 - (z * taper) / 3 : y0 + (z * taper) / 3, z ? z1 : z0];
    for (const [quad, face] of [
      [[[1, 0, 0], [1, 1, 0], [1, 1, 1], [1, 0, 1]], [1, 0, 0]],
      [[[0, 1, 0], [0, 0, 0], [0, 0, 1], [0, 1, 1]], [-1, 0, 0]],
      [[[1, 1, 0], [0, 1, 0], [0, 1, 1], [1, 1, 1]], [0, 1, 0]],
      [[[0, 0, 0], [1, 0, 0], [1, 0, 1], [0, 0, 1]], [0, -1, 0]],
      [[[0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]], [0, 0, 1]],
    ] as [number[][], number[]][])
      for (const k of [0, 1, 2, 0, 2, 3]) points.push(...v(...(quad[k] as [number, number, number])), part, ...face);
  });
  return new Float32Array(points);
}
/** The corners of a car's body and cabin, which are all that shows from further off. */
const FEW = 60;
/** Body, cabin, headlights and tail lights, trim and tyres. */
function carShape() {
  const boxes = blocks((box) => {
    box([-2.2, 2.2], [-0.9, 0.9], [0.3, 0.92], 0, 0.1);
    box([-1.55, 1.0], [-0.8, 0.8], [0.92, 1.46], 1, 0.75);
    box([-2.23, 2.23], [-0.91, 0.91], [0.2, 0.42], 7);
    for (const y of [-0.8, 0.45]) {
      box([2.12, 2.21], [y, y + 0.35], [0.6, 0.75], 2);
      box([-2.21, -2.12], [y, y + 0.35], [0.66, 0.82], 3);
    }
  });
  const tyres: number[] = [];
  for (const x of [-1.38, 1.36])
    for (const side of [-1, 1])
      for (let k = 0; k < 8; k++) {
        const [a, b] = [k, k + 1].map((i) => (i * Math.PI) / 4),
          at = (t: number, y: number) => [x + 0.33 * Math.cos(t), side * y, 0.33 + 0.33 * Math.sin(t)],
          out = [Math.cos((a + b) / 2), 0, Math.sin((a + b) / 2)];
        for (const p of [at(a, 0.7), at(b, 0.7), at(b, 0.93), at(a, 0.7), at(b, 0.93), at(a, 0.93)]) tyres.push(...p, 7, ...out);
        for (const p of [[x, side * 0.93, 0.33], at(a, 0.93), at(b, 0.93)]) tyres.push(...p, 7, 0, side, 0);
      }
  return new Float32Array([...boxes, ...tyres]);
}
/** Legs, shirt and head. */
const personShape = () => blocks((box) => {
  box([-0.14, 0.14], [-0.18, 0.18], [0, 0.85], 4);
  box([-0.13, 0.13], [-0.24, 0.24], [0.85, 1.45], 5);
  box([-0.1, 0.1], [-0.09, 0.09], [1.48, 1.74], 6);
});

/** Cars or people on the move: their places are written again for every picture. */
interface Movers {
  walking: boolean;
  /** How far from the camera they are drawn, metres. */
  reach: number;
  places: Float32Array;
  count: number;
  vao: WebGLVertexArrayObject;
  buffer: WebGLBuffer;
  corners: number;
}

/** Trees of one kind or parked cars, sorted into square groves so far ones can be skipped or drawn simply. */
interface Grove extends Ball {
  first: number;
  count: number;
}
interface Wood {
  buffer: WebGLBuffer;
  groves: Grove[];
}
/** Photos of one size, in layers on the graphics card. */
interface Photos {
  file: "photo" | "far" | "mid";
  /** Texture unit, and which number of a slot holds the layer. */
  unit: number;
  slot: number;
  /** Pixels a side, and tiles a side that one photo covers. */
  px: number;
  side: number;
  /** Wanted within this many metres, and how many metres later than the tiles' files. */
  limit: number;
  wait: number;
  layers: (Layer | null)[];
}
/** What a layer holds, and when a camera last wanted it. */
interface Layer {
  key: number;
  loaded: boolean;
  seen: number;
}
/** Some buildings or a landmark, on the graphics card only while a camera is near. */
export interface Piece extends Ball {
  /** From how many metres it is wanted, by apart(). */
  limit: number;
  /** When a camera was last near it. */
  seen: number;
  /** Nothing if it is still being made. */
  build(): Shape | undefined;
  shape?: Shape;
}
interface Shape {
  vao: WebGLVertexArrayObject;
  buffers: WebGLBuffer[];
  count: number;
  /** For a landmark, its levels of detail. */
  mark?: Landmark;
}
/** What stands on one part of the map. */
interface Share extends Ball {
  part: Part;
  solid: Blocks;
  pieces: Piece[];
  /** Broad crowns, then palms. */
  woods: Wood[];
  parked: Wood;
  loops: Loop[];
}
/** Bytes of a tree or a car: four words, and the height of the ground there. */
const GROVE = 12;
/** A tile, and what stands on it while a camera is near. */
interface Quarter extends Ball {
  tile: number;
  kind: number;
  seen: number;
  loading: boolean;
  /** Its layer of ground and shore, or -1. */
  plot: number;
  share?: Share;
}
/** Three numbers of a part for the shaders: its middle, and half of its span. */
const frame = ({ x, y, span }: Part) => [x, y, span / 2];
/** Something else to draw in the city, such as the drone one flies. */
export interface Actor {
  draw(scene: BeamScene, use: (p: Program) => void, casting?: boolean): void;
  /** What shines or can be seen through, once everything solid and the sky are there. */
  glow?(scene: BeamScene, use: (p: Program) => void, shot: Shot): void;
}
/** A jet's hot gas, for the camera to shimmer behind: from the nozzle to where it has cooled, how thick it is and how hot, 0 to 1. */
export interface Heat {
  from: Vec3;
  to: Vec3;
  wide: number;
  power: number;
}

export class BeamScene {
  declare gl: WebGL2RenderingContext;
  /** On a phone or a small graphics card. */
  declare small: boolean;
  /** NEAR, or less there. */
  declare near: number;
  declare area: Area;
  /** The folder of the land around. */
  declare surroundings: string;
  /** Where the middle of the area lies on the photo of the land around, and the size of a metre there. */
  declare around: number[];
  /** Points of the land around, east to west and north to south. */
  declare wide: [cols: number, rows: number];
  declare wideStep: number;
  /** The city, a sharper square around the view, and a small moving map during flight. */
  declare shadows: ShadowMap[];
  /** Index grids by how many cells they have a side. */
  declare patches: Map<number, { vao: WebGLVertexArrayObject; count: number }>;
  /** The coarse ground's blocks and those of the land around: first point, middle, and half the height they span. */
  declare blocks: { col: number; row: number; middle: Vec3; reach: number }[];
  /** TRACT x TRACT blocks each, and those blocks. */
  declare tracts: { col: number; row: number; middle: Vec3; reach: number; blocks: BeamScene["blocks"]; whole: boolean }[];
  declare outer: { col: number; row: number; middle: Vec3; reach: number }[];
  /** The skyline, which is always there, and with it the tiles that are loaded. */
  skyline: Share[] = [];
  shares: Share[] = [];
  /** The landmarks. */
  marks: Piece[] = [];
  /** Roads with their lanes, and what stands along them. */
  declare nearby: Near;
  /** The tiles, row by row from the north-west. */
  quarters: Quarter[] = [];
  /** Those that are loaded. */
  held = new Set<Quarter>();
  actors: Actor[] = [];
  /** Where the camera of the picture stands that is being drawn. */
  eye: Vec3 = [0, 0, 0];
  /** Of the jets in the last picture. */
  heat: Heat[] = [];
  declare vao: Record<"cars" | "lamps", WebGLVertexArrayObject>;
  declare count: Record<"carCorners" | "lamps", number>;
  /** For broad crowns and for palms: shapes from close by to the distance, with their corner counts. */
  declare crowns: { vao: WebGLVertexArrayObject; corners: number }[][];
  loops: Loop[] = [];
  movers: Movers[] = [];
  /** How much of each spot of 20 m is water, 0 to 255, for the sound of the surf. */
  waterMask?: { width: number; height: number; data: Uint8Array };
  lens = new Float32Array(4);
  hdr = false;
  detail = false;
  /** Holes that bombs have torn, four numbers each as the shaders take them, and whether what stood over a point is gone. */
  harm = new Float32Array(0);
  gone: (x: number, y: number) => boolean = () => false;
  /** Draws what hangs below an aircraft. */
  stores?: { hang(craft: Actor, paint: Program): void };
  /** Seconds, which alone set where the traffic and the people are; null keeps the streets empty. */
  clock: number | null = 0;
  waveTime = 0;
  declare programs: Record<"sky" | "land" | "city" | "marks" | "trees" | "cars" | "lamps" | "pools", Program>;
  declare sunView: Float32Array;
  declare sunClose: Float32Array;
  /** Where and how wide the two shadow maps were last drawn. */
  shaded = { x: 0, y: 0, half: 0 };
  closeUp = { x: 0, y: 0, half: 0 };
  /** Per tile: its layers in the half-size and the sharp photos, of its own ground, and in the photos of 4 km, or -1. To the right
   *  of a row of these, the same tiles' layers of roads on the ground and on bridges. */
  slots = new Int16Array(0);
  photos: Photos[] = [];
  /** Layers of ground and shore that no tile uses. */
  spare: number[] = [];
  fetching = 0;
  /** How many files the view still waits for, or -1 before the first look. */
  waiting = -1;
  /** No file is asked for before this time, after one did not load. */
  quiet = 0;
  /** A timer for what has to wait until another camera is done with a layer. */
  again = 0;
  sun: Vec3 = sunAt(12);
  shadowsStale = true;
  /** Something that casts a shadow has arrived since the shadow maps were drawn, at this time. */
  fresh = false;
  cast = 0;
  /** Where the pools of light under the street lamps were last painted, and how far they reach. */
  lit = { x: 0, y: 0, half: 0 };
  declare glow: WebGLFramebuffer;

  constructor(canvas: HTMLCanvasElement) {
    const gl = canvas.getContext("webgl2", { alpha: false, antialias: true, powerPreference: "high-performance" });
    if (!gl) throw new Error("WebGL 2 is unavailable. Turn on graphics acceleration in your browser and reload.");
    this.gl = gl;
    this.small = matchMedia("(pointer:coarse)").matches || gl.getParameter(gl.MAX_TEXTURE_SIZE) < 8192;
    this.near = this.small ? 0.7 * NEAR : NEAR;
  }

  /** Load what the first picture needs, and tell of each of its LOADS. stream() then brings in what is round the camera, and fill() the rest. */
  async load(name: string, flyable = false, ended: () => void = () => {}) {
    const gl = this.gl,
      around = (this.surroundings = `assets/beam/${AROUND[name] ?? "around"}/`);
    const told = <T>(job: Promise<T>) => job.then((value) => (ended(), value));
    const [area, water, outer, heights, wideWater] = await Promise.all([
      told(Area.read(name)),
      told(picture(`assets/beam/${name}/water.png`)),
      told(get(around + "site.json").then((r) => r.json()) as Promise<{ size: [number, number]; step?: number }>),
      told(get(around + "height.i16").then((r) => r.arrayBuffer())),
      told(picture(around + "water.png")),
    ]);
    this.area = area;
    const skyline = told(area.districts());
    skyline.catch(() => {}); // it is waited for below
    const [width, height] = area.meta.size,
      [W, H] = outer.size;
    this.around = [0.5, 0.5 - area.meta.up / H, 1 / W, -1 / H];

    this.programs = await told(this.ready({
      sky: this.link(skyVertex, skyFragment),
      land: this.link(shader.landVertex, shader.landFragment),
      city: this.link(shader.cityVertex, shader.cityFragment),
      marks: this.link(shader.markVertex, shader.markFragment),
      trees: this.link(shader.treeVertex, shader.treeFragment),
      cars: this.link(shader.carVertex, shader.carFragment),
      lamps: this.link(shader.lampVertex, shader.lampFragment),
      pools: this.link(shader.poolVertex, shader.poolFragment),
    }));
    gl.useProgram(this.programs.city.program);
    gl.uniform1i(this.programs.city.at("region"), ["", "florida", "hormuz"].indexOf(name));

    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    // Until fill() brings the photos, dry ground is one colour. No lamp is lit before dusk.
    for (const [unit, colour] of [[1, "#706b60"], [12, "#706b60"], [4, "#000"]] as const) {
      const canvas = document.createElement("canvas");
      canvas.width = canvas.height = 1;
      const c = canvas.getContext("2d")!;
      c.fillStyle = colour;
      c.fillRect(0, 0, 1, 1);
      this.image(unit, canvas);
    }
    this.image(2, wideWater, true);
    if (flyable) {
      const map = document.createElement("canvas");
      [map.width, map.height] = [water.width, water.height];
      const context = map.getContext("2d")!;
      context.drawImage(water, 0, 0);
      const { data } = context.getImageData(0, 0, map.width, map.height);
      this.waterMask = { width: map.width, height: map.height, data: Uint8Array.from({ length: map.width * map.height }, (_, i) => data[4 * i]) };
    }
    this.image(3, water, true);
    const { small, near } = this,
      half = small ? 0.5 : 1,
      afar = area.step > 50 ? 6 : 3; // on a map that is mostly sea the same number of photos reaches further
    // A screen pixel is coarser than the sharp photos beyond their limit, and then than the half-size ones.
    this.photos = ([["far", 0, 0, 832, 1, near, 0, small ? 49 : 80], ["photo", 8, 1, 1664, 1, 1300, 600, small ? 4 : 12], ["mid", 21, 3, 1024, 4, afar * near, 300, small ? 20 : 36]] as const).map(
      ([file, unit, slot, px, side, limit, wait, count]) => {
        photoLayers(gl, unit, px * half, count);
        return { file, unit, slot, px: px * half, side, limit, wait, layers: Array.from({ length: count }, () => null) };
      }
    );
    const { cols, rows } = area;
    this.slots = new Int16Array(8 * cols * rows).fill(-1);
    gl.activeTexture(gl.TEXTURE0 + 11);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    for (const p of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, p, gl.NEAREST);
    this.place();
    this.nearby = new Near(this);
    // Room for the tiles' own ground and shores.
    this.spare = Array.from({ length: PLOTS }, (_, i) => PLOTS - 1 - i);
    for (const [unit, format, size, filter] of [[19, gl.R32F, OWN + 3, gl.NEAREST], [20, gl.R8, SHORE, gl.LINEAR]] as const) {
      gl.activeTexture(gl.TEXTURE0 + unit);
      gl.bindTexture(gl.TEXTURE_2D_ARRAY, gl.createTexture());
      gl.texStorage3D(gl.TEXTURE_2D_ARRAY, 1, format, size, size, PLOTS);
      for (const p of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D_ARRAY, p, filter);
      for (const p of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D_ARRAY, p, gl.CLAMP_TO_EDGE);
    }
    const land = new Int16Array(heights);
    this.wideStep = outer.step ?? WIDE_STEP;
    this.wide = [W / this.wideStep + 1, H / this.wideStep + 1];
    this.surface(5, width / area.step + 1, area.coarse);
    this.surface(6, this.wide[0], land);
    this.patches = new Map([OWN, OWN / 2, OWN / 4, BLOCK, BLOCK / 2, BLOCK / 4, TILE / area.step].map((n) => [n, this.patch(n)]));
    /** Blocks of `cells` cells of a grid whose first point lies at (west, north). */
    const split = (z: Int16Array, across: number, step: number, cells: number, west: number, north: number) => {
      const found = [];
      for (let row = 0; row < z.length / across - 1; row += cells)
        for (let col = 0; col < across - 1; col += cells) {
          let [low, high] = [Infinity, -Infinity];
          for (let j = row; j <= Math.min(row + cells, z.length / across - 1); j += 2)
            for (let i = col; i <= Math.min(col + cells, across - 1); i += 2) [low, high] = [Math.min(low, z[j * across + i] / 10), Math.max(high, z[j * across + i] / 10)];
          const middle: Vec3 = [west + (col + cells / 2) * step, north - (row + cells / 2) * step, (low + high) / 2];
          found.push({ col, row, middle, reach: Math.hypot(0.75 * cells * step, high - low + 60) });
        }
      return found;
    };
    this.blocks = split(area.coarse, width / area.step + 1, area.step, BLOCK, -width / 2, height / 2);
    const tract = TRACT * BLOCK,
      [edge, foot] = [width / area.step, height / area.step],
      inside = new Map<string, BeamScene["blocks"]>();
    for (const block of this.blocks) {
      const key = `${Math.floor(block.col / tract)} ${Math.floor(block.row / tract)}`;
      if (!inside.get(key)?.push(block)) inside.set(key, [block]);
    }
    this.tracts = split(area.coarse, edge + 1, area.step, tract, -width / 2, height / 2).map((one) => (
      { ...one, blocks: inside.get(`${one.col / tract} ${one.row / tract}`)!, whole: one.col + tract <= edge && one.row + tract <= foot }));
    this.outer = split(land, this.wide[0], this.wideStep, WIDE_BLOCK, -W / 2, H / 2 - area.meta.up).filter(
      ({ middle, reach }) => Math.abs(middle[0]) + reach > width / 2 || Math.abs(middle[1]) + reach > height / 2
    );

    this.shadows = (flyable ? [7, 9, 15] : [7, 9]).map((unit) => {
      const size = Math.min(gl.getParameter(gl.MAX_TEXTURE_SIZE), (this.small ? 2048 : 4096) / (unit === 15 ? 2 : 1));
      return shadowMap(gl, unit, size);
    });

    this.quarters = Array.from({ length: cols * rows }, (_, tile) => {
      const [x, y] = area.middle(tile);
      return { x, y, z: area.height(x, y), reach: 0.6 * TILE, tile, kind: area.kind(tile), seen: 0, loading: false, plot: -1 };
    });
    const parts = await skyline;
    this.skyline = parts.map((part) => this.share(part, SKYLINE, part.span / 4));
    this.recount();
    this.buffers(parts);
    this.traffic();
    gl.depthFunc(gl.LEQUAL);
  }

  /** Bring in what the first picture did without: blurred photos of the area and the land around, then a sharper one of the
   *  area and the landmarks, and then the land around. */
  async fill(arrived: () => void) {
    const { path } = this.area,
      around = this.surroundings;
    const photo = (unit: number, url: string, size?: number) => picture(url, size).then((image) => this.image(unit, image));
    const bring = (...jobs: Promise<void>[]) => Promise.allSettled(jobs.map((job) => job.then(arrived)));
    await bring(photo(12, path + "whole-small.webp"), photo(1, around + "photo-small.webp"));
    const results = await bring(
      photo(12, path + "whole.webp", this.small ? 2016 : undefined),
      get(path + "landmarks.bin").then((r) => r.arrayBuffer()).then((packed) => this.landmarks(packed, arrived)),
      get("assets/beam/props.bin").then((r) => r.arrayBuffer()).then((props) => this.nearby.load(props))
    );
    results.push(...(await bring(photo(1, around + "photo.webp", this.small ? 1600 : undefined))));
    const failed = results.find((result) => result.status === "rejected");
    if (failed) throw failed.reason;
  }

  /** Flight materials stream separately so the map can open even on a slow connection. */
  async lighting(arrived: () => void) {
    await surfaces(this.gl, { hdr: 13, detail: 14 }, (name) => {
      this[name] = true;
      arrived();
    });
  }

  /** Tell the shaders which photos and tiles have arrived. */
  place() {
    const gl = this.gl;
    gl.activeTexture(gl.TEXTURE0 + 11);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA16I, 2 * this.area.cols, this.area.rows, 0, gl.RGBA_INTEGER, gl.SHORT, this.slots);
  }
  /** Set one of the numbers of every tile that a photo of `side` tiles a side covers. */
  mark(key: number, side: number, slot: number, layer: number) {
    const { cols, rows } = this.area,
      across = Math.ceil(cols / side),
      [col, row] = [(key % across) * side, Math.floor(key / across) * side];
    for (let j = row; j < Math.min(rows, row + side); j++) for (let i = col; i < Math.min(cols, col + side); i++) this.slots[4 * ((2 * j + (slot >> 2)) * cols + i) + (slot & 3)] = layer;
    // Only its rows: on a large map all of them take a megabyte.
    const { gl } = this,
      end = Math.min(rows, row + side);
    gl.activeTexture(gl.TEXTURE0 + 11);
    gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, row, 2 * cols, end - row, gl.RGBA_INTEGER, gl.SHORT, this.slots.subarray(8 * cols * row, 8 * cols * end));
  }

  /** Bring in what a camera needs next and free what it has left behind: files a few at a time, and buildings for a few
   *  milliseconds in each picture. The nearest comes first, and what lies ahead before what lies behind. */
  stream(shot: Shot, arrived: () => void) {
    const now = performance.now(),
      { near, area } = this;
    const files: { away: number; fetch: () => Promise<void> | undefined }[] = [];
    const tiles: { quarter: Quarter; away: number }[] = [];
    const reach = Math.max(...this.photos.map(({ limit }) => limit));
    for (const quarter of this.held) if (now - quarter.seen > LINGER && apart(shot, quarter) >= 1.25 * near) this.leave(quarter);
    // Florida Sim has 94,080 tiles and Hormuz Sim 92,416, too many to go through for each picture. apart() is never less than the distance less a tile's reach.
    for (const tile of area.round(shot.eye[0], shot.eye[1], reach + TILE)) {
      const quarter = this.quarters[tile];
      if (!quarter.kind) continue;
      const away = apart(shot, quarter);
      if (away < 1.25 * near) quarter.seen = now;
      if (away < reach) tiles.push({ quarter, away });
      if (!quarter.share && !quarter.loading && away < near && quarter.kind < 3 && this.spare.length) files.push({ away, fetch: () => this.settle(quarter) });
    }
    tiles.sort((a, b) => a.away - b.away);
    for (const set of this.photos) {
      const { side, limit, layers, file } = set,
        across = Math.ceil(area.cols / side),
        wanted = new Map<number, number>();
      for (const { quarter, away } of tiles) {
        if (away > limit || wanted.size === layers.length) break;
        const key = Math.floor(Math.floor(quarter.tile / area.cols) / side) * across + Math.floor((quarter.tile % area.cols) / side);
        if ((file === "mid" || (file === "far" ? quarter.kind < 3 : quarter.kind === 2)) && !wanted.has(key)) wanted.set(key, away);
      }
      for (const [key, away] of wanted) {
        const held = layers.find((layer) => layer?.key === key);
        if (held) held.seen = now;
        else files.push({ away: away + set.wait, fetch: () => this.photo(() => area.picture(file, key % across, Math.floor(key / across)), set, key, arrived) });
      }
    }
    this.nearby.stream(shot, now, files);
    files.sort((a, b) => a.away - b.away);
    this.waiting = files.length + this.fetching;
    for (const { fetch } of files) {
      if (this.fetching >= FETCHES || now < this.quiet) break;
      const job = fetch();
      if (!job) continue;
      this.fetching++;
      // What did not load leaves what is coarser in its place. A later picture tries again.
      job.catch(() => (this.quiet = performance.now() + 4000)).finally(() => {
        this.fetching--;
        arrived();
      });
    }
    if (this.build(shot, now) || this.fresh) arrived();
  }

  /** Put a photo into the layer that has gone unwanted for longest, or undefined if all are in use. */
  photo(read: () => Promise<Blob>, { layers, unit, slot, side, px }: Photos, key: number, arrived: () => void) {
    const now = performance.now(),
      idle = (layer: Layer | null) => (!layer ? Infinity : layer.loaded ? now - layer.seen : 0);
    const free = layers.reduce((best, layer, i) => (idle(layer) > idle(layers[best]) ? i : best), 0);
    if (idle(layers[free]) < 500) {
      this.again ||= window.setTimeout(() => ((this.again = 0), arrived()), 500);
      return undefined;
    }
    const old = layers[free];
    if (old) this.mark(old.key, side, slot, -1);
    const next: Layer = (layers[free] = { key, loaded: false, seen: now });
    const load = async () => {
      try {
        putPhoto(this.gl, unit, free, await sized(await read(), px));
      } catch (error) {
        layers[free] = null;
        throw error;
      }
      this.mark(key, side, slot, free);
      next.loaded = true;
    };
    return load();
  }

  /** Fetch what stands on a tile, with its own ground and shore. */
  async settle(quarter: Quarter) {
    const { gl } = this,
      { tile } = quarter;
    quarter.loading = true;
    try {
      const { part, loops, heights, shore } = await this.area.block(tile);
      if (!this.spare.length) {
        this.area.leave(tile);
        return;
      }
      quarter.plot = this.spare.pop()!;
      gl.activeTexture(gl.TEXTURE0 + 19);
      gl.texSubImage3D(gl.TEXTURE_2D_ARRAY, 0, 0, 0, quarter.plot, OWN + 3, OWN + 3, 1, gl.RED, gl.FLOAT, Float32Array.from(heights, (z) => z / 10));
      gl.activeTexture(gl.TEXTURE0 + 20);
      gl.texSubImage3D(gl.TEXTURE_2D_ARRAY, 0, 0, 0, quarter.plot, SHORE, SHORE, 1, gl.RED, gl.UNSIGNED_BYTE, shore);
      this.mark(tile, 1, 2, quarter.plot);
      quarter.share = { ...this.share(part, this.near, TILE / 2), loops };
      this.held.add(quarter);
      this.recount();
      this.fresh ||= this.shades(quarter);
    } finally {
      quarter.loading = false;
    }
  }
  /** Free all that stands on it. */
  leave(quarter: Quarter) {
    const { pieces, woods, parked } = quarter.share!;
    for (const piece of pieces) this.free(piece);
    for (const { buffer } of [...woods, parked]) this.gl.deleteBuffer(buffer);
    this.area.leave(quarter.tile);
    this.spare.push(quarter.plot);
    this.mark(quarter.tile, 1, 2, (quarter.plot = -1));
    quarter.share = undefined;
    this.held.delete(quarter);
    this.recount();
  }
  free(piece: Piece) {
    if (!piece.shape) return;
    this.gl.deleteVertexArray(piece.shape.vao);
    for (const buffer of piece.shape.buffers) this.gl.deleteBuffer(buffer);
    piece.shape = undefined;
  }
  /** Take stock of what is loaded after a tile has come or gone. */
  recount() {
    this.shares = [...this.skyline, ...this.quarters.flatMap(({ share }) => share ?? [])];
    this.loops = this.shares.flatMap(({ loops }) => loops);
  }

  /** Send the pieces nearest a camera to the graphics card for a few milliseconds, and free those it has left. True while
   *  some are missing. */
  build(shot: Pick<Shot, "eye" | "forward">, now: number) {
    const missing: { away: number; piece: Piece }[] = [];
    for (const pieces of [this.marks, ...this.shares.map((share) => share.pieces)])
      for (const piece of pieces) {
        const away = apart(shot, piece);
        if (away < 1.25 * piece.limit) piece.seen = now;
        if (piece.shape && now - piece.seen > LINGER) this.free(piece);
        if (!piece.shape && away < piece.limit) missing.push({ away, piece });
      }
    missing.sort((a, b) => b.away - a.away);
    const until = performance.now() + BUDGET;
    while (missing.length) {
      const { piece } = missing.pop()!;
      piece.shape = piece.build();
      if (piece.shape) this.fresh ||= this.shades(piece);
      if (performance.now() > until) break;
    }
    // Drawing the shadow maps again for every new piece would take longer than the pieces do.
    if (this.fresh && now - this.cast > 500) {
      this.shadowsStale = true;
      this.fresh = false;
      this.cast = now;
      return true;
    }
    return missing.length > 0;
  }

  /** Whether something stands where the shadow maps reach. */
  shades({ x, y, reach }: Ball) {
    return Math.max(Math.abs(x - this.shaded.x), Math.abs(y - this.shaded.y)) < SHADED + reach;
  }

  /** Base and top of what stands over a point, in metres, where the city is loaded. */
  over(x: number, y: number) {
    const found: ReturnType<Blocks["parts"]> = [];
    if (this.gone(x, y)) return found;
    for (const { x: east, y: north, reach, solid } of this.shares) if (Math.max(Math.abs(x - east), Math.abs(y - north)) < reach + 200) found.push(...solid.parts(x - east, y - north));
    return found;
  }

  /** The parts of buildings within `r` metres of a point, or a little further. */
  round(x: number, y: number, r: number): Shell[] {
    return this.shares
      .filter((share) => Math.max(Math.abs(x - share.x), Math.abs(y - share.y)) < share.reach + 200)
      .flatMap((share) => share.solid.round(x - share.x, y - share.y, r).map((shell) => ({ ...shell, ring: shell.ring.map(([u, v]) => [u + share.x, v + share.y]) })));
  }

  /** Whether there is water at a point: to 2.5 m on a tile that is loaded, or else by the mask of the whole area. */
  wet(x: number, y: number) {
    const [width, height] = this.area.meta.size,
      { waterMask: mask } = this;
    if (!mask || !this.area.has(x, y)) return false;
    return this.area.wet(x, y) ?? mask.data[Math.floor(((height / 2 - y) / height) * mask.height) * mask.width + Math.floor(((x + width / 2) / width) * mask.width)] > 127;
  }
  /** Start on a program. The graphics driver may work on several at once, until one is asked about. */
  link(vertex: string, fragment: string) {
    const gl = this.gl,
      program = gl.createProgram();
    for (const [type, text] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, shader.surface + fragment]] as const) {
      const stage = gl.createShader(type)!;
      gl.shaderSource(stage, shader.common(this.area.meta.size) + text);
      gl.compileShader(stage);
      gl.attachShader(program, stage);
      gl.deleteShader(stage);
    }
    gl.linkProgram(program);
    return program;
  }
  /** Wait for programs without holding up the page, where the browser can say when they are done. */
  async ready<Name extends string>(programs: Record<Name, WebGLProgram>) {
    const { gl } = this,
      parallel = gl.getExtension("KHR_parallel_shader_compile");
    const all = Object.entries<WebGLProgram>(programs);
    while (parallel && !all.every(([, program]) => gl.isContextLost() || gl.getProgramParameter(program, parallel.COMPLETION_STATUS_KHR))) await new Promise((wake) => setTimeout(wake, 20));
    return Object.fromEntries(all.map(([name, program]) => [name, this.finish(program)])) as Record<Name, Program>;
  }
  compile = (vertex: string, fragment: string) => this.finish(this.link(vertex, fragment));
  finish(program: WebGLProgram): Program {
    const gl = this.gl;
    if (!gl.getProgramParameter(program, gl.LINK_STATUS))
      throw new Error(gl.getAttachedShaders(program)?.map((stage) => gl.getShaderInfoLog(stage)).find(Boolean) || gl.getProgramInfoLog(program) || "The graphics card did not take the city's shaders");
    gl.useProgram(program);
    const cache = new Map<string, WebGLUniformLocation | null>();
    const at = (name: string) => {
      if (!cache.has(name)) cache.set(name, gl.getUniformLocation(program, name));
      return cache.get(name)!;
    };
    ["photo", "wide", "wideWater", "water", "glow", "heights", "", "shadow", "sharp", "shadowClose", "", "slots", "whole", "skyMap", "groundMap", "shadowMoving", "", "", "", "relief", "shore", "mid", "lanes"].forEach((name, unit) => name && gl.uniform1i(at(name), unit));
    gl.uniform1i(at("ground"), 5);
    return { program, at };
  }

  /** A picture for one texture unit, or only its first channel. */
  image(unit: number, source: ImageBitmap | HTMLCanvasElement, grey = false) {
    const gl = this.gl;
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.deleteTexture(gl.getParameter(gl.TEXTURE_BINDING_2D)); // the one it replaces, if any
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.texImage2D(gl.TEXTURE_2D, 0, grey ? gl.R8 : gl.RGBA, grey ? gl.RED : gl.RGBA, gl.UNSIGNED_BYTE, source);
    gl.generateMipmap(gl.TEXTURE_2D);
    for (const p of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, p, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    slanted(gl, gl.TEXTURE_2D);
    if (source instanceof ImageBitmap) source.close();
  }

  /** Paint the pool of light under each street lamp round a point, as seen from above. */
  pools(x: number, y: number, half: number) {
    const gl = this.gl,
      size = this.small ? 2048 : 4096,
      { program, at } = this.programs.pools;
    gl.activeTexture(gl.TEXTURE0 + 4);
    if (!this.lit.half) {
      gl.deleteTexture(gl.getParameter(gl.TEXTURE_BINDING_2D));
      const texture = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.texStorage2D(gl.TEXTURE_2D, 6, gl.R8, size, size);
      for (const p of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, p, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      this.glow = gl.createFramebuffer();
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.glow);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, texture, 0);
    }
    this.lit = { x, y, half };
    const texture = gl.getParameter(gl.TEXTURE_BINDING_2D);
    gl.bindTexture(gl.TEXTURE_2D, null); // it cannot be read while it is painted
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.glow);
    gl.viewport(0, 0, size, size);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.useProgram(program);
    gl.uniform3f(at("pool"), x, y, half);
    gl.uniform1f(at("pixels"), Math.max(4, (23.4 * size) / half)); // light reaches 23 m
    gl.disable(gl.DEPTH_TEST);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE);
    gl.bindVertexArray(this.vao.lamps);
    gl.drawArrays(gl.POINTS, 0, this.count.lamps);
    gl.disable(gl.BLEND);
    gl.enable(gl.DEPTH_TEST);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.generateMipmap(gl.TEXTURE_2D);
  }

  /** A grid of heights, given in decimetres. */
  surface(unit: number, across: number, heights: Int16Array) {
    const gl = this.gl;
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.R32F, across, heights.length / across, 0, gl.RED, gl.FLOAT, Float32Array.from(heights, (z) => z / 10));
    for (const p of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, p, gl.NEAREST);
  }

  /** Indices for a square grid with a one-cell skirt; the vertices come from their number. */
  patch(cells: number) {
    const gl = this.gl,
      n = cells + 3;
    const indices = new Uint32Array((n - 1) * (n - 1) * 6);
    let k = 0;
    for (let j = 0; j + 1 < n; j++)
      for (let i = 0; i + 1 < n; i++) {
        const a = j * n + i;
        indices.set([a, a + 1, a + n, a + 1, a + n + 1, a + n], k);
        k += 6;
      }
    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, indices, gl.STATIC_DRAW);
    gl.bindVertexArray(null);
    return { vao, count: indices.length };
  }

  /** Send some of the city's buildings, or its decks, to the graphics card. */
  mesh({ x: east, y: north, span }: Part, city: City, some?: number[], from?: ReturnType<typeof starts>): Shape {
    const gl = this.gl;
    const { data, count } = cityMesh(city, (x, y) => this.height(x + east, y + north), span, some, from);
    const vao = gl.createVertexArray(),
      buffer = gl.createBuffer();
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
    for (const [slot, size, type, offset] of [[0, 2, gl.UNSIGNED_SHORT, 0], [1, 3, gl.SHORT, 4], [2, 2, gl.UNSIGNED_SHORT, 10], [3, 2, gl.UNSIGNED_BYTE, 14]]) {
      gl.enableVertexAttribArray(slot);
      gl.vertexAttribPointer(slot, size, type, false, STRIDE, offset);
    }
    gl.bindVertexArray(null);
    return { vao, buffers: [buffer], count };
  }

  /** Sort what stands on a part of the map into pieces of `cell` metres, wanted within `limit` metres. They reach the graphics
   *  card one by one, through build(). */
  share(part: Part, limit: number, cell: number): Share {
    const { x, y, span, city } = part,
      z = this.height(x, y),
      from = starts(city),
      every = (words: Uint16Array) => Array.from({ length: words.length / 4 }, (_, k) => 4 * k);
    // Tall, narrow crowns are palms.
    const palm = (i: number) => city.trees[i + 2] > 80 && city.trees[i + 3] < 26;
    const pieces = plots(city, span, cell).map(({ x: east, y: north, reach, prisms }): Piece => ({
      x: x + east, y: y + north, z: this.height(x + east, y + north), reach, limit, seen: 0, build: () => this.mesh(part, city, prisms, from),
    }));
    if (city.decks.length) pieces.push({ x, y, z, reach: 0.6 * span, limit, seen: 0, build: () => this.mesh(part, bridges(city)) });
    const trees = every(city.trees);
    return {
      x, y, z, reach: span / 2, part, pieces, loops: [],
      solid: new Blocks(city, span, from),
      woods: [trees.filter((i) => !palm(i)), trees.filter(palm)].map((some) => this.groves(part, city.trees, some)),
      parked: this.groves(part, city.cars, every(city.cars)),
    };
  }

  buffers(parts: Part[]) {
    const gl = this.gl;
    const start = (data: ArrayBufferView) => {
      const vao = gl.createVertexArray();
      gl.bindVertexArray(vao);
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
      return vao;
    };
    const field = (slot: number, size: number, type: GLenum, stride: number, offset: number, each = 0) => {
      gl.enableVertexAttribArray(slot);
      gl.vertexAttribPointer(slot, size, type, false, stride, offset);
      gl.vertexAttribDivisor(slot, each);
    };
    this.crowns = [
      [
        treeShape([[0, 0], [0.6, 0.03], [0.9, 0.17], [1, 0.36], [0.98, 0.54], [0.84, 0.73], [0.55, 0.9], [0, 1]], 13),
        treeShape([[0, 0.04], [0.72, 0.1], [1, 0.38], [0.93, 0.64], [0.55, 0.9], [0, 1]], 8),
        treeShape([[0, 0.12], [0.86, 0.02], [1, 0.42], [0.55, 0.86], [0, 1]], 5),
        treeShape([[0, 0], [1, 0.4], [0, 1]], 4).subarray(0, 72),
      ],
      [finePalm(22), palmShape(13), palmShape(6), palmShape(6)],
    ].map((shapes) =>
      shapes.map((shape) => {
        const vao = start(shape);
        field(2, 3, gl.FLOAT, 12, 0);
        // Their places come from the wood that is drawn.
        for (const slot of [0, 1, 3]) {
          gl.enableVertexAttribArray(slot);
          gl.vertexAttribDivisor(slot, 1);
        }
        return { vao, corners: shape.length / 3 };
      })
    );
    const car = carShape(),
      cars = start(car);
    field(1, 4, gl.FLOAT, 28, 0);
    field(2, 3, gl.FLOAT, 28, 16);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribDivisor(0, 1);
    const lights = parts.flatMap(({ x, y, span, city: { lights } }) =>
      Array.from({ length: lights.length / 3 }, (_, i) => [x + (lights[3 * i] / 65535 - 0.5) * span, y - (lights[3 * i + 1] / 65535 - 0.5) * span, ((lights[3 * i + 2] << 16) >> 16) / 10])
    );
    const lamps = start(new Float32Array(lights.flat()));
    field(0, 3, gl.FLOAT, 12, 0);
    gl.bindVertexArray(null);
    this.vao = { cars, lamps };
    this.count = { carCorners: car.length / 7, lamps: lights.length };
  }

  /** Let cars and people out onto the streets. */
  traffic() {
    const { gl } = this;
    this.movers = [false, true].map((walking) => {
      const places = new Float32Array(5 * CROWD[Number(walking)]),
        body = walking ? personShape() : carShape();
      const vao = gl.createVertexArray(),
        [buffer, shape] = [places, body].map((data) => {
          const buffer = gl.createBuffer();
          gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
          gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
          return buffer;
        });
      gl.bindVertexArray(vao);
      for (const [slot, from, size, stride, offset] of [[0, buffer, 4, 20, 0], [3, buffer, 1, 20, 16], [1, shape, 4, 28, 0], [2, shape, 3, 28, 16]] as const) {
        gl.bindBuffer(gl.ARRAY_BUFFER, from);
        gl.enableVertexAttribArray(slot);
        gl.vertexAttribPointer(slot, size, gl.FLOAT, false, stride, offset);
        gl.vertexAttribDivisor(slot, Number(from === buffer));
      }
      gl.bindVertexArray(null);
      return { walking, count: 0, reach: walking ? 700 : 2600, places, vao, buffer, corners: body.length / 7 };
    });
  }

  /** Have a worker read the landmarks, set up the table of what they are made of, and one piece for each. The worker spreads a
   *  landmark out when a camera comes near: a ship takes longer than a picture may. */
  landmarks(packed: ArrayBuffer, arrived: () => void) {
    const worker = new Worker("./landmark-worker.js"),
      asked = new Set<number>(),
      made = new Map<number, LandmarkMesh>();
    return new Promise<void>((ready, fail) => {
      worker.onerror = () => fail(new Error("The landmarks did not load"));
      worker.onmessage = ({ data }: MessageEvent<LandmarkNews>) => {
        if ("error" in data) return fail(new Error(data.error));
        if ("mesh" in data) {
          made.set(data.which, data.mesh); // for build(), which keeps to its time
          return arrived();
        }
        this.materials(data.materials);
        this.marks = data.places.map(({ middle: [x, y, z], near }, which): Piece => ({
          // What only shows its detail from close by is too small to see from afar.
          x, y, z, reach: 500, limit: (near > 1800 ? SKYLINE : 8000) * (this.small ? 0.6 : 1), seen: 0,
          build: () => {
            const mesh = made.get(which);
            if (mesh) {
              made.delete(which);
              asked.delete(which);
              return this.landmark(mesh);
            }
            if (!asked.has(which)) worker.postMessage(which);
            asked.add(which);
            return undefined;
          },
        }));
        ready();
      };
      worker.postMessage(packed, [packed]);
    });
  }
  materials(rows: number[][]) {
    const gl = this.gl,
      table = landmarkMesh({ materials: rows, models: [] }).materials;
    gl.activeTexture(gl.TEXTURE0 + 10);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA32F, 2, table.length / 8, 0, gl.RGBA, gl.FLOAT, table);
    for (const p of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, p, gl.NEAREST);
  }
  landmark({ marks: [mark], vertices, indices }: LandmarkMesh): Shape {
    const gl = this.gl,
      vao = gl.createVertexArray(),
      buffers = [gl.createBuffer(), gl.createBuffer()];
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, buffers[0]);
    gl.bufferData(gl.ARRAY_BUFFER, vertices, gl.STATIC_DRAW);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, buffers[1]);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, indices, gl.STATIC_DRAW);
    for (const [slot, size, type, normalized, offset] of [[0, 3, gl.FLOAT, false, 0], [1, 3, gl.BYTE, true, 12], [2, 2, gl.SHORT, false, 16], [3, 1, gl.UNSIGNED_SHORT, false, 20]] as [number, number, GLenum, boolean, number][]) {
      gl.enableVertexAttribArray(slot);
      gl.vertexAttribPointer(slot, size, type, normalized, MARK_STRIDE, offset);
    }
    gl.bindVertexArray(null);
    return { vao, buffers, count: indices.length, mark };
  }

  /** The landmarks in view, in as much detail as their distance asks for. */
  drawMarks(casting: number, use: (p: Program) => void, { eye }: Shot, seen: Seen) {
    const gl = this.gl;
    use(this.programs.marks);
    gl.uniform1i(this.programs.marks.at("materials"), 10);
    gl.vertexAttrib4f(4, 0, 0, 0, 0); // each stands once, in its own place
    gl.vertexAttrib1f(5, 1);
    for (const { shape } of this.marks) {
      if (!shape?.mark) continue;
      const { middle, radius, near, levels } = shape.mark;
      if (!seen(middle[0], middle[1], middle[2], radius)) continue;
      const away = Math.hypot(middle[0] - eye[0], middle[1] - eye[1], middle[2] - eye[2]) - radius;
      if (away > 1200 * radius) continue; // smaller than a pixel
      const level = casting === 1 ? 1 : away < 420 ? LEVELS : away < near ? 2 : 1;
      gl.bindVertexArray(shape.vao);
      gl.drawElements(gl.TRIANGLES, levels[level] - levels[0], gl.UNSIGNED_INT, 4 * levels[0]);
    }
  }

  /** Records of four words that start with a place, sorted into groves of 500 m on the graphics card, each with its ground. */
  groves({ x: east, y: north, span }: Part, records: Uint16Array, picks: number[]): Wood {
    const { gl } = this,
      cell = TILE / 2,
      across = Math.ceil(span / cell);
    const at = (q: number) => Math.min(across - 1, Math.floor(((q / 65535) * span) / cell));
    const sorted: number[][] = [];
    for (const i of picks) (sorted[at(records[i + 1]) * across + at(records[i])] ??= []).push(i);
    const data = new ArrayBuffer(GROVE * picks.length),
      words = new Uint16Array(data),
      ground = new Float32Array(data),
      groves: Grove[] = [];
    let first = 0;
    sorted.forEach((some, g) => {
      const [x, y] = [east + ((g % across) + 0.5) * cell - span / 2, north + span / 2 - (Math.floor(g / across) + 0.5) * cell];
      groves.push({ x, y, z: this.height(x, y), reach: cell, first, count: some.length });
      for (const i of some) {
        words.set(records.subarray(i, i + 4), (GROVE / 2) * first);
        ground[(GROVE / 4) * first++ + 2] = this.height(east + (records[i] / 65535 - 0.5) * span, north - (records[i + 1] / 65535 - 0.5) * span);
      }
    });
    const buffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
    return { buffer, groves };
  }

  drawTrees(casting: number, use: (p: Program) => void, shot: Shot, seen: Seen) {
    const gl = this.gl,
      { eye } = shot;
    use(this.programs.trees);
    this.crowns.forEach((crowns, kind) => {
      gl.uniform1i(this.programs.trees.at("palm"), kind);
      for (const { woods, part } of this.shares) {
        const { buffer, groves } = woods[kind];
        let told = false;
        for (const grove of groves) {
          const { x, y, z, reach, first, count } = grove;
          if ((!casting && apart(shot, grove) > this.near) || !seen(x, y, z, reach)) continue;
          if (!told) gl.uniform3fv(this.programs.trees.at("part"), frame(part));
          told = true;
          const away = Math.hypot(x - eye[0], y - eye[1]);
          const { vao, corners } = crowns[casting === 1 || away >= 1400 ? 3 : away >= 650 ? 2 : away >= 420 ? 1 : 0];
          gl.bindVertexArray(vao);
          gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
          gl.vertexAttribPointer(0, 2, gl.UNSIGNED_SHORT, false, GROVE, GROVE * first);
          gl.vertexAttribPointer(1, 2, gl.UNSIGNED_SHORT, false, GROVE, GROVE * first + 4);
          gl.vertexAttribPointer(3, 1, gl.FLOAT, false, GROVE, GROVE * first + 8);
          gl.drawArraysInstanced(gl.TRIANGLES, 0, corners, count);
        }
      }
    });
  }

  setHour(hour: number) {
    this.sun = sunAt(hour);
    this.shadowsStale = true;
  }

  /** Ground height in metres, held at its edge value outside the area. */
  height(x: number, y: number) {
    return this.area.height(x, y);
  }

  /** Camera position and basis for a view. */
  camera({ target, yaw, pitch, distance }: View) {
    const forward: Vec3 = [Math.sin(yaw) * Math.cos(pitch), Math.cos(yaw) * Math.cos(pitch), -Math.sin(pitch)];
    const right: Vec3 = [Math.cos(yaw), -Math.sin(yaw), 0];
    const eye = target.map((v, i) => v - forward[i] * distance) as Vec3;
    return { eye, forward, right, up: cross(right, forward) };
  }

  solids(casting: number, use: (p: Program) => void, shot: Shot, seen: Seen) {
    const gl = this.gl,
      { eye } = shot,
      at = this.programs.land.at;
    use(this.programs.land);
    /** Lay a square of `cells` cells over some ground: the land around (6), the coarse ground (5) or a tile's own (layer `plot`). */
    const lay = (cells: number, unit: number, plot: number, [col, row, step]: number[], corner: number[]) => {
      const { vao, count } = this.patches.get(cells)!;
      gl.uniform1i(at("outside"), Number(unit === 6));
      gl.uniform1i(at("heights"), unit);
      gl.uniform1i(at("plot"), plot);
      gl.uniform1i(at("cells"), cells);
      gl.uniform3i(at("block"), col, row, step);
      gl.uniform4fv(at("frame"), corner);
      gl.bindVertexArray(vao);
      gl.drawElements(gl.TRIANGLES, count, gl.UNSIGNED_INT, 0);
    };
    const { cols, rows, meta, step: cell } = this.area,
      [width, height] = meta.size;
    const coarse = [-width / 2, height / 2, cell, -cell],
      side = (BLOCK * cell) / TILE; // tiles on each side of a block
    // On cliffs the corners of the ground's cells would show in its own shadow. There its slopes alone make it light or dark.
    const cliffs = casting > 0 && meta.maxM > 1500;
    const off = (middle: Vec3, reach: number) => Math.hypot(middle[0] - eye[0], middle[1] - eye[1], middle[2] - eye[2]) - reach;
    /** Whether none of a block's tiles has ground of its own, nor lies outside the area. */
    const plain = (col: number, row: number) => {
      const [c, r] = [(col * cell) / TILE, (row * cell) / TILE];
      if (c + side > cols || r + side > rows) return false;
      for (let j = 0; j < side; j++) for (let i = 0; i < side; i++) if (this.quarters[(r + j) * cols + c + i].plot >= 0) return false;
      return true;
    };
    const near: BeamScene["blocks"] = [];
    for (const { col, row, middle, reach, blocks, whole } of cliffs ? [] : this.tracts) {
      if (!seen(...middle, reach)) continue;
      // So far off all its blocks would have the same coarse shape.
      if (!casting && whole && off(middle, reach) > 12000 && blocks.every((block) => plain(block.col, block.row))) lay(BLOCK, 5, -1, [col, row, TRACT], coarse);
      else near.push(...blocks);
    }
    for (const { col, row, middle, reach } of near) {
      if (!seen(...middle, reach)) continue;
      const away = off(middle, reach);
      // Where a tile has ground of its own, each is drawn by itself.
      if (plain(col, row)) {
        const step = casting || away < 6000 ? 1 : away < 12000 ? 2 : 4; // a coarser shape would throw shadows of its own
        lay(BLOCK / step, 5, -1, [col, row, step], coarse);
        continue;
      }
      const [c, r] = [(col * cell) / TILE, (row * cell) / TILE];
      const own = Array.from({ length: side * side }, (_, k) => [k % side, Math.floor(k / side)]).map(([i, j]) => (c + i < cols && r + j < rows ? this.quarters[(r + j) * cols + c + i] : undefined));
      own.forEach((quarter, k) => {
        if (!quarter || (side > 2 && !seen(quarter.x, quarter.y, quarter.z, TILE))) return;
        if (quarter.plot < 0) return lay(TILE / cell, 5, -1, [col + (TILE / cell) * (k % side), row + (TILE / cell) * Math.floor(k / side), 1], coarse);
        const step = casting === 1 || away > 5000 ? 4 : away > 2200 ? 2 : 1;
        lay(OWN / step, 5, quarter.plot, [0, 0, step], [quarter.x - TILE / 2, quarter.y + TILE / 2, TILE / OWN, -TILE / OWN]);
      });
    }
    if (!casting) {
      const [W, H] = this.wide.map((n) => (n - 1) * this.wideStep),
        corner = [-W / 2, H / 2 - meta.up, this.wideStep, -this.wideStep];
      for (const { col, row, middle, reach } of this.outer) if (seen(...middle, reach)) lay(WIDE_BLOCK, 6, -1, [col, row, 1], corner);
    }
    use(this.programs.city);
    for (const { pieces, part } of this.shares) {
      let told = false; // most lie out of sight, and there are thousands
      for (const { x, y, z, reach, shape } of pieces) {
        if (!shape || !seen(x, y, z, reach)) continue;
        if (!told) gl.uniform3fv(this.programs.city.at("part"), frame(part));
        told = true;
        gl.bindVertexArray(shape.vao);
        gl.drawArrays(gl.TRIANGLES, 0, shape.count);
      }
    }
    this.drawMarks(casting, use, shot, seen);
    this.drawTrees(casting, use, shot, seen);
    this.nearby.draw(casting, use, shot, seen);
    if (!casting) this.nearby.mow(use, shot);
    if (casting === 1 || eye[2] > 2600) return;
    use(this.programs.cars);
    gl.uniform1f(this.programs.cars.at("moving"), 0);
    gl.bindVertexArray(this.vao.cars);
    for (const { parked, part } of this.shares) {
      if (!parked.groves.length) continue;
      gl.uniform3fv(this.programs.cars.at("part"), frame(part));
      gl.bindBuffer(gl.ARRAY_BUFFER, parked.buffer);
      for (const { x, y, z, reach, first, count } of parked.groves) {
        const away = Math.hypot(x - eye[0], y - eye[1]) - reach;
        if (away > 2600 || !seen(x, y, z, reach)) continue;
        gl.vertexAttribPointer(0, 4, gl.UNSIGNED_SHORT, false, GROVE, GROVE * first);
        gl.drawArraysInstanced(gl.TRIANGLES, 0, this.corners(away), count);
      }
    }
  }
  /** How much of a car's shape to draw at a distance. */
  corners(away: number) {
    return away > 300 ? FEW : this.count.carCorners;
  }

  /** Upload positions once for both the moving shadow map and the camera. */
  placeMovers(eye: Vec3) {
    const { gl, clock } = this;
    for (const mover of this.movers) {
      const { walking, reach, places, buffer } = mover;
      mover.count = clock === null || eye[2] > 2600 ? 0 : place(this.loops, walking, clock, eye, reach, places);
      if (!mover.count) continue;
      gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
      gl.bufferSubData(gl.ARRAY_BUFFER, 0, places, 0, 5 * mover.count);
    }
    this.nearby.flows(eye[2] > 2600 ? null : clock);
  }

  drawMovers(use: (p: Program) => void, height: number, casting = false) {
    const gl = this.gl;
    use(this.programs.cars);
    gl.uniform1f(this.programs.cars.at("moving"), 1);
    for (const { walking, count, vao, corners } of this.movers) {
      if (!count) continue;
      gl.bindVertexArray(vao);
      gl.drawArraysInstanced(gl.TRIANGLES, 0, !walking && (casting || height > 900) ? FEW : corners, count);
    }
    this.nearby.drawFlows(use, casting ? 900 : height);
  }
  drawActors(use: (p: Program) => void, casting = false) {
    for (const actor of this.actors) actor.draw(this, use, casting);
  }

  /** The camera for a view that fills the canvas. */
  shot(view: View): Shot {
    const { width, height } = this.gl.canvas,
      aspect = width / height,
      // Portrait windows get a slightly longer lens.
      lens = aspect > 1 ? 1.35 : 1.7;
    return { ...this.camera(view), lens: [lens, lens * aspect], focus: view.target, distance: view.distance };
  }

  /** Draw a shot into the top left of the canvas, the whole of it by default. `follow` lets the
   *  close shadows move to it; a second camera in the same frame should leave them be. */
  draw(shot: Shot, wire = 0, width = this.gl.canvas.width, height = this.gl.canvas.height, follow = true, target: WebGLFramebuffer | null = null) {
    const gl = this.gl,
      { eye, forward, right, up, lens, focus, distance, near = Math.max(0.6, distance * 0.02) } = shot;
    this.eye = eye;
    const far = Math.max(130000, 1.6 * Math.max(...this.area.meta.size), 2 * distance); // the whole area from above
    this.lens.set([lens[0], lens[1], (far + near) / (far - near), (-2 * far * near) / (far - near)]);
    const craft = shot.seated ? eye : shot.aircraft,
      reach = shot.seated ? 2.6 : 65;
    const moving = craft && this.shadows[2] && this.sun[2] > 0.03
      ? sunMatrix(this.sun, craft[2] - eye[2] - reach, craft[2] - eye[2] + reach, craft.map((v, i) => v - eye[i]), reach, shot.seated ? 12 : DEEP)
      : null;
    const use = (casting: number) => (p: Program) => {
      gl.useProgram(p.program);
      gl.uniform3fv(p.at("eye"), eye);
      gl.uniform1i(p.at("hdr"), Number(this.hdr));
      gl.uniform1i(p.at("detail"), Number(this.detail));
      gl.uniform1f(p.at("seconds"), this.waveTime);
      gl.uniform3fv(p.at("sun"), this.sun);
      gl.uniformMatrix3fv(p.at("axes"), false, [...right, ...up, ...forward]);
      gl.uniform4fv(p.at("lens"), this.lens);
      gl.uniformMatrix4fv(p.at("sunView"), false, this.sunView);
      gl.uniformMatrix4fv(p.at("sunClose"), false, this.sunClose);
      gl.uniform1i(p.at("dynamicShadows"), Number(!!moving));
      if (moving) gl.uniformMatrix4fv(p.at("sunMoving"), false, moving);
      gl.uniform2fv(p.at("slack"), shot.seated ? [0.004, 0.00012] : [0.06, 0.000004]);
      gl.uniform1i(p.at("casting"), casting);
      gl.uniform4f(p.at("mesh"), wire, focus[0], focus[1], Math.min(2600, 250 + distance * 0.9));
      gl.uniform4fv(p.at("around"), this.around);
      gl.uniform3f(p.at("pool"), this.lit.x, this.lit.y, this.lit.half);
      gl.uniform1i(p.at("harms"), this.harm.length / 4);
      if (this.harm.length) gl.uniform4fv(p.at("harm"), this.harm);
    };
    gl.enable(gl.DEPTH_TEST);
    gl.disable(gl.BLEND);
    // After sunset nothing is lit by the sun, so any map from above will do.
    const sun: Vec3 = this.sun[2] > 0.03 ? this.sun : [0.6, 0, 0.8];
    const { minM, maxM, size } = this.area.meta;
    const cast = (index: number, { x, y, half }: { x: number; y: number; half: number }) => {
      this.shadows[index].cast(() => {
        if (index === 2) {
          this.drawMovers(use(3), eye[2], true);
          this.drawActors(use(3), true);
        } else this.solids(index + 1, use(index + 1), shot, (a, b, _, reach) => Math.max(Math.abs(a - x), Math.abs(b - y)) < half + reach + 200);
      });
    };
    // Follow the view with the sharp map, a step at a time.
    const half = Math.min(1500, 160 + distance * 0.55),
      last = this.closeUp;
    const moved = !last.half || (follow && (Math.hypot(focus[0] - last.x, focus[1] - last.y) > 0.2 * last.half || Math.abs(half / last.half - 1) > 0.25));
    // The other map follows too, in longer steps.
    const [x, y] = [0, 1].map((k) => Math.max(SHADED - size[k] / 2, Math.min(size[k] / 2 - SHADED, focus[k])));
    const gone = !this.shaded.half || (follow && Math.hypot(x - this.shaded.x, y - this.shaded.y) > 0.25 * SHADED);
    if (this.shadowsStale || gone) {
      this.shaded = { x, y, half: SHADED };
      this.sunView = sunMatrix(sun, minM - 65, maxM + 160, [x, y], SHADED, DEEP);
    }
    if (this.shadowsStale || moved) {
      this.closeUp = { x: focus[0], y: focus[1], half };
      this.sunClose = sunMatrix(sun, minM - 65, maxM + 160, [focus[0], focus[1]], half, DEEP);
    }
    if (this.shadowsStale || gone) cast(0, this.shaded);
    if (this.shadowsStale || moved) cast(1, this.closeUp);
    this.shadowsStale = false;
    if (this.sun[2] < 0.08) {
      const reach = Math.max(4500, Math.min(14000, distance)),
        { lit } = this;
      if (!lit.half || (follow && (Math.hypot(focus[0] - lit.x, focus[1] - lit.y) > 0.3 * lit.half || Math.abs(reach / lit.half - 1) > 0.3))) this.pools(focus[0], focus[1], reach);
    }
    this.placeMovers(eye);
    if (moving) cast(2, this.closeUp);
    gl.bindFramebuffer(gl.FRAMEBUFFER, target);
    gl.viewport(0, gl.canvas.height - height, width, height);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    const edge = lens.map((l) => Math.hypot(1, l));
    if (shot.seated) this.drawActors(use(0)); // first, so that no time goes into the city that the cockpit hides
    this.solids(0, use(0), shot, (x, y, z, reach) => {
      // In plain numbers: it runs ten thousand times a frame.
      const [a, b, c] = [x - eye[0], y - eye[1], z - eye[2]],
        deep = a * forward[0] + b * forward[1] + c * forward[2],
        across = a * right[0] + b * right[1] + c * right[2],
        high = a * up[0] + b * up[1] + c * up[2];
      return deep > -reach && Math.abs(across) * lens[0] - deep < reach * edge[0] && Math.abs(high) * lens[1] - deep < reach * edge[1];
    });
    this.drawMovers(use(0), eye[2]);
    if (!shot.seated) this.drawActors(use(0));
    // The sky fills what is left, at the far plane.
    use(0)(this.programs.sky);
    gl.bindVertexArray(null);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    if (this.sun[2] < 0.08) {
      use(0)(this.programs.lamps);
      gl.uniform1f(this.programs.lamps.at("pixels"), width * lens[0] * 0.5);
      gl.bindVertexArray(this.vao.lamps);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE);
      gl.depthMask(false);
      gl.drawArrays(gl.POINTS, 0, this.count.lamps);
      gl.depthMask(true);
    }
    gl.bindVertexArray(null);
    this.heat = [];
    for (const actor of this.actors) actor.glow?.(this, use(0), shot);
  }
}
