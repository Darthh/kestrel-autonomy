import { STRIDE, apart } from "./beam-model.ts";
import type { Vec3 } from "./beam-model.ts";
import { GroundPainter, WINDOWS } from "./pilot-ground.ts";
import { photoLayers, putPhoto } from "./photo-layers.ts";
import { BLOCK, CELLS, COVER, HALF, STEP, TILE, TILES, WIDTH, clamp, pad, photoFile, seed, touch } from "./pilot-model.ts";
import type { Block, CameraPose, Flight, Plains } from "./pilot-model.ts";
import * as shader from "./pilot-shaders.ts";
import * as target from "./pilot-target.ts";

// The texture unit of each sampler.
const UNITS = ["photo", "grain", "grid", "cover", "planNear", "planFar", "leaves", "detail", "turf", "sprigs", "whole", "slots"];
/** Metres within which buildings and trees are drawn. The haze has taken what is further away. */
const CITY = 7500,
  /** Blocks this far away are freed again. The gap keeps those at the edge from coming and going. */
  GONE = 9000,
  WOODS = 2450;
/** How many sharp photos the graphics card holds. They reach about as far as the haze lets one see. */
const POOL = 49;
/** Blocks this near are built before the next frame is shown. The others follow a few milliseconds at a time. */
const AT_ONCE = 1100;
// Grass grows in three squares round the camera: metres per tuft, tufts per side, and a tuft's width and height.
const RINGS = [
  [0.2, 130, 0.42, 0.34],
  [0.42, 200, 0.75, 0.46],
  [1.1, 254, 2, 0.52],
];

function link(gl: WebGL2RenderingContext, vertex: string, fragment: string) {
  const program = gl.createProgram();
  for (const [type, text] of [
    [gl.VERTEX_SHADER, vertex],
    [gl.FRAGMENT_SHADER, fragment],
  ] as const) {
    const stage = gl.createShader(type)!;
    gl.shaderSource(stage, shader.common + text);
    gl.compileShader(stage);
    gl.attachShader(program, stage);
    gl.deleteShader(stage);
  }
  gl.linkProgram(program);
  return program;
}
/** Start on the shaders. The graphics driver works on them side by side while the map is still loading. */
export function prepare(canvas: HTMLCanvasElement) {
  const gl = canvas.getContext("webgl2", {
    alpha: false,
    antialias: true,
    powerPreference: "high-performance",
  });
  if (!gl) throw Error("WebGL 2 is unavailable. Enable graphics acceleration in Chrome and reload.");
  return {
    gl,
    sky: link(gl, shader.skyVertex, shader.skyFragment),
    land: link(gl, shader.landVertex, shader.landFragment),
    city: link(gl, shader.cityVertex, shader.cityFragment),
    plants: link(gl, shader.plantVertex, shader.plantFragment),
    grass: link(gl, shader.grassVertex, shader.grassFragment),
    thing: link(gl, target.thingVertex, target.thingFragment),
    mark: link(gl, target.markVertex, target.markFragment),
    puff: link(gl, target.puffVertex, target.puffFragment),
    trail: link(gl, target.trailVertex, target.trailFragment),
  };
}
function finish(gl: WebGL2RenderingContext, program: WebGLProgram) {
  if (!gl.getProgramParameter(program, gl.LINK_STATUS))
    throw Error(gl.getAttachedShaders(program)?.map((stage) => gl.getShaderInfoLog(stage)).find(Boolean) || gl.getProgramInfoLog(program)!);
  gl.useProgram(program);
  const loc = (name: string) => gl.getUniformLocation(program, name);
  for (const [index, name] of UNITS.entries()) gl.uniform1i(loc(name), index);
  gl.uniform3f(loc("pad"), pad.x, pad.y, pad.radius);
  return {
    program,
    eye: loc("eye"),
    axes: loc("axes"),
    lens: loc("lens"),
    time: loc("seconds"),
    nearest: loc("nearest"),
    windows: loc("windows"),
    pass: loc("pass"),
    block: loc("block"),
    ring: loc("ring"),
    wind: loc("wind"),
    ir: loc("ir"),
  };
}
type Program = ReturnType<typeof finish>;

