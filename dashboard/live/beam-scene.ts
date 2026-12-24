// KestrelBeam's WebGL 2 renderer: aerial photos on USGS terrain, lidar-height buildings, bridges,
// trees and street lights, with the wider field map around the square.
import { FieldSite, atlasOf } from "./geography.ts";
import { Blocks, SIZE, STRIDE, apart, bridges, cityMesh, cross, plots, starts, sunAt, sunMatrix, unpack, unpackBlock } from "./beam-model.ts";
import type { Ball, City, CityMeta, Vec3 } from "./beam-model.ts";
import * as shader from "./beam-shaders.ts";
import { LEVELS, MARK_STRIDE, landmarkMesh, readLandmarks } from "./landmarks.ts";
import type { Landmark, LandmarkMesh } from "./landmarks.ts";
import { photoLayers, putPhoto, slanted } from "./photo-layers.ts";
import { place, readStreets } from "./streets.ts";
import type { Loop } from "./streets.ts";

const WIDE_CELLS = 256;
/** Terrain, in blocks of this many samples a side. */
const BLOCK = 100;
/** Low buildings, trees and sharper photos are loaded out to this many metres ahead of the camera, by apart(). A phone gets
 *  less. Tall buildings and landmarks have no limit: they make the skyline. */
const NEAR = 5000;
/** What no camera has been near for this many milliseconds is freed. Several cameras may take turns. */
const LINGER = 3000;
/** Milliseconds in each picture for sending the city to the graphics card. */
const BUDGET = 5;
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
  /** Centre of the shadow map that follows the aircraft. */
  aircraft?: Vec3;
}

export type Program = { program: WebGLProgram; at: (name: string) => WebGLUniformLocation | null };

