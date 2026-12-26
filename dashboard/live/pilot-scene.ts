import { BeamCamera } from "./beam-effects.ts";
import type { Filmed } from "./beam-effects.ts";
import { STRIDE, apart, sunAt, sunMatrix } from "./beam-model.ts";
import type { Vec3 } from "./beam-model.ts";
import type { Heat, Program } from "./beam-scene.ts";
import { shadowMap, skyFragment, skyVertex, surfaces } from "./lighting.ts";
import type { ShadowMap } from "./lighting.ts";
import { GroundPainter, WINDOWS } from "./pilot-ground.ts";
import { photoLayers, putPhoto } from "./photo-layers.ts";
import { BLOCK, CELLS, COVER, HALF, STEP, TILE, TILES, WIDTH, clamp, inView, pad, photoFile, seed, touch } from "./pilot-model.ts";
import type { Block, CameraPose, Flight, Plains } from "./pilot-model.ts";
import { target as lookedAt } from "./pilot-hud.ts";
import * as shader from "./pilot-shaders.ts";
import * as target from "./pilot-target.ts";
import { Explosion, blastShaders, burst, shining } from "./explosion.ts";
import type { Blast } from "./explosion.ts";

// The texture unit of each sampler. The camera takes the three after these.
const UNITS = ["photo", "grain", "grid", "cover", "planNear", "planFar", "leaves", "litter", "turf", "sprigs", "whole", "slots", "shadow", "shadowClose", "skyMap", "groundMap"];
/** Metres within which buildings and trees are drawn. The haze has taken what is further away. */
const CITY = 7500,
  /** Blocks this far away are freed again. The gap keeps those at the edge from coming and going. */
  GONE = 9000,
  WOODS = 2450;
/** The wide shadow map covers this many metres each way round what the camera looks at, and the sharp one at most so many. */
const SHADED = 2400,
  SHARP = 900;
/** How many sharp photos the graphics card holds. They reach about as far as the haze lets one see. */
const POOL = 49;
const still = matchMedia("(prefers-reduced-motion: reduce)");
/** Blocks this near are built before the next frame is shown. The others follow a few milliseconds at a time. */
const AT_ONCE = 1100;
// Grass grows in three squares round the camera: metres per tuft, tufts per side, and a tuft's width and height.
const RINGS = [
  [0.15, 180, 0.36, 0.34],
  [0.33, 270, 0.62, 0.46],
  [0.86, 340, 1.5, 0.52],
];

