// KestrelBeam's WebGL 2 renderer: aerial photos on USGS terrain, lidar-height buildings, bridges,
// trees and street lights, with the wider field map around the square.
import { FieldSite, atlasOf } from "./geography.ts";
import { SIZE, STRIDE, bridges, cityMesh, cross, plots, starts, sunAt, sunMatrix, unpack } from "./beam-model.ts";
import type { City, CityMeta, Plot, Vec3 } from "./beam-model.ts";
import * as shader from "./beam-shaders.ts";
import { LEVELS, MARK_STRIDE, landmarkMesh, readLandmarks } from "./landmarks.ts";
import type { Landmark, LandmarkMesh } from "./landmarks.ts";
import { place, readStreets } from "./streets.ts";
import type { Loop } from "./streets.ts";

const WIDE_CELLS = 256;
/** Trees and parked cars are drawn and skipped in square cells of this many metres. */
const GROVE = 500;
/** Buildings, in cells of this many metres. */
const PLOT = 1000;
/** Terrain, in blocks of this many samples a side. */
const BLOCK = 100;
/** Trees are drawn out to this many metres, and low buildings too on a phone. Elsewhere those go on twice as far, so the
 *  tall ones beyond never stand alone on empty ground. */
const FAR = 6500;
/** The first shadow map covers this many metres each way: a square of 8 km, or that much round the view in a wider one. */
const SHADED = SIZE / 2;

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
}

export type Program = { program: WebGLProgram; at: (name: string) => WebGLUniformLocation | null };