/** Something to draw: attributes, and how many vertices or instances they hold. */
interface Batch {
  vao: WebGLVertexArrayObject;
  buffer: WebGLBuffer;
  count: number;
}
interface Layer {
  tile: number;
  loaded: boolean;
}
interface Built {
  block: Block;
  city: Batch | null;
  trees: Batch;
}

// Seamless near-field materials. Bake bright and shaded sides of stubble,
// clods and small stones into a repeating tile, then vary scale in world space.
function fieldDetail() {
  const tile = document.createElement("canvas");
  tile.width = tile.height = 512;
  const c = tile.getContext("2d")!;
  c.fillStyle = "#807f7b";
  c.fillRect(0, 0, 512, 512);
  let j = 0;
  const rand = () => seed(21, j++) / 4294967296;
  for (let i = 0; i < 16000; i++) {
    const x = rand() * 512,
      y = rand() * 512;
    const stone = i < 5800;
    const w = stone ? rand() ** 3 * 4 + 0.9 : 1 + rand() * 10;
    const h = stone ? w * 0.6 : 0.38 + rand() * 0.65;
    const a = rand() * Math.PI,
      pale = rand() > 0.48;
    const color = stone ? (pale ? "#ddd3ba" : "#877668") : pale ? "#dad4a3" : "#788059";
    // Wrap fragments at tile seams.
    const dx = x < 12 ? 512 : x > 500 ? -512 : 0,
      dy = y < 12 ? 512 : y > 500 ? -512 : 0;
    for (let k = 0; k <= (dx ? 1 : 0); k++)
      for (let l = 0; l <= (dy ? 1 : 0); l++) {
        for (let shade = 1; shade >= 0; shade--) {
          c.fillStyle = shade ? "#1c1d1b" : color;
          c.globalAlpha = shade ? 0.53 : 0.85;
          c.beginPath();
          c.ellipse(x + dx * k - h * shade * 0.68, y + dy * l - h * shade * 0.22, w, h, a, 0, Math.PI * 2);
          c.fill();
        }
      }
  }
  return tile;
}

// Grow each crown once into a transparent atlas. Layer branch forks, shadowed leaf
// clumps and sunlit tips, so very low passes still have gaps between branches.
function foliage() {
  const canvas = document.createElement("canvas");
  canvas.width = 1536;
  canvas.height = 512;
  const c = canvas.getContext("2d")!;
  let i = 7;
  const random = () => seed(i++, 17) / 4294967296;
  const line = (x: number, y: number, u: number, v: number, w: number, color: string) => {
    c.beginPath();
    c.moveTo(x, y);
    c.lineTo(u, v);
    c.strokeStyle = color;
    c.lineWidth = w;
    c.stroke();
  };
  for (let t = 0; t < 3; t++) {
    const width = [182, 126, 199][t];
    const hue = [79, 85, 72][t];
    const blobs: [number, number, number][] = [];
    line(256, 512, 249, 160, 10, "#3a3325");
    for (let j = 0; j < 80; j++) {
      const angle = random() * 6.28,
        radius = Math.sqrt(random());
      const x = 256 + width * Math.cos(angle) * radius;
      const y = 191 + 150 * Math.sin(angle) * radius + random() * 26;
      const bend = 255 + (x - 255) * 0.47,
        h = 284 + random() * 122;
      line(254, h, bend, (h + y) * 0.5, random() * 3 + 1, "#3d3728");
      line(bend, (h + y) * 0.5, x, y, 1.4, "#423623");
      blobs.push([x, y, random() * 23 + 22]);
    }
    for (const [x, y, r] of blobs) {
      const value = 18 + random() * 16 + (220 - y) * 0.055;
      for (let j = 0; j < 250; j++) {
        const angle = random() * 6.28,
          size = Math.sqrt(random()) * r;
        const dx = Math.cos(angle) * size,
          dy = Math.sin(angle) * size * 0.82;
        const l = clamp(value - (dy - dx * 0.28) * 0.37 + random() * 18 - 10, 9, 63);
        c.fillStyle = "hsl(" + (hue + random() * 16) + " " + (18 + 34 * random()) + "% " + l + "%)";
        c.beginPath();
        c.ellipse(x + dx, y + dy, random() * 4.4 + 1, random() * 3 + 1, angle, 0, Math.PI * 2);
        c.fill();
      }
    }
    c.translate(512, 0);
  }
  return canvas;
}