function link(gl: WebGL2RenderingContext, vertex: string, fragment: string) {
  const program = gl.createProgram();
  for (const [type, text] of [
    [gl.VERTEX_SHADER, vertex],
    [gl.FRAGMENT_SHADER, fragment],
  ] as const) {
    const stage = gl.createShader(type)!;
    gl.shaderSource(stage, shader.common + (type === gl.FRAGMENT_SHADER ? (text.includes("//LEAFY") ? "#define LEAFY\n" : "") + shader.surface : "") + text);
    gl.compileShader(stage);
    gl.attachShader(program, stage);
    gl.deleteShader(stage);
  }
  gl.linkProgram(program);
  return program;
}
const boom = blastShaders("vec3 shown(vec3 rgb,vec3 at) { return ir>.5 ? rgb : air(rgb,at); }\n");
/** What burns, and since when: the launcher that was hit, and the drone that crashed. */
function blasts(f: Flight<Plains>) {
  const all: Blast[] = [],
    { strike, wreck } = f;
  if (strike && strike.left(f) <= 0) all.push({ at: [strike.x, strike.y, f.terrain.ground(strike.x, strike.y)], size: 1, since: -strike.left(f) });
  if (wreck?.burns) all.push({ at: wreck.at, size: burst(f.drone.span ?? 0.5), since: wreck.since });
  return all;
}
/** Start on the shaders. The graphics driver works on them side by side while the map is still loading. */
export function prepare(canvas: HTMLCanvasElement) {
  const gl = canvas.getContext("webgl2", {
    alpha: false,
    antialias: false, // the camera smooths its own picture
    powerPreference: "high-performance",
  });
  if (!gl) throw Error("WebGL 2 is unavailable. Enable graphics acceleration in Chrome and reload.");
  return {
    gl,
    sky: link(gl, skyVertex, skyFragment),
    land: link(gl, shader.landVertex, shader.landFragment),
    city: link(gl, shader.cityVertex, shader.cityFragment),
    plants: link(gl, shader.plantVertex, shader.plantFragment),
    grass: link(gl, shader.grassVertex, shader.grassFragment),
    thing: link(gl, target.thingVertex, target.thingFragment),
    mark: link(gl, target.markVertex, target.markFragment),
    fire: link(gl, ...boom.fire),
    spark: link(gl, ...boom.spark),
    trail: link(gl, target.trailVertex, target.trailFragment),
  };
}
function finish(gl: WebGL2RenderingContext, program: WebGLProgram): Program {
  if (!gl.getProgramParameter(program, gl.LINK_STATUS))
    throw Error(gl.getAttachedShaders(program)?.map((stage) => gl.getShaderInfoLog(stage)).find(Boolean) || gl.getProgramInfoLog(program)!);
  gl.useProgram(program);
  const cache = new Map<string, WebGLUniformLocation | null>();
  const at = (name: string) => {
    if (!cache.has(name)) cache.set(name, gl.getUniformLocation(program, name));
    return cache.get(name)!;
  };
  for (const [index, name] of UNITS.entries()) gl.uniform1i(at(name), index);
  gl.uniform3f(at("pad"), pad.x, pad.y, pad.radius);
  return { program, at };
}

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
  const fine = touch() ? 1 : 2;
  canvas.width = 2048 * fine;
  canvas.height = 256 * fine;
  const c = canvas.getContext("2d")!;
  c.scale(fine, fine);
  let i = 3;
  const random = () => seed(i++, 29) / 4294967296;
  /** One tapered blade from the ground. Returns where its tip is. */
  const blade = (tall: number, width: number, spread: number, color: string) => {
    const x = 128 + (random() - 0.5) * 110,
      lean = (random() - 0.5) * spread + (x - 128) * 0.35;
    const [tx, ty] = [clamp(x + lean, 10, 246), 256 - tall],
      [mx, my] = [x + lean * 0.22, 256 - tall * 0.62];
    // Folded along its middle: one half catches the light and the other does not. The foot stands in the shade of the rest.
    const shade = c.createLinearGradient(0, 256, 0, ty);
    shade.addColorStop(0, "rgb(0 0 0 / .55)");
    shade.addColorStop(0.55, "rgb(0 0 0 / .12)");
    shade.addColorStop(1, "rgb(255 255 235 / .16)");
    for (const [side, dim] of [[-1, 0], [1, 0.3]]) {
      c.beginPath();
      c.moveTo(x + (side * width) / 2, 257);
      c.quadraticCurveTo(mx + (side * width) / 2, my, tx, ty);
      c.quadraticCurveTo(mx, my, x, 257);
      for (const fill of [color, shade, `rgb(0 0 0 / ${dim})`]) {
        c.fillStyle = fill;
        c.fill();
      }
    }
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
      for (let j = 0; j < [64, 54, 38, 32, 42, 40, 40][kind]; j++)
        blade(low * (0.7 + 0.3 * random()) + random() * (kind < 2 ? 95 : 70), 4.5 + random() * 3, 120, random() < 0.16 ? straw() : green());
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

export class FlightScene implements Filmed {
  declare gl: WebGL2RenderingContext;
  declare terrain: Plains;
  declare painter: GroundPainter;
  declare sky: Program;
  declare land: Program;
  declare plants: Program;
  declare grass: Program;
  declare city: Program;
  declare target: target.TargetScene;
  declare explosion: Explosion;
  /** What the camera does to the picture: glow, reflections in water, blur in motion. Without it one still gets the plain picture. */
  declare camera?: BeamCamera;
  declare shadows: ShadowMap[];
  /** The squares the two shadow maps show, and what stood there when they were drawn. */
  shaded = [0, 1].map(() => ({ x: 0, y: 0, half: 0, at: 0, state: "", view: new Float32Array(16) }));
  sun: Vec3 = [0, 0, 1];
  small = touch();
  lens = new Float32Array(4);
  waveTime = 0;
  heat: Heat[] = [];
  /** The photographed sky and ground, once they are here. */
  hdr = false;
  detail = false;
  /** Counts the blocks that have been built. */
  changes = 0;
  /** When the last picture was drawn. */
  drawn = 0;
  /** The V-BAT's thermal picture. The other drones' is a filter over the page. */
  infrared = false;
  declare tiles: Batch;
  /** Where the triangles of a patch of ground start in its index buffer, by how coarse they are, and how many corners they have. */
  declare coarse: { first: number; count: number }[];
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
    const [sky, land, city, plants, grass, thing, mark, fire, spark, trail] = (["sky", "land", "city", "plants", "grass", "thing", "mark", "fire", "spark", "trail"] as const).map((name) => finish(gl, programs[name]));
    Object.assign(this, { sky, land, city, plants, grass });
    this.target = new target.TargetScene(gl, { thing, mark, trail });
    this.explosion = new Explosion(gl, { fire, spark });
    this.setHour(16);
    this.shadows = ["shadow", "shadowClose"].map((name) => shadowMap(gl, UNITS.indexOf(name), this.small ? 2048 : 4096));
    try {
      this.camera = new BeamCamera(this);
    } catch (error) {
      console.warn("Drawing without camera effects", error);
    }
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
    texture("litter", gl.RGBA, gl.UNSIGNED_BYTE, gl.RGBA, 0, fieldDetail(), true);
    sharp(4);
    texture("turf", gl.RGBA, gl.UNSIGNED_BYTE, gl.RGBA, 0, turf(), true);
    sharp(4);
    texture("sprigs", gl.RGBA, gl.UNSIGNED_BYTE, gl.RGBA, 0, sprigs());

    // Reuse one indexed 40x40 patch for every visible portion of the terrain, and three coarser ones further away.
    this.tiles = this.instances(2, []);
    const indices: number[] = [];
    this.coarse = [1, 2, 4, 8].map((step) => {
      const first = indices.length,
        down = 41 * step;
      for (let j = 0; j < 40; j += step)
        for (let i = 0; i < 40; i += step) {
          const a = 41 * j + i;
          indices.push(a, a + down, a + step, a + step, a + down, a + down + step);
        }
      return { first, count: indices.length - first };
    });
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(indices), gl.STATIC_DRAW);
    // The sky and the grass have no attributes at all.
    this.bare = gl.createVertexArray();
    gl.depthFunc(gl.LEQUAL);
  }
  compile = (vertex: string, fragment: string) => finish(this.gl, link(this.gl, vertex, fragment));
  /** Put the sun where it stands over Kramatorsk at an hour of a day in late May or July. */
  setHour(hour: number) {
    this.sun = sunAt(hour, 48.7, 20);
  }
  /** Fetch the photographed sky and ground. `arrived` is called as each can be seen. */
  dress(arrived: () => void) {
    return surfaces(this.gl, { hdr: UNITS.indexOf("skyMap"), detail: UNITS.indexOf("groundMap") }, (name) => {
      this[name] = true;
      arrived();
    });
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
    this.changes++;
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
    this.lens.set([lens, lens * aspect, 1.000009, -2 * clamp(0.008 * above, 0.06, 15)]);
    this.waveTime = f.time;
    // The last one lights what is round it.
    const burning = blasts(f),
      last = burning.at(-1),
      blast = last ? [last.at[0], last.at[1], last.at[2] + 6 * last.size, shining(last.since) * last.size] : [0, 0, 0, 0];
    this.heat = burning.map(({ at: [x, y, z], size }) => ({ from: [x, y, z + 2 * size], to: [x + 4 * size, y + 2 * size, z + 30 * size], wide: 3 * size, power: 0.3 }));
    // A long lens brings trees that are far away as near as those round the camera.
    const closer = Math.max(1, 0.72 * lens),
      woods = Math.min(WOODS * closer, CITY - 800);
    const use = (casting: number) => ({ program, at }: Program) => {
      gl.useProgram(program);
      gl.uniform3f(at("eye"), f.x, f.y, f.z);
      gl.uniformMatrix3fv(at("axes"), false, axes);
      gl.uniform4fv(at("lens"), this.lens);
      gl.uniform3fv(at("sun"), this.sun);
      gl.uniformMatrix4fv(at("sunView"), false, this.shaded[0].view);
      gl.uniformMatrix4fv(at("sunClose"), false, this.shaded[1].view);
      gl.uniform1i(at("casting"), casting);
      gl.uniform4fv(at("blast"), blast);
      gl.uniform1i(at("hdr"), Number(this.hdr));
      gl.uniform1i(at("detail"), Number(this.detail));
      gl.uniform1f(at("seconds"), f.time);
      gl.uniform1f(at("ir"), Number(this.infrared));
      gl.uniform1f(at("woods"), woods);
      gl.uniform3fv(at("windows"), WINDOWS.flatMap((size, i) => [...painter.middles[i], size]));
    };
    /** Whether a square round a point, reaching `radius` metres, may be in the picture. */
    const seen = (x: number, y: number, z: number, radius: number) => {
      [x, y, z] = [x - f.x, y - f.y, z - f.z];
      const d = x * axes[6] + y * axes[7] + z * axes[8];
      return d > -radius && Math.abs(x * axes[0] + y * axes[1] + z * axes[2]) < d / lens + 1.55 * radius;
    };
    const forward: Vec3 = [axes[6], axes[7], axes[8]];
    this.bring(f, forward);
    const ready = this.stream(f, forward);
    this.pending ||= late;
    /** What stands on the ground, in the picture or in a shadow map. */
    const solids = (casting: number, blocks: typeof ready) => {
      const { city, plants } = this,
        put = use(casting);
      put(city);
      for (const [, { block, city: houses }] of blocks) {
        if (!houses) continue;
        gl.uniform2f(city.at("block"), block.x, block.y);
        gl.bindVertexArray(houses.vao);
        gl.drawArrays(gl.TRIANGLES, 0, houses.count);
      }
      if (f.strike) this.target.solid(f, put);
      put(plants);
      for (const [away, { trees }] of blocks) {
        if (away > woods + 760) break;
        gl.bindVertexArray(trees.vao);
        // Far crowns have two layers of leaves instead of four, and one is enough to cast a shadow.
        gl.drawArraysInstanced(gl.TRIANGLES, 0, casting ? 6 : away > 1500 * closer ? 12 : 24, trees.count);
      }
    };
    gl.enable(gl.DEPTH_TEST);
    gl.disable(gl.BLEND);
    // The shadows are sharpest round what the camera looks at, or a little way ahead where it looks at the horizon.
    const look = lookedAt(f, axes),
      reach = Math.min(look?.range ?? Infinity, (150 + 6 * above) * closer),
      ahead = lens > 3 ? 1 : 0.6,
      middle = [f.x + axes[6] * reach * ahead, f.y + axes[7] * reach * ahead];
    this.shade(f, middle, clamp(Math.max((1.3 * reach) / lens, lens > 3 ? 0 : 0.65 * reach), 70, SHARP), (casting, half) =>
      solids(casting, ready.filter(([, { block }]) => Math.max(Math.abs(block.x - middle[0]), Math.abs(block.y - middle[1])) < half + BLOCK * 0.75))
    );
    const film = (frame: WebGLFramebuffer | null) => {
      gl.bindFramebuffer(gl.FRAMEBUFFER, frame);
      gl.viewport(0, 0, w, h);
      gl.clearColor(0.035, 0.035, 0.035, 1); // the sky is cold in the thermal picture
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.DEPTH_TEST);
      gl.disable(gl.BLEND);
      // What stands in front comes first, so that the costly ground is worked out only where it shows. Blocks reach a little over
      // their own edges.
      solids(0, ready.filter(([, { block }]) => seen(block.x, block.y, 100, 760)));
      const put = use(0);
      const { grass } = this;
      put(grass);
      gl.bindVertexArray(this.bare);
      gl.uniform1f(grass.at("wind"), f.wind);
      // The camera takes alpha for what a surface is made of, so what one sees through leaves it alone.
      gl.colorMask(true, true, true, false);
      gl.enable(gl.SAMPLE_ALPHA_TO_COVERAGE);
      for (const [spacing, tufts, width, height] of RINGS) {
        // Under the camera, or from high up where a long lens looks.
        const step = spacing / this.lush,
          reach = (spacing * tufts) / 2,
          far = above > reach;
        if (far && (!look || lens < 6 || look.range / lens > 0.9 * reach)) continue;
        const [x, y] = far ? [look!.x, look!.y] : [f.x, f.y],
          [west, east, south, north] = far ? [-reach, reach, -reach, reach] : inView(axes, lens, lens * aspect).map((v) => v * reach),
          [left, low] = [Math.floor((x + west) / step) - 1, Math.floor((y + south) / step) - 1],
          across = Math.ceil((x + east) / step) + 1 - left;
        gl.uniform2f(grass.at("centre"), x, y);
        gl.uniform3i(grass.at("field"), left, low, across);
        gl.uniform4f(grass.at("ring"), step, reach, width, height);
        gl.drawArraysInstanced(gl.TRIANGLES, 0, 12, across * (Math.ceil((y + north) / step) + 1 - low));
      }
      gl.disable(gl.SAMPLE_ALPHA_TO_COVERAGE);
      gl.colorMask(true, true, true, true);
      put(this.land);
      // Ground far away would otherwise be cut into triangles smaller than a pixel, and each of them costs as much as one.
      const patches: number[][] = [[], [], [], []];
      for (let j = 0; j < CELLS; j += 40)
        for (let i = 0; i < CELLS; i += 40) {
          const x = (i + 20) * STEP - HALF,
            y = HALF - (j + 20) * STEP;
          const away = Math.hypot(x - f.x, y - f.y);
          if (away < 12000 && seen(x, y, 125, 900)) patches[clamp(Math.ceil(Math.log2(away / closer / 1800)), 0, 3)].push(i, j);
        }
      gl.bindVertexArray(this.tiles.vao);
      gl.bindBuffer(gl.ARRAY_BUFFER, this.tiles.buffer);
      for (const [i, { first, count }] of this.coarse.entries()) {
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(patches[i]), gl.DYNAMIC_DRAW);
        gl.drawElementsInstanced(gl.TRIANGLES, count, gl.UNSIGNED_SHORT, 2 * first, patches[i].length / 2);
      }
      gl.bindVertexArray(this.bare);
      if (!this.infrared) {
        put(this.sky);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
      }
      gl.enable(gl.BLEND);
      gl.depthMask(false);
      if (f.strike) this.target.sheer(f, put);
      if (f.wreck?.burns && f.terrain.land(f.wreck.at[0], f.wreck.at[1]) !== 80) this.target.scorch(f.wreck.at, [19 * last!.size, 0, 0.92, 1], put);
      gl.depthMask(true);
      gl.disable(gl.BLEND);
      for (const one of burning) this.explosion.draw(one, put, [f.windX, f.windY]);
    };
    const now = performance.now(),
      dt = (now - this.drawn) / 1000;
    this.drawn = now;
    if (this.camera)
      try {
        const [right, up] = [axes.slice(0, 3), axes.slice(3, 6)] as Vec3[],
          eye: Vec3 = [f.x, f.y, f.z];
        gl.bindVertexArray(this.bare);
        this.camera.draw({ eye, right, up, forward, lens: [lens, lens * aspect], aircraft: eye }, dt < 0.2 && !still.matches ? dt : 0, film);
      } catch (error) {
        console.warn("Drawing without camera effects", error);
        this.camera = undefined;
      }
    if (!this.camera) film(null);
    return { focal: (lens * (gl.canvas as HTMLCanvasElement).clientWidth) / 2, axes };
  }
  /** Draw the shadow maps again where the view has moved on, the sun has, or something new stands there. */
  shade(f: Flight<Plains>, middle: number[], close: number, cast: (casting: number, half: number) => void) {
    if (this.sun[2] < -0.03) return; // nothing is lit by the sun
    const now = performance.now(),
      z = f.terrain.ground(middle[0], middle[1]),
      hit = f.strike && [f.strike.x, f.strike.left(f) <= 0].join();
    this.shadows.forEach((map, i) => {
      const old = this.shaded[i],
        half = i ? close : SHADED,
        state = [this.changes, this.sun, hit].join();
      const moved = Math.hypot(middle[0] - old.x, middle[1] - old.y) > 0.22 * old.half || Math.abs(half / old.half - 1) > 0.25;
      if (!moved && (state === old.state || now - old.at < 400)) {
        this.pending ||= state !== old.state;
        return;
      }
      Object.assign(old, { x: middle[0], y: middle[1], half, at: now, state, view: sunMatrix(this.sun, z - 90, z + 150, middle, half, half + 300) });
      map.cast(() => cast(i + 1, half));
    });
  }
}