async function get(url: string) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Could not load ${url.split("/").pop()} (${response.status})`);
  return response;
}
const picture = async (url: string, size?: number) =>
  createImageBitmap(await (await get(url)).blob(), size ? { resizeWidth: size, resizeHeight: size, resizeQuality: "high" } : {});

/** How many photo tiles the half-size set holds. */
const POOL = 49;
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
/** The corners of a car's body and cabin, which are all that shows from further off. */
const FEW = 60;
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
/** A layer of a set of photos: which tile it holds, and when a camera last wanted it. */
interface Tile {
  tile: number;
  loaded: boolean;
  seen: number;
}
/** Some buildings or a landmark, on the graphics card only while a camera is near. */
export interface Piece extends Ball {
  /** From how many metres it is wanted, by apart(). */
  limit: number;
  /** When a camera was last near it. */
  seen: number;
  build(): Shape;
  shape?: Shape;
}
interface Shape {
  vao: WebGLVertexArrayObject;
  buffers: WebGLBuffer[];
  count: number;
  /** For a landmark, its levels of detail. */
  mark?: Landmark;
}
/** What one file of the city holds. */
interface Share extends Ball {
  city: City;
  solid: Blocks;
  pieces: Piece[];
  /** Broad crowns, then palms. */
  woods: Wood[];
  parked: Wood;
}
/** A photo tile of the square, and in a wide city what stands on it while a camera is near. */
interface Quarter extends Ball {
  seen: number;
  loading: boolean;
  share?: Share;
}
/** Something else to draw in the city, such as the drone one flies. */
export interface Actor {
  draw(scene: BeamScene, use: (p: Program) => void, casting?: boolean): void;
}

export class BeamScene {
  declare gl: WebGL2RenderingContext;
  /** On a phone or a small graphics card. */
  declare small: boolean;
  /** NEAR, or less there. */
  declare near: number;
  declare site: FieldSite;
  declare around: number[];
  /** The city, a sharper square around the view, and a small moving map during flight. */
  declare shadows: { frame: WebGLFramebuffer; unit: number; size: number }[];
  /** Metres and photo tiles on each side of the square. */
  size = SIZE;
  tiles = 7;
  /** Index grids by how many cells they have a side, and the two grounds they are laid over. */
  declare patches: Map<number, { vao: WebGLVertexArrayObject; count: number }>;
  declare grounds: { frame: number[]; cells: number; unit: number }[];
  /** The ground's blocks of BLOCK samples: first column and row, middle, and half the height they span. */
  declare blocks: { col: number; row: number; middle: Vec3; reach: number }[];
  /** What is always there: all of an 8 km square, or the tall buildings, bridges and lights of a wide one. */
  declare base: Share;
  /** The photo tiles, row by row from the north-west. */
  quarters: Quarter[] = [];
  actors: Actor[] = [];
  declare vao: Record<"decks" | "cars" | "lamps", WebGLVertexArrayObject>;
  declare count: Record<"decks" | "carCorners" | "lamps", number>;
  /** For broad crowns and for palms: shapes for close by, further off and the distance, with their corner counts. */
  declare crowns: { vao: WebGLVertexArrayObject; corners: number }[][];
  loops: Loop[] = [];
  movers: Movers[] = [];
  waterMask?: ImageData;
  lens = new Float32Array(4);
  hdr = false;
  detail = false;
  /** Seconds, which alone set where the traffic and the people are; null keeps the streets empty. */
  clock: number | null = 0;
  waveTime = 0;
  declare programs: Record<"sky" | "land" | "city" | "marks" | "trees" | "cars" | "lamps", Program>;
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
  /** No file is asked for before this time, after one did not load. */
  quiet = 0;
  /** A timer for what has to wait until another camera is done with a layer. */
  again = 0;
  sun: Vec3 = sunAt(12);
  shadowsStale = true;
  /** Something that casts a shadow has arrived since the shadow maps were drawn, at this time. */
  fresh = false;
  cast = 0;
  /** Whether the pools of light under the street lamps have been painted. */
  glowing = false;

  constructor(canvas: HTMLCanvasElement) {
    const gl = canvas.getContext("webgl2", { alpha: false, antialias: true, powerPreference: "high-performance" });
    if (!gl) throw new Error("WebGL 2 is unavailable. Turn on graphics acceleration in your browser and reload.");
    this.gl = gl;
    this.small = matchMedia("(pointer:coarse)").matches || gl.getParameter(gl.MAX_TEXTURE_SIZE) < 8192;
    this.near = this.small ? 0.7 * NEAR : NEAR;
  }

  /** Load what the first picture needs. stream() then brings in what is round the camera, and fill() the rest. */
  async load(city: string, flyable = false) {
    const gl = this.gl,
      path = `assets/beam/${city}/`,
      region = `assets/atlas/${atlasOf(city)}/`; // the land round the city
    const [site, wide, words, water, wideWater] = await Promise.all([
      FieldSite.read(path),
      FieldSite.read(region),
      get(path + "city.bin").then((r) => r.arrayBuffer()),
      picture(path + "water.png", this.small ? 4096 : undefined),
      picture(region + "water.png", 2048),
    ]);
    this.site = site;
    const meta = site.meta as CityMeta;
    this.size = meta.size ?? SIZE;
    this.tiles = meta.tiles ?? 7;
    const { size, tiles } = this;
    // The wider map is positioned by the corners of the square, so the two photos meet at its edge.
    const [w, s, e, n] = site.meta.bounds3857,
      [W, S, E, N] = wide.meta.bounds3857;
    const [du, dv] = [(e - w) / (E - W), -(n - s) / (N - S)];
    this.around = [((e + w) / 2 - W) / (E - W), (N - (n + s) / 2) / (N - S), du / this.size, dv / this.size];

    this.programs = await this.ready({
      sky: this.link(shader.skyVertex, shader.skyFragment),
      land: this.link(shader.landVertex, shader.landFragment),
      city: this.link(shader.cityVertex, shader.cityFragment),
      marks: this.link(shader.markVertex, shader.markFragment),
      trees: this.link(shader.treeVertex, shader.treeFragment),
      cars: this.link(shader.carVertex, shader.carFragment),
      lamps: this.link(shader.lampVertex, shader.lampFragment),
    });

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
    this.image(2, wideWater);
    if (flyable) {
      // A small copy of the same coastline for the surf sound, before image() releases it.
      const map = document.createElement("canvas");
      map.width = map.height = 1024;
      const context = map.getContext("2d")!;
      context.drawImage(water, 0, 0, map.width, map.height);
      this.waterMask = context.getImageData(0, 0, map.width, map.height);
    }
    this.image(3, water, true);
    this.rough = Array.from({ length: POOL }, () => null);
    photoLayers(gl, 0, this.small ? 512 : 1024, POOL);
    this.sharp = Array.from({ length: this.small ? 4 : 9 }, () => null);
    photoLayers(gl, 8, this.small ? 1024 : 2048, this.sharp.length);
    this.slots = new Int16Array(tiles ** 2 * 2).fill(-1);
    gl.activeTexture(gl.TEXTURE0 + 11);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    for (const p of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, p, gl.NEAREST);
    this.place();
    const cells = site.meta.samples - 1;
    this.surface(5, cells, (i, j) => site.heightAtUV(i / cells, j / cells));
    const [reachX, reachY] = [1 / this.around[2], -1 / this.around[3]];
    this.surface(6, WIDE_CELLS, (i, j) => wide.heightAtUV(i / WIDE_CELLS, j / WIDE_CELLS));
    this.patches = new Map([BLOCK, BLOCK / 2, BLOCK / 4, WIDE_CELLS].map((n) => [n, this.patch(n)]));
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

    this.shadows = (flyable ? [7, 9, 15] : [7, 9]).map((unit) => {
      const size = Math.min(gl.getParameter(gl.MAX_TEXTURE_SIZE), (this.small ? 2048 : 4096) / (unit === 15 ? 2 : 1));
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

    this.base = this.share(unpack(words, meta.counts), { x: 0, y: 0, z: 0, reach: size });
    this.buffers(this.base.city);
    this.quarters = Array.from({ length: tiles ** 2 }, (_, i) => {
      const [x, y] = [(((i % tiles) + 0.5) / tiles - 0.5) * size, (0.5 - (Math.floor(i / tiles) + 0.5) / tiles) * size];
      return { x, y, z: this.height(x, y), reach: (0.6 * size) / tiles, seen: 0, loading: false };
    });
    gl.depthFunc(gl.LEQUAL);
  }

  /** Bring in what the first picture did without: blurred photos of the square and the land outside it, then a sharper one
   *  of the square and the landmarks, and then the land outside and the traffic. */
  async fill(city: string, arrived: () => void) {
    const path = `assets/beam/${city}/`,
      region = `assets/atlas/${atlasOf(city)}/`;
    const photo = (unit: number, url: string, size?: number) => picture(url, size).then((image) => this.image(unit, image));
    const bring = (...jobs: Promise<void>[]) => Promise.allSettled(jobs.map((job) => job.then(arrived)));
    await bring(photo(12, path + "whole-small.webp"), photo(1, region + "aerial-small.webp"));
    const results = await bring(
      photo(12, path + "whole.webp", this.small ? 2048 : undefined),
      get(path + "landmarks.bin").then((r) => r.arrayBuffer()).then(readLandmarks).then((models) => this.landmarks(models))
    );
    results.push(
      ...(await bring(
        photo(1, region + "aerial.webp", 3072),
        get(path + "streets.bin").then((r) => r.arrayBuffer()).then((data) => this.traffic(readStreets(data, this.size)))
      ))
    );
    const failed = results.find((result) => result.status === "rejected");
    if (failed) throw failed.reason;
  }

  /** Flight materials stream separately so the map can open even on a slow connection. */
  async lighting(arrived: () => void) {
    const { gl } = this;
    const read = async (name: string, bytes: number) => {
      const data = await (await get("assets/flight/" + name + ".bin")).arrayBuffer();
      if (data.byteLength !== bytes) throw new Error("Incomplete " + name + " texture");
      return data;
    };
    const sky = async () => {
      const pixels = new Uint32Array(await read("sky", 5592320));
      gl.activeTexture(gl.TEXTURE0 + 13);
      gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
      gl.texStorage2D(gl.TEXTURE_2D, 8, gl.RGB9_E5, 2048, 512);
      let offset = 0;
      for (let level = 0; level < 8; level++) {
        const w = 2048 >> level, h = 512 >> level;
        gl.texSubImage2D(gl.TEXTURE_2D, level, 0, 0, w, h, gl.RGB, gl.UNSIGNED_INT_5_9_9_9_REV, pixels, offset);
        offset += w * h;
      }
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      this.hdr = true;
      arrived();
    };
    const ground = async () => {
      const pixels = new Uint8Array(await read("ground", 3 * 512 * 512 * 4));
      gl.activeTexture(gl.TEXTURE0 + 14);
      gl.bindTexture(gl.TEXTURE_2D_ARRAY, gl.createTexture());
      gl.texImage3D(gl.TEXTURE_2D_ARRAY, 0, gl.RGBA8, 512, 512, 3, 0, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
      gl.generateMipmap(gl.TEXTURE_2D_ARRAY);
      gl.texParameteri(gl.TEXTURE_2D_ARRAY, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      slanted(gl, gl.TEXTURE_2D_ARRAY);
      this.detail = true;
      arrived();
    };
    await Promise.all([sky(), ground()]);
  }

  /** Tell the shaders which photos have arrived. */
  place() {
    const gl = this.gl;
    gl.activeTexture(gl.TEXTURE0 + 11);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RG16I, this.tiles, this.tiles, 0, gl.RG_INTEGER, gl.SHORT, this.slots);
  }

  /** A tile's row and column, as its files are called. */
  named = (tile: number) => Math.floor(tile / this.tiles).toString(16) + (tile % this.tiles).toString(16);

  /** Bring in what a camera needs next and free what it has left behind: files a few at a time, and buildings for a few
   *  milliseconds in each picture. The nearest comes first, and what lies ahead before what lies behind. */
  stream(path: string, shot: Shot, arrived: () => void) {
    const now = performance.now(),
      { near } = this;
    const files: { away: number; fetch: () => Promise<void> | undefined }[] = [];
    const tiles = this.quarters.map((quarter, tile) => ({ tile, quarter, away: apart(shot, quarter) })).sort((a, b) => a.away - b.away);
    if (this.size > SIZE)
      for (const { tile, quarter, away } of tiles) {
        if (away < 1.25 * near) quarter.seen = now;
        if (quarter.share && now - quarter.seen > LINGER) this.leave(quarter);
        if (!quarter.share && !quarter.loading && away < near) files.push({ away, fetch: () => this.settle(path, quarter, tile) });
      }
    // Further out, a screen pixel is coarser than the full-size photos, and then than the half-size ones.
    for (const [set, name, unit, limit, wait] of [[this.rough, "far", 0, near, 0], [this.sharp, "photo", 8, 1300, 600]] as const)
      for (const { tile, away } of tiles.filter(({ away }) => away < limit).slice(0, set.length)) {
        const held = set.find((layer) => layer?.tile === tile);
        if (held) held.seen = now;
        else files.push({ away: away + wait, fetch: () => this.photo(`${path}${name}-${this.named(tile)}.webp`, set, unit, tile, arrived) });
      }
    files.sort((a, b) => a.away - b.away);
    for (const { fetch } of files) {
      if (this.fetching >= 6 || now < this.quiet) break;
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
  photo(url: string, set: (Tile | null)[], unit: number, tile: number, arrived: () => void) {
    const now = performance.now(),
      idle = (layer: Tile | null) => (!layer ? Infinity : layer.loaded ? now - layer.seen : 0);
    const free = set.reduce((best, layer, i) => (idle(layer) > idle(set[best]) ? i : best), 0);
    if (idle(set[free]) < 500) {
      this.again ||= window.setTimeout(() => ((this.again = 0), arrived()), 500);
      return undefined;
    }
    const kind = unit ? 1 : 0,
      old = set[free];
    if (old) {
      this.slots[2 * old.tile + kind] = -1;
      this.place();
    }
    const next: Tile = (set[free] = { tile, loaded: false, seen: now });
    const load = async () => {
      try {
        const px = (unit ? 2048 : 1024) / (this.small ? 2 : 1);
        putPhoto(this.gl, unit, free, await picture(url, px));
      } catch (error) {
        set[free] = null;
        throw error;
      }
      this.slots[2 * tile + kind] = free;
      this.place();
      next.loaded = true;
    };
    return load();
  }

  /** Fetch what stands on one tile of a wide city. */
  async settle(path: string, quarter: Quarter, tile: number) {
    quarter.loading = true;
    try {
      const data = await (await get(`${path}block-${this.named(tile)}.bin`)).arrayBuffer();
      quarter.share = this.share(unpackBlock(data), quarter);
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
    quarter.share = undefined;
  }
  free(piece: Piece) {
    if (!piece.shape) return;
    this.gl.deleteVertexArray(piece.shape.vao);
    for (const buffer of piece.shape.buffers) this.gl.deleteBuffer(buffer);
    piece.shape = undefined;
  }
  /** Every share of the city that is loaded. */
  get shares() {
    return [this.base, ...this.quarters.flatMap(({ share }) => share ?? [])];
  }

  /** Send the pieces nearest a camera to the graphics card for a few milliseconds, and free those it has left. True while
   *  some are missing. */
  build(shot: Pick<Shot, "eye" | "forward">, now: number) {
    const missing: { away: number; piece: Piece }[] = [];
    for (const { pieces } of this.shares)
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
      this.fresh ||= this.shades(piece);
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
    return this.shares.flatMap((share) => (Math.max(Math.abs(x - share.x), Math.abs(y - share.y)) < share.reach + 200 ? share.solid.parts(x, y) : []));
  }

  /** Start on a program. The graphics driver may work on several at once, until one is asked about. */
  link(vertex: string, fragment: string) {
    const gl = this.gl,
      program = gl.createProgram();
    for (const [type, text] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, shader.surface + fragment]] as const) {
      const stage = gl.createShader(type)!;
      gl.shaderSource(stage, shader.common(this.size, this.tiles) + text);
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
    ["photo", "wide", "wideWater", "water", "glow", "heights", "", "shadow", "sharp", "shadowClose", "", "slots", "whole", "skyMap", "groundMap", "shadowMoving"].forEach((name, unit) => name && gl.uniform1i(at(name), unit));
    gl.uniform1i(at("surface"), 5);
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

  /** The pool of light under each street lamp, painted once from above. */
  pools(city: City) {
    const canvas = document.createElement("canvas");
    const size = this.small ? 2048 : 4096;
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
  mesh(city: City, some?: number[], from?: ReturnType<typeof starts>): Shape {
    const gl = this.gl;
    const { data, count } = cityMesh(city, (x, y) => this.height(x, y), this.size, some, from);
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

  /** Sort what a file holds into pieces. They reach the graphics card one by one, through build(). */
  share(city: City, { x, y, z, reach }: Ball): Share {
    const from = starts(city),
      every = (words: Uint16Array) => Array.from({ length: words.length / 4 }, (_, k) => 4 * k);
    // Tall, narrow crowns are palms.
    const palm = (i: number) => city.trees[i + 2] > 80 && city.trees[i + 3] < 26;
    const pieces = plots(city, this.size, this.cell).flatMap(({ prisms, tall, ...plot }) =>
      [prisms.slice(0, tall), prisms.slice(tall)].flatMap((some, low): Piece[] =>
        some.length ? [{ ...plot, z: this.height(plot.x, plot.y), limit: low ? this.near : Infinity, seen: 0, build: () => this.mesh(city, some, from) }] : []
      )
    );
    const trees = every(city.trees);
    return {
      x, y, z, reach, city, pieces,
      solid: new Blocks(city, this.size, from),
      woods: [trees.filter((i) => !palm(i)), trees.filter(palm)].map((some) => this.groves(city.trees, some)),
      parked: this.groves(city.cars, every(city.cars)),
    };
  }
  /** Buildings, trees and cars are loaded, drawn and skipped in square cells of this many metres, four to a photo tile. */
  get cell() {
    return this.size / this.tiles / 2;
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
    const decks = this.mesh(bridges(city));
    this.crowns = [
      [
        treeShape([[0, 0.04], [0.72, 0.1], [1, 0.38], [0.93, 0.64], [0.55, 0.9], [0, 1]], 8),
        treeShape([[0, 0.12], [0.86, 0.02], [1, 0.42], [0.55, 0.86], [0, 1]], 5),
        treeShape([[0, 0], [1, 0.4], [0, 1]], 4).subarray(0, 72),
      ],
      [palmShape(13), palmShape(6), palmShape(6)],
    ].map((shapes) =>
      shapes.map((shape) => {
        const vao = start(shape);
        field(2, 3, gl.FLOAT, 12, 0);
        // Their places come from the wood that is drawn.
        for (const slot of [0, 1]) {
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
    const lamps = start(city.lights);
    field(0, 3, gl.UNSIGNED_SHORT, 6, 0);
    gl.bindVertexArray(null);
    this.vao = { decks: decks.vao, cars, lamps };
    this.count = { decks: decks.count, carCorners: car.length / 7, lamps: city.lights.length / 3 };
  }

  /** Let cars and people out onto the streets. */
  traffic(loops: Loop[]) {
    const { gl } = this;
    this.loops = loops;
    this.movers = [false, true].map((walking) => {
      const places = new Float32Array(5 * loops.reduce((sum, l) => sum + (l.walking === walking ? l.movers : 0), 0)),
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

  /** Set up the table of what the landmarks are made of, and one piece for each. */
  landmarks({ materials, models }: Awaited<ReturnType<typeof readLandmarks>>) {
    const gl = this.gl;
    for (const model of models) {
      const [x, y, z] = model.entry.middle;
      this.base.pieces.push({ x, y, z, reach: 500, limit: Infinity, seen: 0, build: () => this.landmark(landmarkMesh({ materials, models: [model] })) });
    }
    const table = landmarkMesh({ materials, models: [] }).materials;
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
    for (const [slot, size, type, normalized, offset] of [[0, 3, gl.FLOAT, false, 0], [1, 3, gl.BYTE, true, 12], [2, 2, gl.SHORT, false, 16], [3, 1, gl.UNSIGNED_BYTE, false, 20]] as [number, number, GLenum, boolean, number][]) {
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
    for (const { shape } of this.base.pieces) {
      if (!shape?.mark) continue;
      const { middle, radius, near, levels } = shape.mark;
      if (!seen(...middle, radius)) continue;
      const away = Math.hypot(...middle.map((v, i) => v - eye[i])) - radius;
      const level = casting === 1 ? 1 : away < 420 ? LEVELS : away < near ? 2 : 1;
      gl.bindVertexArray(shape.vao);
      gl.drawElements(gl.TRIANGLES, levels[level] - levels[0], gl.UNSIGNED_INT, 4 * levels[0]);
    }
  }

  /** Records of four words that start with a place, sorted into groves on the graphics card. */
  groves(records: Uint16Array, picks: number[]): Wood {
    const { size, cell, gl } = this,
      across = Math.ceil(size / cell);
    const at = (q: number) => Math.min(across - 1, Math.floor(((q / 65535) * size) / cell));
    const sorted: number[][] = [];
    for (const i of picks) (sorted[at(records[i + 1]) * across + at(records[i])] ??= []).push(i);
    const words = new Uint16Array(4 * picks.length),
      groves: Grove[] = [];
    let first = 0;
    sorted.forEach((some, g) => {
      const [x, y] = [((g % across) + 0.5) * cell - size / 2, size / 2 - (Math.floor(g / across) + 0.5) * cell];
      groves.push({ x, y, z: this.height(x, y), reach: cell, first, count: some.length });
      for (const i of some) words.set(records.subarray(i, i + 4), 4 * first++);
    });
    const buffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, words, gl.STATIC_DRAW);
    return { buffer, groves };
  }

  drawTrees(casting: number, use: (p: Program) => void, shot: Shot, seen: Seen) {
    const gl = this.gl,
      { eye } = shot;
    use(this.programs.trees);
    this.crowns.forEach((crowns, kind) => {
      gl.uniform1i(this.programs.trees.at("palm"), kind);
      for (const { woods } of this.shares) {
        const { buffer, groves } = woods[kind];
        for (const grove of groves) {
          const { x, y, z, reach, first, count } = grove;
          if ((!casting && apart(shot, grove) > this.near) || !seen(x, y, z, reach)) continue;
          const away = Math.hypot(x - eye[0], y - eye[1]);
          const { vao, corners } = crowns[casting === 1 || away >= 1400 ? 2 : away < 650 ? 0 : 1];
          gl.bindVertexArray(vao);
          gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
          gl.vertexAttribPointer(0, 2, gl.UNSIGNED_SHORT, false, 8, 8 * first);
          gl.vertexAttribPointer(1, 2, gl.UNSIGNED_SHORT, false, 8, 8 * first + 4);
          gl.drawArraysInstanced(gl.TRIANGLES, 0, corners, count);
        }
      }
    });
  }

  setHour(hour: number) {
    this.sun = sunAt(hour);
    this.shadowsStale = true;
    if (this.sun[2] >= 0.08 || this.glowing) return;
    this.glowing = true;
    this.image(4, this.pools(this.base.city), true);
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

  solids(casting: number, use: (p: Program) => void, shot: Shot, seen: Seen) {
    const gl = this.gl,
      { eye } = shot,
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
    for (const { pieces } of this.shares)
      for (const { x, y, z, reach, shape } of pieces) {
        if (!shape || shape.mark || !seen(x, y, z, reach)) continue;
        gl.bindVertexArray(shape.vao);
        gl.drawArrays(gl.TRIANGLES, 0, shape.count);
      }
    this.drawMarks(casting, use, shot, seen);
    this.drawTrees(casting, use, shot, seen);
    if (casting === 1 || eye[2] > 2600) return;
    use(this.programs.cars);
    gl.uniform1f(this.programs.cars.at("moving"), 0);
    gl.bindVertexArray(this.vao.cars);
    for (const { parked } of this.shares) {
      gl.bindBuffer(gl.ARRAY_BUFFER, parked.buffer);
      for (const { x, y, z, reach, first, count } of parked.groves) {
        const away = Math.hypot(x - eye[0], y - eye[1]) - reach;
        if (away > 2600 || !seen(x, y, z, reach)) continue;
        gl.vertexAttribPointer(0, 4, gl.UNSIGNED_SHORT, false, 8, 8 * first);
        gl.drawArraysInstanced(gl.TRIANGLES, 0, away > 700 ? FEW : this.count.carCorners, count);
      }
    }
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
    const far = 40000;
    this.lens.set([lens[0], lens[1], (far + near) / (far - near), (-2 * far * near) / (far - near)]);
    const craft = shot.aircraft;
    const moving = craft && this.shadows[2] && this.sun[2] > 0.03
      ? sunMatrix(this.sun, craft[2] - 65, craft[2] + 65, craft, 65, this.size)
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
      if (index === 2) this.drawMovers(use(3), eye[2], true);
      else this.solids(index + 1, use(index + 1), shot, (a, b, _, reach) => Math.max(Math.abs(a - x), Math.abs(b - y)) < half + reach + 200);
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
    this.placeMovers(eye);
    if (moving) cast(2, this.closeUp);
    gl.bindFramebuffer(gl.FRAMEBUFFER, target);
    gl.viewport(0, gl.canvas.height - height, width, height);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    const edge = lens.map((l) => Math.hypot(1, l));
    this.solids(0, use(0), shot, (x, y, z, reach) => {
      const off = [x - eye[0], y - eye[1], z - eye[2]];
      const [across, high, deep] = [right, up, forward].map((axis) => off[0] * axis[0] + off[1] * axis[1] + off[2] * axis[2]);
      return deep > -reach && Math.abs(across) * lens[0] - deep < reach * edge[0] && Math.abs(high) * lens[1] - deep < reach * edge[1];
    });
    this.drawMovers(use(0), eye[2]);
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