// Eight kinds of tuft side by side: short and long grass, grass in seed, feather grass, daisies, poppies,
// cornflowers and stubble. The shader gives the blades the colour of the ground they stand on.
function sprigs() {
  const canvas = document.createElement("canvas");
  canvas.width = 2048;
  canvas.height = 256;
  const c = canvas.getContext("2d")!;
  let i = 3;
  const random = () => seed(i++, 29) / 4294967296;
  /** One tapered blade from the ground. Returns where its tip is. */
  const blade = (tall: number, width: number, spread: number, color: string) => {
    const x = 128 + (random() - 0.5) * 110,
      lean = (random() - 0.5) * spread + (x - 128) * 0.35;
    const [tx, ty] = [clamp(x + lean, 10, 246), 256 - tall],
      [mx, my] = [x + lean * 0.22, 256 - tall * 0.62];
    c.fillStyle = color;
    c.beginPath();
    c.moveTo(x - width / 2, 257);
    c.quadraticCurveTo(mx - width / 2, my, tx, ty);
    c.quadraticCurveTo(mx + width / 2, my, x + width / 2, 257);
    c.fill();
    return [tx, ty];
  };
  const green = () => `hsl(${68 + random() * 26} ${12 + random() * 12}% ${27 + random() * 34}%)`,
    straw = () => `hsl(${42 + random() * 10} ${16 + random() * 14}% ${42 + random() * 24}%)`;
  const dot = (x: number, y: number, rx: number, ry: number, turn: number, color: string) => {
    c.fillStyle = color;
    c.beginPath();
    c.ellipse(x, y, rx, ry, turn, 0, Math.PI * 2);
    c.fill();
  };
  for (let kind = 0; kind < 8; kind++) {
    if (kind < 7) {
      const low = kind === 0 ? 150 : kind === 1 ? 165 : 95;
      for (let j = 0; j < [46, 38, 26, 22, 30, 28, 28][kind]; j++)
        blade(low + random() * (kind < 2 ? 95 : 70), kind === 1 ? 7 : 8, 120, random() < 0.16 ? straw() : green());
    } else for (let j = 0; j < 26; j++) blade(150 + random() * 60, 6.5, 26, straw());
    if (kind === 2)
      for (let j = 0; j < 11; j++) {
        const [x, y] = blade(185 + random() * 40, 3.4, 90, straw());
        for (let k = 0; k < 16; k++) dot(x + (random() - 0.5) * 9, y - 14 + k * 3, 4, 2, 0.8 * (k % 2 ? 1 : -1), straw());
      }
    if (kind === 3)
      for (let j = 0; j < 13; j++) {
        const [x, y] = blade(160 + random() * 40, 3, 70, straw());
        const side = random() < 0.75 ? 1 : -1;
        for (let k = 0; k < 6; k++) {
          c.strokeStyle = `hsl(48 14% ${66 + random() * 14}%)`;
          c.lineWidth = 1.6;
          c.beginPath();
          c.moveTo(x, y);
          c.quadraticCurveTo(x + side * 8, y - 46, clamp(x + side * (34 + random() * 22), 8, 248), y - 34 + random() * 26);
          c.stroke();
        }
      }
    if (kind > 3 && kind < 7)
      for (let j = 0; j < 6; j++) {
        const [x, y] = blade(150 + random() * 78, 3.4, 110, green());
        if (kind === 4) {
          for (let k = 0; k < 11; k++) dot(x + 9 * Math.cos(k * 0.571), y + 6.5 * Math.sin(k * 0.571), 6, 2.6, k * 0.571, "#f8f8f5");
          dot(x, y, 5, 4, 0, "#e9b81d");
        } else if (kind === 5) {
          for (let k = 0; k < 4; k++) dot(x + 7 * Math.cos(k * 1.57), y + 5 * Math.sin(k * 1.57), 10, 8, k * 1.57, k % 2 ? "#e2321f" : "#c9220f");
          dot(x, y + 1, 3.6, 3, 0, "#241616");
        } else {
          for (let k = 0; k < 9; k++) dot(x + 7 * Math.cos(k * 0.7), y + 5.6 * Math.sin(k * 0.7), 6, 2.8, k * 0.7, k % 2 ? "#4364e6" : "#3450cf");
          dot(x, y, 4, 3.4, 0, "#5a2f96");
        }
      }
    c.translate(256, 0);
  }
  return canvas;
}