async function get(url: string) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Could not load ${url.split("/").pop()} (${response.status})`);
  return response;
}
const picture = async (url: string, size?: number) =>
  createImageBitmap(await (await get(url)).blob(), size ? { resizeWidth: size, resizeHeight: size, resizeQuality: "high" } : {});

/** How many photo tiles the half-size set holds, and the sizes each is kept in. */
const POOL = 49,
  MIPS = 8;
/** A photo at `size` px and at every half of that. */
async function mips(url: string, size: number) {
  const full = await createImageBitmap(await (await get(url)).blob());
  const levels = await Promise.all(
    Array.from({ length: MIPS }, (_, level) =>
      size >> level === full.width ? full : createImageBitmap(full, { resizeWidth: size >> level, resizeHeight: size >> level, resizeQuality: "medium" })
    )
  );
  if (levels[0] !== full) full.close();
  return levels;
}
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
/** Body, cabin, headlights and tail lights. */
const carShape = () => blocks((box) => {
  box([-2.2, 2.2], [-0.9, 0.9], [0.25, 0.95], 0);
  box([-1.5, 0.95], [-0.78, 0.78], [0.95, 1.5], 1, 0.4);
  for (const y of [-0.75, 0.45]) {
    box([2.2, 2.24], [y, y + 0.3], [0.55, 0.75], 2);
    box([-2.24, -2.2], [y, y + 0.3], [0.6, 0.78], 3);
  }
});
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
  vao: WebGLVertexArrayObject;
  buffer: WebGLBuffer;
  corners: number;
}

/** Trees of one kind, sorted into square groves so far ones can be skipped or drawn simply. */
interface Grove {
  x: number;
  y: number;
  first: number;
  count: number;
}
interface Wood {
  buffer: WebGLBuffer;
  groves: Grove[];
  /** Shapes for close by, further off and the distance, with their corner counts. */
  shapes: { vao: WebGLVertexArrayObject; corners: number }[];
}
interface Tile {
  tile: number;
  loaded: boolean;
}
/** A block of buildings on the graphics card, the tall ones on their own. */
interface Built {
  plot: Plot;
  meshes?: { vao: WebGLVertexArrayObject; buffer: WebGLBuffer; count: number }[];
}
/** Something else to draw in the city, such as the drone one flies. */
export interface Actor {
  draw(scene: BeamScene, use: (p: Program) => void): void;
}

export class BeamScene {
  declare gl: WebGL2RenderingContext;
  declare site: FieldSite;
  declare around: number[];
  /** The whole city, then a sharper square around the view. */
  declare shadows: { frame: WebGLFramebuffer; unit: number; size: number }[];
  /** Metres and photo tiles on each side of the square. */
  size = SIZE;
  tiles = 7;
  /** Index grids by how many cells they have a side, and the two grounds they are laid over. */
  declare patches: Map<number, { vao: WebGLVertexArrayObject; count: number }>;
  declare grounds: { frame: number[]; cells: number; unit: number }[];
  /** The ground's blocks of BLOCK samples: first column and row, middle, and half the height they span. */
  declare blocks: { col: number; row: number; middle: Vec3; reach: number }[];
  declare city: City;
  declare starts: ReturnType<typeof starts>;
  declare plots: Built[];
  actors: Actor[] = [];
  declare vao: Record<"decks" | "cars" | "lamps", WebGLVertexArrayObject>;
  declare count: Record<"decks" | "carCorners" | "lamps", number>;
  declare parked: { buffer: WebGLBuffer; groves: Grove[] };
  declare woods: Wood[];
  declare loops: Loop[];
  declare movers: Movers[];
  /** Seconds, which alone set where the traffic and the people are; null keeps the streets empty. */
  clock: number | null = 0;
  declare programs: Record<"sky" | "land" | "city" | "marks" | "trees" | "cars" | "lamps", Program>;
  /** The landmarks with a model of their own, and their mesh. */
  marks: Landmark[] = [];
  declare markShapes: WebGLVertexArrayObject;
  declare sunView: Float32Array;
  declare sunClose: Float32Array;
  /** Where and how wide the two shadow maps were last drawn. */
  shaded = { x: 0, y: 0, half: 0 };
  closeUp = { x: 0, y: 0, half: 0 };
  /** Per photo tile: its layer in the half-size set and in the sharp set, or -1. */
  slots = new Int16Array(0);
  rough: (Tile | null)[] = [];
  sharp: (Tile | null)[] = [];
  fetching = 0;
  sun: Vec3 = sunAt(12);
  shadowsStale = true;

  constructor(canvas: HTMLCanvasElement) {
    const gl = canvas.getContext("webgl2", { alpha: false, antialias: true, powerPreference: "high-performance" });
    if (!gl) throw new Error("WebGL 2 is unavailable. Turn on graphics acceleration in your browser and reload.");
    this.gl = gl;
  }

  /** Load everything but the photo tiles, which arrive afterwards through loadPhotos. */
  async load(city: string) {
    const gl = this.gl,
      path = `assets/beam/${city}/`,
      region = `assets/atlas/${atlasOf(city)}/`; // the land round the city
    const [site, wide, words, streets, water, models, wideWater, aerial] = await Promise.all([
      FieldSite.read(path),
      FieldSite.read(region),
      get(path + "city.bin").then((r) => r.arrayBuffer()),
      get(path + "streets.bin").then((r) => r.arrayBuffer()),
      picture(path + "water.png", this.small() ? 4096 : undefined),
      get(path + "landmarks.bin").then((r) => r.arrayBuffer()).then(readLandmarks),
      picture(region + "water.png", 2048),
      picture(region + "aerial.webp", 3072),
    ]);
    this.site = site;
    const meta = site.meta as CityMeta;
    this.size = meta.size ?? SIZE;
    this.tiles = meta.tiles ?? 7;
    this.loops = readStreets(streets, this.size);
    const model = unpack(words, meta.counts);
    // The wider map is positioned by the corners of the square, so the two photos meet at its edge.
    const [w, s, e, n] = site.meta.bounds3857,
      [W, S, E, N] = wide.meta.bounds3857;
    const [du, dv] = [(e - w) / (E - W), -(n - s) / (N - S)];
    this.around = [((e + w) / 2 - W) / (E - W), (N - (n + s) / 2) / (N - S), du / this.size, dv / this.size];

    this.programs = {
      sky: this.compile(shader.skyVertex, shader.skyFragment),
      land: this.compile(shader.landVertex, shader.landFragment),
      city: this.compile(shader.cityVertex, shader.cityFragment),
      marks: this.compile(shader.markVertex, shader.markFragment),
      trees: this.compile(shader.treeVertex, shader.treeFragment),
      cars: this.compile(shader.carVertex, shader.carFragment),
      lamps: this.compile(shader.lampVertex, shader.lampFragment),
    };

    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    this.image(1, aerial);
    this.image(2, wideWater);
    this.image(3, water, true);
    this.image(4, this.pools(model), true);
    this.slots = new Int16Array(this.tiles ** 2 * 2).fill(-1);
    gl.activeTexture(gl.TEXTURE0 + 11);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    for (const p of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, p, gl.NEAREST);
    this.place();
    const cells = site.meta.samples - 1;
    this.surface(5, cells, (i, j) => site.heightAtUV(i / cells, j / cells));
    const [reachX, reachY] = [1 / this.around[2], -1 / this.around[3]];
    this.surface(6, WIDE_CELLS, (i, j) => wide.heightAtUV(i / WIDE_CELLS, j / WIDE_CELLS));
    this.patches = new Map([BLOCK, BLOCK / 2, BLOCK / 4, WIDE_CELLS].map((n) => [n, this.patch(n)]));
    const { size } = this;
    this.grounds = [
      { frame: [-size / 2, size / 2, size / cells, -size / cells], cells, unit: 5 },
      {
        frame: [-this.around[0] * reachX, this.around[1] * reachY, reachX / WIDE_CELLS, -reachY / WIDE_CELLS],
        cells: WIDE_CELLS,
        unit: 6,
      },
    ];
    this.blocks = [];
    for (let row = 0; row < cells; row += BLOCK)
      for (let col = 0; col < cells; col += BLOCK) {
        const [x, y] = [((col + BLOCK / 2) / cells - 0.5) * size, (0.5 - (row + BLOCK / 2) / cells) * size];
        const z = Array.from({ length: 121 }, (_, k) => site.heightAtUV((col + (k % 11) * (BLOCK / 10)) / cells, (row + Math.floor(k / 11) * (BLOCK / 10)) / cells));
        const [low, high] = [Math.min(...z), Math.max(...z)];
        this.blocks.push({ col, row, middle: [x, y, (low + high) / 2], reach: Math.hypot((0.75 * BLOCK * size) / cells, high - low + 60) });
      }

    this.shadows = [7, 9].map((unit) => {
      const size = Math.min(gl.getParameter(gl.MAX_TEXTURE_SIZE), this.small() ? 2048 : 4096);
      gl.activeTexture(gl.TEXTURE0 + unit);
      const depth = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, depth);
      gl.texStorage2D(gl.TEXTURE_2D, 1, gl.DEPTH_COMPONENT24, size, size);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_COMPARE_MODE, gl.COMPARE_REF_TO_TEXTURE);
      for (const p of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, p, gl.LINEAR);
      for (const p of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, p, gl.CLAMP_TO_EDGE);
      const frame = gl.createFramebuffer();
      gl.bindFramebuffer(gl.FRAMEBUFFER, frame);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, depth, 0);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      return { frame, unit, size };
    });

    this.buffers(model);
    this.landmarks(landmarkMesh(models));
    gl.depthFunc(gl.LEQUAL);
  }

  small = () => matchMedia("(pointer:coarse)").matches || this.gl.getParameter(this.gl.MAX_TEXTURE_SIZE) < 8192;

  layers(unit: number, size: number, count: number) {
    const gl = this.gl;
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.bindTexture(gl.TEXTURE_2D_ARRAY, gl.createTexture());
    gl.texStorage3D(gl.TEXTURE_2D_ARRAY, MIPS, gl.RGBA8, size, size, count);
    gl.texParameteri(gl.TEXTURE_2D_ARRAY, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    for (const p of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D_ARRAY, p, gl.CLAMP_TO_EDGE);
    this.slanted(gl.TEXTURE_2D_ARRAY);
  }
  /** Keep the bound photo sharp where it is seen at a low angle, as the ground far off is. */
  slanted(target: GLenum) {
    const aniso = this.gl.getExtension("EXT_texture_filter_anisotropic");
    if (aniso) this.gl.texParameterf(target, aniso.TEXTURE_MAX_ANISOTROPY_EXT, 8);
  }
  /** Put a photo, from its full size down, into one layer. */
  layer(unit: number, index: number, tile: ImageBitmap[]) {
    const gl = this.gl;
    gl.activeTexture(gl.TEXTURE0 + unit);
    tile.forEach((image, level) => {
      gl.texSubImage3D(gl.TEXTURE_2D_ARRAY, level, 0, 0, index, image.width, image.height, 1, gl.RGBA, gl.UNSIGNED_BYTE, image);
      image.close();
    });
  }
  /** Tell the shaders which photos have arrived. */
  place() {
    const gl = this.gl;
    gl.activeTexture(gl.TEXTURE0 + 11);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RG16I, this.tiles, this.tiles, 0, gl.RG_INTEGER, gl.SHORT, this.slots);
  }

  /** Fetch the half-size photo of every tile, middle first. Each one shows as soon as it arrives. A wide city starts
   *  with one small photo of the whole, and stream() fetches the tiles round the view. */
  async loadPhotos(path: string, arrived: (done: number, of: number) => void) {
    const { tiles: TILES } = this,
      size = this.small() ? 512 : 1024,
      total = TILES * TILES;
    this.layers(0, size, POOL);
    const sharp = Array.from({ length: this.small() ? 4 : 9 }, () => null);
    this.layers(8, this.small() ? 1024 : 2048, sharp.length);
    this.sharp = sharp;
    if (total > POOL) {
      this.image(12, await picture(path + "whole.webp", this.small() ? 2048 : undefined));
      this.rough = Array.from({ length: POOL }, () => null);
      return arrived(1, 1);
    }
    const middle = (i: number) => Math.hypot((i % TILES) - (TILES - 1) / 2, Math.floor(i / TILES) - (TILES - 1) / 2);
    const order = Array.from({ length: total }, (_, i) => i).sort((a, b) => middle(a) - middle(b));
    let done = 0,
      missing = 0;
    const worker = async () => {
      for (let i = order.shift(); i !== undefined; i = order.shift()) {
        const tile = await mips(`${path}far-${this.named(i)}.webp`, size).catch(() => null);
        if (!tile) {
          missing++;
          continue;
        }
        this.layer(0, i, tile);
        this.slots[2 * i] = i;
        this.place();
        arrived(++done, total);
      }
    };
    await Promise.all(Array.from({ length: 6 }, worker));
    if (missing) throw new Error(`${missing} photos did not load`);
  }

  /** A tile's row and column, as its files are called. */
  named = (tile: number) => Math.floor(tile / this.tiles).toString(16) + (tile % this.tiles).toString(16);

  /** Bring in what the view needs next: buildings, then photos of it, a few at a time. */
  stream(path: string, { eye, focus, distance }: Shot, arrived: () => void) {
    if (this.build(focus, 8)) arrived();
    const { size, tiles: TILES } = this,
      reach = size / TILES;
    // Look between the target and the ground below the camera, which fills the bottom of the frame.
    const from = [0, 1].map((k) => focus[k] * 0.7 + eye[k] * 0.3);
    const away = (i: number) =>
      Math.hypot(
        Math.max(0, Math.abs(from[0] + size / 2 - ((i % TILES) + 0.5) * reach) - reach / 2),
        Math.max(0, Math.abs(size / 2 - from[1] - (Math.floor(i / TILES) + 0.5) * reach) - reach / 2)
      );
    const near = Array.from({ length: TILES * TILES }, (_, i) => [away(i), i]).sort((a, b) => a[0] - b[0]);
    // Further out, a screen pixel is coarser than the full-size photos, and then than the half-size ones.
    for (const [set, name, px, unit, most, limit] of [
      [this.sharp, "photo", this.small() ? 1024 : 2048, 8, 1500, 300 + distance],
      [this.rough, "far", this.small() ? 512 : 1024, 0, 9000, 1500 + 1.5 * distance],
    ] as const) {
      if (distance > most) continue;
      const wanted = near.filter(([d]) => d < limit).slice(0, set.length).map(([, i]) => i);
      for (const tile of wanted) {
        if (this.fetching >= 4) return;
        if (set.some((s) => s?.tile === tile)) continue;
        const free = set.findIndex((s) => !s || (s.loaded && !wanted.includes(s.tile)));
        if (free < 0) break;
        const old = set[free],
          kind = unit ? 1 : 0;
        if (old) {
          this.slots[2 * old.tile + kind] = -1;
          this.place();
        }
        const next: Tile = { tile, loaded: false };
        set[free] = next;
        this.fetching++;
        mips(`${path}${name}-${this.named(tile)}.webp`, px)
          .then((images) => {
            this.layer(unit, free, images);
            this.slots[2 * tile + kind] = free;
            this.place();
            next.loaded = true;
          })
          // The coarser photo stays. A later visit tries again.
          .catch(() => (set[free] = null))
          .finally(() => {
            this.fetching--;
            if (next.loaded) arrived();
          });
      }
    }
  }

  compile(vertex: string, fragment: string): Program {
    const gl = this.gl,
      program = gl.createProgram();
    for (const [type, text] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, shader.surface + fragment]] as const) {
      const stage = gl.createShader(type)!;
      gl.shaderSource(stage, shader.common(this.size, this.tiles) + text);
      gl.compileShader(stage);
      if (!gl.getShaderParameter(stage, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(stage)!);
      gl.attachShader(program, stage);
      gl.deleteShader(stage);
    }
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program)!);
    gl.useProgram(program);
    const cache = new Map<string, WebGLUniformLocation | null>();
    const at = (name: string) => {
      if (!cache.has(name)) cache.set(name, gl.getUniformLocation(program, name));
      return cache.get(name)!;
    };
    ["photo", "wide", "wideWater", "water", "glow", "heights", "", "shadow", "sharp", "shadowClose", "", "slots", "whole"].forEach((name, unit) => name && gl.uniform1i(at(name), unit));
    gl.uniform1i(at("surface"), 5);
    return { program, at };
  }

  /** A picture for one texture unit, or only its first channel. */
  image(unit: number, source: ImageBitmap | HTMLCanvasElement, grey = false) {
    const gl = this.gl;
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.texImage2D(gl.TEXTURE_2D, 0, grey ? gl.R8 : gl.RGBA, grey ? gl.RED : gl.RGBA, gl.UNSIGNED_BYTE, source);
    gl.generateMipmap(gl.TEXTURE_2D);
    for (const p of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, p, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    this.slanted(gl.TEXTURE_2D);
    if (source instanceof ImageBitmap) source.close();
  }

  /** The pool of light under each street lamp, painted once from above. */
  pools(city: City) {
    const canvas = document.createElement("canvas");
    const size = this.small() ? 2048 : 4096;
    canvas.width = canvas.height = size;
    const c = canvas.getContext("2d")!;
    c.fillRect(0, 0, size, size);
    const stamp = document.createElement("canvas"),
      r = Math.max(4, Math.round((23.4 * size) / this.size)); // light reaches 23 m
    stamp.width = stamp.height = 2 * r;
    const s = stamp.getContext("2d")!;
    const fade = s.createRadialGradient(r, r, 0, r, r, r);
    fade.addColorStop(0, "#fffc");
    fade.addColorStop(0.4, "#fff5");
    fade.addColorStop(1, "#fff0");
    s.fillStyle = fade;
    s.fillRect(0, 0, 2 * r, 2 * r);
    c.globalCompositeOperation = "lighter";
    for (let i = 0; i < city.lights.length; i += 3) c.drawImage(stamp, (city.lights[i] * size) / 65536 - r, (city.lights[i + 1] * size) / 65536 - r);
    return canvas;
  }

  surface(unit: number, cells: number, height: (i: number, j: number) => number) {
    const gl = this.gl,
      n = cells + 1;
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    const z = Float32Array.from({ length: n * n }, (_, k) => height(k % n, Math.floor(k / n)));
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.R32F, n, n, 0, gl.RED, gl.FLOAT, z);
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
  mesh(city: City, some?: number[]) {
    const gl = this.gl;
    const { data, count } = cityMesh(city, (x, y) => this.height(x, y), this.size, some, this.starts);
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
    return { vao, buffer, count };
  }

  /** Build the blocks of buildings nearest a point for up to `budget` milliseconds. True while some are left. A phone
   *  holds only those round the view. */
  build([x, y]: readonly number[], budget: number) {
    const gl = this.gl,
      reach = this.small() ? 4500 : Infinity,
      until = performance.now() + budget;
    const away = ({ plot }: Built) => Math.hypot(plot.x - x, plot.y - y);
    const missing = this.plots.filter((built) => !built.meshes && away(built) < reach).sort((a, b) => away(b) - away(a));
    for (const built of this.plots)
      if (built.meshes && away(built) > 1.3 * reach) {
        for (const { vao, buffer } of built.meshes) gl.deleteVertexArray(vao), gl.deleteBuffer(buffer);
        built.meshes = undefined;
      }
    if (!missing.length) return false;
    do {
      const built = missing.pop()!,
        { prisms, tall } = built.plot;
      built.meshes = [prisms.slice(0, tall), prisms.slice(tall)].map((some) => this.mesh(this.city, some));
      if (away(built) < 1.5 * SHADED) this.shadowsStale = true;
    } while (missing.length && performance.now() < until);
    return missing.length > 0;
  }

  buffers(city: City) {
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
    this.city = city;
    this.starts = starts(city);
    this.plots = plots(city, this.size, PLOT).map((plot) => ({ plot }));
    const decks = this.mesh(bridges(city));
    if (this.size === SIZE) this.build([0, 0], Infinity); // a wide city fills in from the view outwards
    // Tall, narrow crowns are palms.
    const palm = (i: number) => city.trees[i + 2] > 80 && city.trees[i + 3] < 26;
    const trees = Array.from({ length: city.trees.length / 4 }, (_, k) => 4 * k);
    this.woods = [
      this.wood(city.trees, trees.filter((i) => !palm(i)), [
        treeShape([[0, 0.04], [0.72, 0.1], [1, 0.38], [0.93, 0.64], [0.55, 0.9], [0, 1]], 8),
        treeShape([[0, 0.12], [0.86, 0.02], [1, 0.42], [0.55, 0.86], [0, 1]], 5),
        treeShape([[0, 0], [1, 0.4], [0, 1]], 4).subarray(0, 72),
      ]),
      this.wood(city.trees, trees.filter(palm), [palmShape(13), palmShape(6), palmShape(6)]),
    ];
    const row = this.groves(city.cars, Array.from({ length: city.cars.length / 4 }, (_, k) => 4 * k));
    const cars = start(row.words);
    this.parked = { buffer: gl.getParameter(gl.ARRAY_BUFFER_BINDING), groves: row.groves };
    field(0, 4, gl.UNSIGNED_SHORT, 8, 0, 1);
    const shape = carShape();
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, shape, gl.STATIC_DRAW);
    field(1, 4, gl.FLOAT, 28, 0);
    field(2, 3, gl.FLOAT, 28, 16);
    this.movers = [false, true].map((walking) => {
      const places = new Float32Array(5 * this.loops.reduce((sum, l) => sum + (l.walking === walking ? l.movers : 0), 0));
      const vao = start(places),
        buffer = gl.getParameter(gl.ARRAY_BUFFER_BINDING);
      field(0, 4, gl.FLOAT, 20, 0, 1);
      field(3, 1, gl.FLOAT, 20, 16, 1);
      const body = walking ? personShape() : shape;
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER, body, gl.STATIC_DRAW);
      field(1, 4, gl.FLOAT, 28, 0);
      field(2, 3, gl.FLOAT, 28, 16);
      return { walking, reach: walking ? 700 : 2600, places, vao, buffer, corners: body.length / 7 };
    });
    const lamps = start(city.lights);
    field(0, 3, gl.UNSIGNED_SHORT, 6, 0);
    gl.bindVertexArray(null);
    this.vao = { decks: decks.vao, cars, lamps };
    this.count = { decks: decks.count, carCorners: shape.length / 7, lamps: city.lights.length / 3 };
  }

  /** Set up the landmarks' mesh and the table of what they are made of. */
  landmarks({ marks, materials, vertices, indices }: LandmarkMesh) {
    const gl = this.gl;
    this.marks = marks;
    this.markShapes = gl.createVertexArray();
    gl.bindVertexArray(this.markShapes);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, vertices, gl.STATIC_DRAW);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, indices, gl.STATIC_DRAW);
    for (const [slot, size, type, normalized, offset] of [[0, 3, gl.FLOAT, false, 0], [1, 3, gl.BYTE, true, 12], [2, 2, gl.SHORT, false, 16], [3, 1, gl.UNSIGNED_BYTE, false, 20]] as [number, number, GLenum, boolean, number][]) {
      gl.enableVertexAttribArray(slot);
      gl.vertexAttribPointer(slot, size, type, normalized, MARK_STRIDE, offset);
    }
    gl.bindVertexArray(null);
    gl.activeTexture(gl.TEXTURE0 + 10);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA32F, 2, materials.length / 8, 0, gl.RGBA, gl.FLOAT, materials);
    for (const p of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, p, gl.NEAREST);
  }

  /** The landmarks in view, in as much detail as their distance asks for. */
  drawMarks(casting: number, use: (p: Program) => void, eye: Vec3, seen: Seen) {
    if (!this.marks.length) return;
    const gl = this.gl;
    use(this.programs.marks);
    gl.uniform1i(this.programs.marks.at("materials"), 10);
    gl.bindVertexArray(this.markShapes);
    for (const { middle, radius, near, levels } of this.marks) {
      const off = middle.map((v, i) => v - eye[i]),
        away = Math.hypot(...off) - radius;
      if (!seen(middle[0], middle[1], middle[2], radius)) continue;
      const level = casting === 1 ? 1 : away < 420 ? LEVELS : away < near ? 2 : 1;
      gl.drawElements(gl.TRIANGLES, levels[level] - levels[0], gl.UNSIGNED_INT, 4 * levels[0]);
    }
  }

  /** Records of four words that start with a place, sorted into groves. */
  groves(records: Uint16Array, picks: number[]) {
    const { size } = this,
      across = Math.ceil(size / GROVE);
    const at = (q: number) => Math.min(across - 1, Math.floor(((q / 65535) * size) / GROVE));
    const sorted: number[][] = [];
    for (const i of picks) (sorted[at(records[i + 1]) * across + at(records[i])] ??= []).push(i);
    const words = new Uint16Array(4 * picks.length),
      groves: Grove[] = [];
    let first = 0;
    sorted.forEach((some, g) => {
      groves.push({ x: ((g % across) + 0.5) * GROVE - size / 2, y: size / 2 - (Math.floor(g / across) + 0.5) * GROVE, first, count: some.length });
      for (const i of some) words.set(records.subarray(i, i + 4), 4 * first++);
    });
    return { words, groves };
  }

  /** Sort some trees into groves and set up both of their shapes. */
  wood(trees: Uint16Array, picks: number[], shapes: Float32Array[]): Wood {
    const gl = this.gl,
      { words, groves } = this.groves(trees, picks);
    const buffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, words, gl.STATIC_DRAW);
    return {
      buffer,
      groves,
      shapes: shapes.map((shape) => {
        const vao = gl.createVertexArray();
        gl.bindVertexArray(vao);
        gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
        gl.bufferData(gl.ARRAY_BUFFER, shape, gl.STATIC_DRAW);
        gl.enableVertexAttribArray(2);
        gl.vertexAttribPointer(2, 3, gl.FLOAT, false, 12, 0);
        for (const slot of [0, 1]) {
          gl.enableVertexAttribArray(slot);
          gl.vertexAttribDivisor(slot, 1);
        }
        return { vao, corners: shape.length / 3 };
      }),
    };
  }

  drawTrees(casting: number, use: (p: Program) => void, eye: Vec3, seen: Seen) {
    const gl = this.gl,
      at = this.programs.trees.at;
    use(this.programs.trees);
    const run = (wood: Wood, detail: number, first: number, count: number) => {
      const { vao, corners } = wood.shapes[detail];
      gl.bindVertexArray(vao);
      gl.bindBuffer(gl.ARRAY_BUFFER, wood.buffer);
      gl.vertexAttribPointer(0, 2, gl.UNSIGNED_SHORT, false, 8, 8 * first);
      gl.vertexAttribPointer(1, 2, gl.UNSIGNED_SHORT, false, 8, 8 * first + 4);
      gl.drawArraysInstanced(gl.TRIANGLES, 0, corners, count);
    };
    this.woods.forEach((wood, kind) => {
      gl.uniform1i(at("palm"), kind);
      for (const { x, y, first, count } of wood.groves) {
        const away = Math.hypot(x - eye[0], y - eye[1]);
        if ((!casting && away > FAR) || !seen(x, y, this.height(x, y), GROVE)) continue;
        run(wood, casting === 1 || away >= 2200 ? 2 : away < 900 ? 0 : 1, first, count);
      }
    });
  }

  setHour(hour: number) {
    this.sun = sunAt(hour);
    this.shadowsStale = true;
  }

  /** Ground height in metres, held at its edge value outside the square. */
  height(x: number, y: number) {
    const inside = (v: number) => Math.min(1, Math.max(0, v));
    return this.site.heightAtUV(inside(0.5 + x / this.size), inside(0.5 - y / this.size));
  }

  /** Camera position and basis for a view. */
  camera({ target, yaw, pitch, distance }: View) {
    const forward: Vec3 = [Math.sin(yaw) * Math.cos(pitch), Math.cos(yaw) * Math.cos(pitch), -Math.sin(pitch)];
    const right: Vec3 = [Math.cos(yaw), -Math.sin(yaw), 0];
    const eye = target.map((v, i) => v - forward[i] * distance) as Vec3;
    return { eye, forward, right, up: cross(right, forward) };
  }

  solids(casting: number, use: (p: Program) => void, eye: Vec3, seen: Seen) {
    const gl = this.gl,
      at = this.programs.land.at;
    use(this.programs.land);
    for (const land of casting ? this.grounds.slice(0, 1) : this.grounds) {
      gl.uniform1i(at("outside"), Number(land.unit === 6));
      gl.uniform1i(at("heights"), land.unit);
      gl.uniform1i(at("limit"), land.cells);
      gl.uniform4fv(at("frame"), land.frame);
      const lay = (cells: number, col: number, row: number, step: number) => {
        const { vao, count } = this.patches.get(cells)!;
        gl.uniform1i(at("cells"), cells);
        gl.uniform3i(at("block"), col, row, step);
        gl.bindVertexArray(vao);
        gl.drawElements(gl.TRIANGLES, count, gl.UNSIGNED_INT, 0);
      };
      if (land.unit === 6) lay(WIDE_CELLS, 0, 0, 1);
      else
        for (const { col, row, middle, reach } of this.blocks) {
          if (!seen(...middle, reach)) continue;
          const away = Math.hypot(middle[0] - eye[0], middle[1] - eye[1], middle[2] - eye[2]) - reach;
          const step = casting === 1 || away > 5000 ? 4 : away > 2200 ? 2 : 1;
          lay(BLOCK / step, col, row, step);
        }
    }
    use(this.programs.city);
    gl.bindVertexArray(this.vao.decks);
    gl.drawArrays(gl.TRIANGLES, 0, this.count.decks);
    for (const { plot, meshes } of this.plots) {
      if (!meshes || !seen(plot.x, plot.y, this.height(plot.x, plot.y), plot.reach)) continue;
      const far = !casting && Math.hypot(plot.x - eye[0], plot.y - eye[1], eye[2]) > (this.small() ? FAR : 2 * FAR) + plot.reach;
      for (const { vao, count } of far ? meshes.slice(0, 1) : meshes) {
        gl.bindVertexArray(vao);
        gl.drawArrays(gl.TRIANGLES, 0, count);
      }
    }
    this.drawMarks(casting, use, eye, seen);
    this.drawTrees(casting, use, eye, seen);
    if (casting === 1 || eye[2] > 2600) return;
    use(this.programs.cars);
    gl.uniform1f(this.programs.cars.at("moving"), 0);
    gl.bindVertexArray(this.vao.cars);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.parked.buffer);
    for (const { x, y, first, count } of this.parked.groves) {
      if (Math.hypot(x - eye[0], y - eye[1]) > 2600 + GROVE || !seen(x, y, this.height(x, y), GROVE)) continue;
      gl.vertexAttribPointer(0, 4, gl.UNSIGNED_SHORT, false, 8, 8 * first);
      gl.drawArraysInstanced(gl.TRIANGLES, 0, this.count.carCorners, count);
    }
    // shortcut: what moves casts no shadow, since the shadow maps are only drawn again when the view moves.
    if (casting || this.clock === null) return;
    gl.uniform1f(this.programs.cars.at("moving"), 1);
    for (const { walking, reach, places, vao, buffer, corners } of this.movers) {
      const count = place(this.loops, walking, this.clock, eye, reach, places);
      if (!count) continue;
      gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
      gl.bufferSubData(gl.ARRAY_BUFFER, 0, places, 0, 5 * count);
      gl.bindVertexArray(vao);
      gl.drawArraysInstanced(gl.TRIANGLES, 0, corners, count);
    }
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
  draw({ eye, forward, right, up, lens, focus, distance, near = Math.max(0.6, distance * 0.02) }: Shot, wire = 0, width = this.gl.canvas.width, height = this.gl.canvas.height, follow = true) {
    const gl = this.gl;
    const far = 40000;
    const use = (casting: number) => (p: Program) => {
      gl.useProgram(p.program);
      gl.uniform3fv(p.at("eye"), eye);
      gl.uniform3fv(p.at("sun"), this.sun);
      gl.uniformMatrix3fv(p.at("axes"), false, [...right, ...up, ...forward]);
      gl.uniform4f(p.at("lens"), lens[0], lens[1], (far + near) / (far - near), (-2 * far * near) / (far - near));
      gl.uniformMatrix4fv(p.at("sunView"), false, this.sunView);
      gl.uniformMatrix4fv(p.at("sunClose"), false, this.sunClose);
      gl.uniform1i(p.at("casting"), casting);
      gl.uniform4f(p.at("mesh"), wire, focus[0], focus[1], Math.min(2600, 250 + distance * 0.9));
      gl.uniform4fv(p.at("around"), this.around);
    };
    gl.enable(gl.DEPTH_TEST);
    gl.disable(gl.BLEND);
    // After sunset nothing is lit by the sun, so any map from above will do.
    const sun: Vec3 = this.sun[2] > 0.03 ? this.sun : [0.6, 0, 0.8];
    const { minM, maxM } = this.site.meta;
    const cast = (index: number, { x, y, half }: { x: number; y: number; half: number }) => {
      const { frame, unit, size } = this.shadows[index];
      // The map cannot be read while it is being drawn.
      gl.activeTexture(gl.TEXTURE0 + unit);
      const depth = gl.getParameter(gl.TEXTURE_BINDING_2D);
      gl.bindTexture(gl.TEXTURE_2D, null);
      gl.bindFramebuffer(gl.FRAMEBUFFER, frame);
      gl.viewport(0, 0, size, size);
      gl.clear(gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.POLYGON_OFFSET_FILL);
      gl.polygonOffset(1.5, 3);
      this.solids(index + 1, use(index + 1), eye, (a, b, _, reach) => Math.max(Math.abs(a - x), Math.abs(b - y)) < half + reach + 200);
      gl.disable(gl.POLYGON_OFFSET_FILL);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.bindTexture(gl.TEXTURE_2D, depth);
    };
    // Follow the view with the sharp map, a step at a time.
    const half = Math.min(1500, 160 + distance * 0.55),
      last = this.closeUp;
    const moved = !last.half || (follow && (Math.hypot(focus[0] - last.x, focus[1] - last.y) > 0.2 * last.half || Math.abs(half / last.half - 1) > 0.25));
    // In a wide city the other map follows too, in longer steps.
    const room = this.size / 2 - SHADED,
      [x, y] = [0, 1].map((k) => Math.max(-room, Math.min(room, focus[k])));
    const gone = !this.shaded.half || (follow && Math.hypot(x - this.shaded.x, y - this.shaded.y) > 0.25 * SHADED);
    if (this.shadowsStale || gone) {
      this.shaded = { x, y, half: SHADED };
      this.sunView = sunMatrix(sun, minM - 65, maxM + 160, [x, y], SHADED, this.size);
    }
    if (this.shadowsStale || moved) {
      this.closeUp = { x: focus[0], y: focus[1], half };
      this.sunClose = sunMatrix(sun, minM - 65, maxM + 160, [focus[0], focus[1]], half, this.size);
    }
    if (this.shadowsStale || gone) cast(0, this.shaded);
    if (this.shadowsStale || moved) cast(1, this.closeUp);
    this.shadowsStale = false;
    gl.viewport(0, gl.canvas.height - height, width, height);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    const edge = lens.map((l) => Math.hypot(1, l));
    this.solids(0, use(0), eye, (x, y, z, reach) => {
      const off = [x - eye[0], y - eye[1], z - eye[2]];
      const [across, high, deep] = [right, up, forward].map((axis) => off[0] * axis[0] + off[1] * axis[1] + off[2] * axis[2]);
      return deep > -reach && Math.abs(across) * lens[0] - deep < reach * edge[0] && Math.abs(high) * lens[1] - deep < reach * edge[1];
    });
    for (const actor of this.actors) actor.draw(this, use(0));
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
  }
}