// A repeating tile of turf from above: thousands of blades over one another.
function turf() {
  const tile = document.createElement("canvas");
  tile.width = tile.height = 512;
  const c = tile.getContext("2d")!;
  c.fillStyle = "#3a3d31";
  c.fillRect(0, 0, 512, 512);
  let i = 5;
  const random = () => seed(i++, 31) / 4294967296;
  c.lineCap = "round";
  for (let j = 0; j < 11000; j++) {
    const x = random() * 512,
      y = random() * 512,
      turn = random() * 6.283,
      long = 9 + random() * 23,
      bend = turn + random() - 0.5;
    c.strokeStyle = `hsl(${66 + random() * 24} ${8 + random() * 14}% ${22 + 0.0033 * j + random() * 22}%)`;
    c.lineWidth = 0.9 + random() * 1.5;
    for (const dx of x < 40 ? [0, 512] : x > 472 ? [0, -512] : [0])
      for (const dy of y < 40 ? [0, 512] : y > 472 ? [0, -512] : [0]) {
        c.beginPath();
        c.moveTo(x + dx, y + dy);
        c.quadraticCurveTo(
          x + dx + 0.6 * long * Math.cos(turn),
          y + dy + 0.6 * long * Math.sin(turn),
          x + dx + long * Math.cos(bend),
          y + dy + long * Math.sin(bend)
        );
        c.stroke();
      }
  }
  return tile;
}

export class FlightScene {
  declare gl: WebGL2RenderingContext;
  declare terrain: Plains;
  declare painter: GroundPainter;
  declare sky: Program;
  declare land: Program;
  declare plants: Program;
  declare grass: Program;
  declare city: Program;
  declare target: target.TargetScene;
  /** The V-BAT's thermal picture. The other drones' is a filter over the page. */
  infrared = false;
  declare tiles: Batch;
  declare bare: WebGLVertexArrayObject;
  /** The tile whose sharp photo each layer holds or waits for. */
  photos: (Layer | null)[] = Array.from({ length: POOL }, () => null);
  /** The layer of each tile's sharp photo, or -1. */
  slots = new Int16Array(TILES * TILES).fill(-1);
  /** What is on the graphics card, by block. */
  built = new Map<number, Built>();
  /** Blocks in sight are still to be built, so the next frame will show more. */
  pending = false;
  /** The first picture waits for its streets. After that they are prepared a few milliseconds at a time. */
  shown = false;
  /** Pixels along each side of a sharp photo. */
  pixels = touch() ? 400 : 800;
  /** The share of the tufts along each side of the grass squares. */
  lush = touch() ? 0.7 : 1;
  constructor({ gl, ...programs }: ReturnType<typeof prepare>, terrain: Plains) {
    this.gl = gl;
    this.terrain = terrain;
    this.sky = finish(gl, programs.sky);
    this.land = finish(gl, programs.land);
    this.city = finish(gl, programs.city);
    this.plants = finish(gl, programs.plants);
    this.grass = finish(gl, programs.grass);
    this.target = new target.TargetScene(gl, { thing: finish(gl, programs.thing), mark: finish(gl, programs.mark), puff: finish(gl, programs.puff), trail: finish(gl, programs.trail) });
    const texture = (
      name: string,
      format: GLenum,
      type: GLenum,
      internal: GLint,
      size: number,
      data: ArrayBufferView | TexImageSource,
      repeat = false
    ) => {
      gl.activeTexture(gl.TEXTURE0 + UNITS.indexOf(name));
      gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
      const dem = type === gl.SHORT;
      for (const p of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T])
        gl.texParameteri(gl.TEXTURE_2D, p, repeat ? gl.REPEAT : gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, dem ? gl.NEAREST : gl.LINEAR_MIPMAP_LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, dem ? gl.NEAREST : gl.LINEAR);
      if (size) gl.texImage2D(gl.TEXTURE_2D, 0, internal, size, size, 0, format, type, data as ArrayBufferView);
      else gl.texImage2D(gl.TEXTURE_2D, 0, internal, format, type, data as TexImageSource);
      if (!dem) gl.generateMipmap(gl.TEXTURE_2D);
    };
    const aniso = gl.getExtension("EXT_texture_filter_anisotropic");
    const sharp = (level: number) => {
      if (aniso) gl.texParameterf(gl.TEXTURE_2D, aniso.TEXTURE_MAX_ANISOTROPY_EXT, level);
    };
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    texture("whole", gl.RGBA, gl.UNSIGNED_BYTE, gl.RGBA, 0, terrain.photo);
    sharp(4);
    photoLayers(gl, UNITS.indexOf("photo"), this.pixels, POOL);
    gl.activeTexture(gl.TEXTURE0 + UNITS.indexOf("slots"));
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    for (const p of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, p, gl.NEAREST);
    this.place();
    const noise = Uint8Array.from({ length: 256 * 256 }, (_, i) => seed(i, 12) & 255);
    texture("grain", gl.RED, gl.UNSIGNED_BYTE, gl.R8, 256, noise, true);
    texture("grid", gl.RED_INTEGER, gl.SHORT, gl.R16I, CELLS + 1, terrain.z);
    // Woodland, crops, water and town, each in a channel of its own. Four bits are plenty. The tiles fill it in.
    gl.activeTexture(gl.TEXTURE0 + UNITS.indexOf("cover"));
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.texStorage2D(gl.TEXTURE_2D, Math.ceil(Math.log2(COVER)), gl.RGBA4, COVER, COVER);
    for (const p of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, p, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    this.lay();
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
    // Phones paint the streets with half as many pixels.
    this.painter = new GroundPainter(terrain, touch() ? 1024 : 2048);
    for (const [i, name] of ["planNear", "planFar"].entries()) {
      texture(name, gl.RGBA, gl.UNSIGNED_BYTE, gl.RGBA, 0, this.painter.canvases[i]);
      sharp(8);
    }
    texture("leaves", gl.RGBA, gl.UNSIGNED_BYTE, gl.RGBA, 0, foliage());
    texture("detail", gl.RGBA, gl.UNSIGNED_BYTE, gl.RGBA, 0, fieldDetail(), true);
    sharp(4);
    texture("turf", gl.RGBA, gl.UNSIGNED_BYTE, gl.RGBA, 0, turf(), true);
    sharp(4);
    texture("sprigs", gl.RGBA, gl.UNSIGNED_BYTE, gl.RGBA, 0, sprigs());

    // Reuse one indexed 40x40 patch for every visible portion of the terrain.
    this.tiles = this.instances(2, []);
    const indices: number[] = [];
    for (let j = 0; j < 40; j++)
      for (let i = 0; i < 40; i++) {
        const a = 41 * j + i;
        indices.push(a, a + 41, a + 1, a + 1, a + 41, a + 42);
      }
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(indices), gl.STATIC_DRAW);
    // The sky and the grass have no attributes at all.
    this.bare = gl.createVertexArray();
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    gl.depthFunc(gl.LEQUAL);
  }
  instances(stride: number, data: number[]): Batch {
    const gl = this.gl,
      vao = gl.createVertexArray(),
      buffer = gl.createBuffer();
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), gl.STATIC_DRAW);
    for (let slot = 0; slot * 4 < stride; slot++) {
      gl.enableVertexAttribArray(slot);
      gl.vertexAttribPointer(slot, Math.min(4, stride - slot * 4), gl.FLOAT, false, stride * 4, slot * 16);
      gl.vertexAttribDivisor(slot, 1);
    }
    return { vao, buffer, count: data.length / stride };
  }
  /** Send one block's buildings and trees to the graphics card. */
  build(col: number, row: number): Built {
    const { gl, terrain } = this,
      block = terrain.block(col, row)!;
    const mesh = terrain.mesh(block);
    let city: Batch | null = null;
    if (mesh) {
      const vao = gl.createVertexArray(),
        buffer = gl.createBuffer();
      gl.bindVertexArray(vao);
      gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
      gl.bufferData(gl.ARRAY_BUFFER, mesh.data, gl.STATIC_DRAW);
      // The vertex layout of beam-model.ts.
      for (const [slot, size, type, offset] of [
        [0, 2, gl.UNSIGNED_SHORT, 0],
        [1, 3, gl.SHORT, 4],
        [2, 2, gl.UNSIGNED_SHORT, 10],
        [3, 2, gl.UNSIGNED_BYTE, 14],
      ]) {
        gl.enableVertexAttribArray(slot);
        gl.vertexAttribPointer(slot, size, type, false, STRIDE, offset);
      }
      city = { vao, buffer, count: mesh.count };
    }
    const trees: number[] = [],
      cells = BLOCK / 10;
    for (let j = row * cells; j < (row + 1) * cells; j++)
      for (let i = col * cells; i < (col + 1) * cells; i++) {
        const tree = terrain.object(i, j);
        if (tree) trees.push(tree.x, tree.y, tree.z, tree.height, tree.r);
      }
    return { block, city, trees: this.instances(5, trees) };
  }
  /** Put the heights and the land cover of the tiles that have arrived on the graphics card. */
  lay() {
    const { gl, terrain } = this,
      tiles = terrain.fresh.splice(0);
    if (!tiles.length) return;
    const n = CELLS / TILES,
      m = COVER / TILES,
      channel: Record<number, number> = { 10: 0xf000, 40: 0x0f00, 80: 0x00f0, 12: 0x000f, 50: 0x000f, 60: 0x000f };
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    for (const tile of tiles) {
      const [row, col] = [Math.floor(tile / TILES), tile % TILES];
      const cut = <T extends Int16Array | Uint8Array>(from: T, side: number, x: number, y: number, size: number) => {
        const rows = from.slice(0, size * size) as T;
        for (let j = 0; j < size; j++) rows.set(from.subarray((y + j) * side + x, (y + j) * side + x + size), j * size);
        return rows;
      };
      gl.activeTexture(gl.TEXTURE0 + UNITS.indexOf("grid"));
      gl.texSubImage2D(gl.TEXTURE_2D, 0, col * n, row * n, n + 1, n + 1, gl.RED_INTEGER, gl.SHORT, cut(terrain.z, CELLS + 1, col * n, row * n, n + 1));
      const kinds = Uint16Array.from(cut(terrain.cover, COVER, col * m, row * m, m), (kind) => channel[kind] ?? 0);
      gl.activeTexture(gl.TEXTURE0 + UNITS.indexOf("cover"));
      gl.texSubImage2D(gl.TEXTURE_2D, 0, col * m, row * m, m, m, gl.RGBA, gl.UNSIGNED_SHORT_4_4_4_4, kinds);
    }
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
  }
  /** Tell the shaders which sharp photos have arrived. */
  place() {
    const { gl } = this;
    gl.activeTexture(gl.TEXTURE0 + UNITS.indexOf("slots"));
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.R16I, TILES, TILES, 0, gl.RED_INTEGER, gl.SHORT, this.slots);
  }
  /** Ask for the buildings and sharp photos round the camera, the nearest first and what lies ahead before what lies
   *  behind. A photo takes the place of one the camera has left. */
  bring(f: Flight, forward: Vec3) {
    const { terrain, photos } = this,
      eye: Vec3 = [f.x, f.y, f.z];
    const near: { tile: number; turn: number; x: number; y: number }[] = [];
    for (let tile = 0; tile < TILES * TILES; tile++) {
      const [x, y] = [((tile % TILES) + 0.5) * TILE - HALF, HALF - (Math.floor(tile / TILES) + 0.5) * TILE];
      const [dx, dy] = [x - f.x, y - f.y].map((v) => Math.max(0, Math.abs(v) - TILE / 2));
      if (Math.hypot(dx, dy) < CITY) near.push({ tile, turn: apart({ eye, forward }, { x, y, z: f.z, reach: 0.7 * TILE }), x, y });
    }
    near.sort((a, b) => a.turn - b.turn);
    const wanted = new Set(near.slice(0, POOL).map(({ tile }) => tile));
    for (const { tile, x, y } of near) {
      terrain.built(x, y, 0);
      if (!wanted.has(tile) || photos.some((layer) => layer?.tile === tile)) continue;
      const free = photos.findIndex((layer) => !layer || (layer.loaded && !wanted.has(layer.tile)));
      if (free >= 0) terrain.bring("photo " + tile, () => this.photo(tile, free));
    }
  }
  async photo(tile: number, layer: number) {
    const old = this.photos[layer];
    if (old) {
      this.slots[old.tile] = -1;
      this.place();
    }
    const next: Layer = (this.photos[layer] = { tile, loaded: false });
    try {
      const response = await fetch(photoFile(tile));
      if (!response.ok) throw Error("Could not load a ground photo.");
      const size = this.pixels;
      putPhoto(this.gl, UNITS.indexOf("photo"), layer, await createImageBitmap(await response.blob(), { resizeWidth: size, resizeHeight: size, resizeQuality: "high" }));
    } catch (error) {
      this.photos[layer] = null; // the photo of the whole map stays in its place
      throw error;
    }
    this.slots[tile] = layer;
    this.place();
    next.loaded = true;
  }
  /** Build what is missing round the camera, the nearest first and what lies ahead before what lies behind, and free what
   *  it has left. Returns the blocks in reach, the nearest first. */
  stream(f: Flight, forward: Vec3) {
    const side = WIDTH / BLOCK,
      begun = performance.now(),
      eye: Vec3 = [f.x, f.y, f.z];
    const near: { away: number; turn: number; col: number; row: number }[] = [];
    for (let row = 0; row < side; row++)
      for (let col = 0; col < side; col++) {
        const [x, y] = [(col + 0.5) * BLOCK - HALF, HALF - (row + 0.5) * BLOCK],
          away = Math.hypot(x - f.x, y - f.y);
        if (away < CITY) near.push({ away, turn: away < AT_ONCE ? 0 : apart({ eye, forward }, { x, y, z: f.z, reach: 0 }), col, row });
        else if (away > GONE) this.leave(this.terrain.key(col, row));
      }
    near.sort((a, b) => a.turn - b.turn);
    this.pending = false;
    const ready: [away: number, built: Built][] = [];
    for (const { away, col, row } of near) {
      const key = this.terrain.key(col, row);
      let built = this.built.get(key);
      if (!built && !this.terrain.here(col, row)) continue; // still on its way
      if (!built && (away < AT_ONCE || performance.now() - begun < 5)) this.built.set(key, (built = this.build(col, row)));
      if (built) ready.push([away, built]);
      else this.pending = true;
    }
    return ready.sort((a, b) => a[0] - b[0]);
  }
  leave(key: number) {
    const built = this.built.get(key);
    if (!built) return;
    for (const batch of [built.city, built.trees]) {
      if (!batch) continue;
      this.gl.deleteVertexArray(batch.vao);
      this.gl.deleteBuffer(batch.buffer);
    }
    this.built.delete(key);
    this.terrain.blocks.delete(key);
  }
  draw(f: Flight<Plains>, { pitch, roll, yaw, zoom = 1 }: CameraPose) {
    const { gl, painter } = this;
    this.lay();
    const w = gl.canvas.width,
      h = gl.canvas.height;
    const aspect = w / h,
      lens = Math.max(0.9, 1.36 / aspect) * f.drone.lens * zoom;
    const c = Math.cos(yaw),
      s = Math.sin(yaw);
    const ct = Math.cos(pitch),
      st = Math.sin(pitch),
      cr = Math.cos(roll),
      sr = Math.sin(roll);
    const axes = [
      c * cr + s * st * sr,
      -s * cr + c * st * sr,
      -ct * sr,
      c * sr - s * st * cr,
      -s * sr - c * st * cr,
      ct * cr,
      s * ct,
      c * ct,
      st,
    ];
    const above = Math.max(0, f.z - this.terrain.ground(f.x, f.y));
    // Paint the streets round the ground in the lower half of the picture, not round the drone.
    const slope = 0.6 / (lens * aspect) - Math.tan(pitch);
    let late = false;
    for (const [level, size] of WINDOWS.entries()) {
      const reach = Math.min(slope > 0 ? above / slope : Infinity, Math.max(0.3 * size * lens, 3 * above), 9000);
      const [x, y] = [f.x + s * reach, f.y + c * reach].map((v) => clamp(v, -HALF, HALF));
      const painted = painter.update(level, x, y, this.shown ? performance.now() + 3 : Infinity);
      late ||= painter.waiting;
      if (!painted) continue;
      gl.activeTexture(gl.TEXTURE0 + UNITS.indexOf("planNear") + level);
      gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, gl.RGBA, gl.UNSIGNED_BYTE, painter.canvases[level]);
      gl.generateMipmap(gl.TEXTURE_2D);
    }
    this.shown = true;
    // From high up nothing is close, so a far near plane keeps the depth of roofs and ground apart.
    const nearest = clamp(0.008 * above, 0.06, 15);
    const use = (program: { program: WebGLProgram }) => {
      const p = program as Program;
      gl.useProgram(p.program);
      gl.uniform3f(p.eye, f.x, f.y, f.z);
      gl.uniformMatrix3fv(p.axes, false, axes);
      gl.uniform2f(p.lens, lens, lens * aspect);
      gl.uniform1f(p.time, f.time);
      gl.uniform1f(p.nearest, nearest);
      gl.uniform1f(p.ir, Number(this.infrared));
      gl.uniform3fv(p.windows, WINDOWS.flatMap((size, i) => [...painter.middles[i], size]));
    };
    /** Whether a square round a point, reaching `radius` metres, may be in the picture. */
    const seen = (x: number, y: number, z: number, radius: number) => {
      [x, y, z] = [x - f.x, y - f.y, z - f.z];
      const d = x * axes[6] + y * axes[7] + z * axes[8];
      return d > -radius && Math.abs(x * axes[0] + y * axes[1] + z * axes[2]) < d / lens + 1.55 * radius;
    };
    // Blocks reach a little over their own edges.
    const forward: Vec3 = [axes[6], axes[7], axes[8]];
    this.bring(f, forward);
    const blocks = this.stream(f, forward).filter(([, { block }]) => seen(block.x, block.y, 100, 760));
    this.pending ||= late;
    const woods = blocks.filter(([away]) => away < WOODS + 760);
    gl.viewport(0, 0, w, h);
    gl.clear(gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST);
    // What stands in front comes first, so that the costly ground is worked out only where it shows.
    use(this.city);
    for (const [, { block, city }] of blocks) {
      if (!city) continue;
      gl.uniform2f(this.city.block, block.x, block.y);
      gl.bindVertexArray(city.vao);
      gl.drawArrays(gl.TRIANGLES, 0, city.count);
    }
    if (f.strike) this.target.solid(f, use);
    use(this.plants);
    gl.uniform1i(this.plants.pass, 1);
    for (const [away, { trees }] of woods) {
      gl.bindVertexArray(trees.vao);
      // Far crowns have two layers of leaves instead of four.
      gl.drawArraysInstanced(gl.TRIANGLES, 0, away > 1500 ? 12 : 24, trees.count);
    }
    use(this.land);
    const patches: number[] = [];
    for (let j = 0; j < CELLS; j += 40)
      for (let i = 0; i < CELLS; i += 40) {
        const x = (i + 20) * STEP - HALF,
          y = HALF - (j + 20) * STEP;
        if (Math.hypot(x - f.x, y - f.y) < 12000 && seen(x, y, 125, 900)) patches.push(i, j);
      }
    gl.bindVertexArray(this.tiles.vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.tiles.buffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(patches), gl.DYNAMIC_DRAW);
    gl.drawElementsInstanced(gl.TRIANGLES, 40 * 40 * 6, gl.UNSIGNED_SHORT, 0, patches.length / 2);
    use(this.sky);
    gl.bindVertexArray(this.bare);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    use(this.plants);
    gl.uniform1i(this.plants.pass, 0);
    gl.enable(gl.BLEND);
    gl.depthMask(false);
    for (const [away, { trees }] of woods) {
      if (away > 1500 + 760) break;
      gl.bindVertexArray(trees.vao);
      gl.drawArraysInstanced(gl.TRIANGLES, 0, 6, trees.count);
    }
    if (f.strike) this.target.sheer(f, use);
    gl.depthMask(true);
    gl.disable(gl.BLEND);
    use(this.grass);
    gl.uniform1f(this.grass.wind, f.wind);
    gl.bindVertexArray(this.bare);
    gl.enable(gl.SAMPLE_ALPHA_TO_COVERAGE);
    for (const [step, tufts, width, height] of RINGS) {
      if (above > (step * tufts) / 2) continue;
      const side = Math.round(tufts * this.lush);
      gl.uniform4f(this.grass.ring, step / this.lush, side, width, height);
      gl.drawArraysInstanced(gl.TRIANGLES, 0, 12, side * side);
    }
    gl.disable(gl.SAMPLE_ALPHA_TO_COVERAGE);
    return { focal: (lens * (gl.canvas as HTMLCanvasElement).clientWidth) / 2, axes };
  }
}
