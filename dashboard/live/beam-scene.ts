// KestrelBeam's WebGL 2 renderer: aerial photos on USGS terrain, lidar-height buildings, bridges,
// trees and street lights, with the wider Mission Bay field map around the square.
import { FieldSite } from "./geography.ts";
import { SIZE, STRIDE, cityMesh, cross, sunAt, sunMatrix, unpack } from "./beam-model.ts";
import type { City, CityMeta, Vec3 } from "./beam-model.ts";
import * as shader from "./beam-shaders.ts";

const TILES = 4;
const WIDE_CELLS = 256;

export interface View {
  /** The point the camera circles, in metres. */
  target: Vec3;
  yaw: number;
  pitch: number;
  distance: number;
}

type Program = { program: WebGLProgram; at: (name: string) => WebGLUniformLocation | null };

async function get(url: string) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Could not load ${url.split("/").pop()} (${response.status})`);
  return response;
}
const picture = async (url: string, size?: number) =>
  createImageBitmap(await (await get(url)).blob(), size ? { resizeWidth: size, resizeHeight: size, resizeQuality: "high" } : {});

/** Six-sided crown (z 0 to 1) and three-sided trunk (z below 0) shared by every tree. */
function treeShape() {
  const rings = [[0, 0.12], [0.86, 0.02], [1, 0.42], [0.55, 0.86], [0, 1]];
  const points: number[] = [];
  const at = (r: number[], k: number) => [r[0] * Math.cos((k * Math.PI) / 3), r[0] * Math.sin((k * Math.PI) / 3), r[1]];
  for (let j = 0; j + 1 < rings.length; j++)
    for (let k = 0; k < 6; k++) {
      const [a, b, c, d] = [at(rings[j], k), at(rings[j], k + 1), at(rings[j + 1], k + 1), at(rings[j + 1], k)];
      // The first and last rings are single points.
      if (j) points.push(...a, ...b, ...c);
      if (j < rings.length - 2) points.push(...a, ...c, ...d);
    }
  for (let k = 0; k < 3; k++) {
    const [p, q] = [k, k + 1].map((i) => [Math.cos((i * 2 * Math.PI) / 3), Math.sin((i * 2 * Math.PI) / 3)]);
    points.push(...p, -1, ...q, -1, ...q, -0.5, ...p, -1, ...q, -0.5, ...p, -0.5);
  }
  return new Float32Array(points);
}

export class BeamScene {
  declare gl: WebGL2RenderingContext;
  declare site: FieldSite;
  declare around: number[];
  declare shadowMap: WebGLFramebuffer;
  declare shadowSize: number;
  declare grid: { vao: WebGLVertexArrayObject; count: number; frame: number[]; cells: number; unit: number }[];
  declare vao: Record<"city" | "trees" | "lamps", WebGLVertexArrayObject>;
  declare count: Record<"city" | "trees" | "lamps" | "crown", number>;
  declare programs: Record<"sky" | "land" | "city" | "trees" | "lamps", Program>;
  declare sunView: Float32Array;
  ready = 0;
  sun: Vec3 = sunAt(12);
  shadowsStale = true;

  constructor(canvas: HTMLCanvasElement) {
    const gl = canvas.getContext("webgl2", { alpha: false, antialias: true, powerPreference: "high-performance" });
    if (!gl) throw new Error("WebGL 2 is unavailable. Turn on graphics acceleration in your browser and reload.");
    this.gl = gl;
  }

  /** Load everything but the photo tiles, which arrive afterwards through loadPhotos. */
  async load(path: string) {
    const gl = this.gl;
    const [site, wide, words, water, wideWater, aerial] = await Promise.all([
      FieldSite.load("san-diego", "beam"),
      FieldSite.load("mission-bay"),
      get(path + "city.bin").then((r) => r.arrayBuffer()),
      picture(path + "water.png"),
      picture("assets/atlas/mission-bay/water.png", 2048),
      picture("assets/atlas/mission-bay/aerial.webp", 3072),
    ]);
    this.site = site;
    const city = unpack(words, (site.meta as CityMeta).counts);
    // The wider map is positioned by the corners of the square, so the two photos meet at its edge.
    const [w, s, e, n] = site.meta.bounds3857,
      [W, S, E, N] = wide.meta.bounds3857;
    const [du, dv] = [(e - w) / (E - W), -(n - s) / (N - S)];
    this.around = [((e + w) / 2 - W) / (E - W), (N - (n + s) / 2) / (N - S), du / SIZE, dv / SIZE];

    this.programs = {
      sky: this.compile(shader.skyVertex, shader.skyFragment),
      land: this.compile(shader.landVertex, shader.landFragment),
      city: this.compile(shader.cityVertex, shader.cityFragment),
      trees: this.compile(shader.treeVertex, shader.treeFragment),
      lamps: this.compile(shader.lampVertex, shader.lampFragment),
    };

    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    this.image(1, aerial);
    this.image(2, wideWater);
    this.image(3, water);
    this.image(4, this.pools(city));
    const cells = site.meta.samples - 1;
    this.surface(5, cells, (i, j) => site.heightAtUV(i / cells, j / cells));
    const [reachX, reachY] = [1 / this.around[2], -1 / this.around[3]];
    this.surface(6, WIDE_CELLS, (i, j) => wide.heightAtUV(i / WIDE_CELLS, j / WIDE_CELLS));
    this.grid = [
      { ...this.patch(cells), frame: [-SIZE / 2, SIZE / 2, SIZE / cells, -SIZE / cells], cells, unit: 5 },
      {
        ...this.patch(WIDE_CELLS),
        frame: [-this.around[0] * reachX, this.around[1] * reachY, reachX / WIDE_CELLS, -reachY / WIDE_CELLS],
        cells: WIDE_CELLS,
        unit: 6,
      },
    ];

    this.shadowSize = Math.min(gl.getParameter(gl.MAX_TEXTURE_SIZE), this.small() ? 2048 : 4096);
    gl.activeTexture(gl.TEXTURE7);
    const depth = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, depth);
    gl.texStorage2D(gl.TEXTURE_2D, 1, gl.DEPTH_COMPONENT24, this.shadowSize, this.shadowSize);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_COMPARE_MODE, gl.COMPARE_REF_TO_TEXTURE);
    for (const p of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, p, gl.LINEAR);
    for (const p of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, p, gl.CLAMP_TO_EDGE);
    this.shadowMap = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.shadowMap);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, depth, 0);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);

    this.buffers(city);
    gl.depthFunc(gl.LEQUAL);
  }

  small = () => matchMedia("(pointer:coarse)").matches || this.gl.getParameter(this.gl.MAX_TEXTURE_SIZE) < 8192;

  /** Fetch the photo tiles nearest the middle first. Each one shows as soon as it arrives. */
  async loadPhotos(path: string, arrived: (done: number, of: number) => void) {
    const gl = this.gl,
      size = this.small() ? 1024 : 2048,
      total = TILES * TILES;
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D_ARRAY, gl.createTexture());
    gl.texStorage3D(gl.TEXTURE_2D_ARRAY, Math.log2(size) + 1, gl.RGBA8, size, size, total);
    gl.texParameteri(gl.TEXTURE_2D_ARRAY, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    for (const p of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D_ARRAY, p, gl.CLAMP_TO_EDGE);
    const aniso = gl.getExtension("EXT_texture_filter_anisotropic");
    if (aniso) gl.texParameterf(gl.TEXTURE_2D_ARRAY, aniso.TEXTURE_MAX_ANISOTROPY_EXT, 8);
    const middle = (i: number) => Math.hypot((i % TILES) - 1.5, Math.floor(i / TILES) - 1.5);
    const order = Array.from({ length: total }, (_, i) => i).sort((a, b) => middle(a) - middle(b));
    let done = 0,
      missing = 0;
    const worker = async () => {
      for (let i = order.shift(); i !== undefined; i = order.shift()) {
        const tile = await picture(`${path}photo-${Math.floor(i / TILES)}${i % TILES}.webp`, size === 2048 ? undefined : size).catch(() => null);
        if (!tile) {
          missing++;
          continue;
        }
        gl.activeTexture(gl.TEXTURE0);
        gl.texSubImage3D(gl.TEXTURE_2D_ARRAY, 0, 0, 0, i, size, size, 1, gl.RGBA, gl.UNSIGNED_BYTE, tile);
        gl.generateMipmap(gl.TEXTURE_2D_ARRAY);
        tile.close();
        this.ready |= 1 << i;
        arrived(++done, total);
      }
    };
    await Promise.all([worker(), worker(), worker(), worker()]);
    if (missing) throw new Error(`${missing} photos did not load`);
  }

  compile(vertex: string, fragment: string): Program {
    const gl = this.gl,
      program = gl.createProgram();
    for (const [type, text] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, shader.surface + fragment]] as const) {
      const stage = gl.createShader(type)!;
      gl.shaderSource(stage, shader.common + text);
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
    ["photo", "wide", "wideWater", "water", "glow", "heights", "", "shadow"].forEach((name, unit) => name && gl.uniform1i(at(name), unit));
    gl.uniform1i(at("surface"), 5);
    return { program, at };
  }

  image(unit: number, source: ImageBitmap | HTMLCanvasElement) {
    const gl = this.gl;
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, source);
    gl.generateMipmap(gl.TEXTURE_2D);
    for (const p of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, p, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    if (source instanceof ImageBitmap) source.close();
  }

  /** The pool of light under each street lamp, painted once from above. */
  pools(city: City) {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 2048;
    const c = canvas.getContext("2d")!;
    c.fillRect(0, 0, 2048, 2048);
    const stamp = document.createElement("canvas");
    stamp.width = stamp.height = 24;
    const s = stamp.getContext("2d")!;
    const fade = s.createRadialGradient(12, 12, 0, 12, 12, 12);
    fade.addColorStop(0, "#fffc");
    fade.addColorStop(0.4, "#fff5");
    fade.addColorStop(1, "#fff0");
    s.fillStyle = fade;
    s.fillRect(0, 0, 24, 24);
    c.globalCompositeOperation = "lighter";
    for (let i = 0; i < city.lights.length; i += 3) c.drawImage(stamp, city.lights[i] / 32 - 12, city.lights[i + 1] / 32 - 12);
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
    const mesh = cityMesh(city, (x, y) => this.height(x, y));
    const solid = start(mesh.data);
    field(0, 2, gl.UNSIGNED_SHORT, STRIDE, 0);
    field(1, 3, gl.SHORT, STRIDE, 4);
    field(2, 2, gl.UNSIGNED_SHORT, STRIDE, 10);
    field(3, 2, gl.UNSIGNED_BYTE, STRIDE, 14);
    const trees = start(city.trees);
    field(0, 2, gl.UNSIGNED_SHORT, 8, 0, 1);
    field(1, 2, gl.UNSIGNED_SHORT, 8, 4, 1);
    const shape = treeShape();
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, shape, gl.STATIC_DRAW);
    field(2, 3, gl.FLOAT, 12, 0);
    const lamps = start(city.lights);
    field(0, 3, gl.UNSIGNED_SHORT, 6, 0);
    gl.bindVertexArray(null);
    this.vao = { city: solid, trees, lamps };
    this.count = { city: mesh.count, trees: city.trees.length / 4, crown: shape.length / 3, lamps: city.lights.length / 3 };
  }

  setHour(hour: number) {
    this.sun = sunAt(hour);
    this.shadowsStale = true;
  }

  /** Ground height in metres, held at its edge value outside the square. */
  height(x: number, y: number) {
    const inside = (v: number) => Math.min(1, Math.max(0, v));
    return this.site.heightAtUV(inside(0.5 + x / SIZE), inside(0.5 - y / SIZE));
  }

  /** Camera position and basis for a view. */
  camera({ target, yaw, pitch, distance }: View) {
    const forward: Vec3 = [Math.sin(yaw) * Math.cos(pitch), Math.cos(yaw) * Math.cos(pitch), -Math.sin(pitch)];
    const right: Vec3 = [Math.cos(yaw), -Math.sin(yaw), 0];
    const eye = target.map((v, i) => v - forward[i] * distance) as Vec3;
    return { eye, forward, right, up: cross(right, forward) };
  }

  solids(casting: boolean, use: (p: Program) => void) {
    const gl = this.gl;
    use(this.programs.land);
    for (const land of casting ? this.grid.slice(0, 1) : this.grid) {
      const at = this.programs.land.at;
      gl.uniform1i(at("outside"), Number(land.unit === 6));
      gl.uniform1i(at("heights"), land.unit);
      gl.uniform1i(at("cells"), land.cells);
      gl.uniform4fv(at("frame"), land.frame);
      gl.bindVertexArray(land.vao);
      gl.drawElements(gl.TRIANGLES, land.count, gl.UNSIGNED_INT, 0);
    }
    use(this.programs.city);
    gl.bindVertexArray(this.vao.city);
    gl.drawArrays(gl.TRIANGLES, 0, this.count.city);
    use(this.programs.trees);
    gl.bindVertexArray(this.vao.trees);
    gl.drawArraysInstanced(gl.TRIANGLES, 0, this.count.crown, this.count.trees);
  }

  draw(view: View, wire: number) {
    const gl = this.gl,
      canvas = gl.canvas as HTMLCanvasElement;
    const { eye, forward, right, up } = this.camera(view);
    const aspect = canvas.width / canvas.height,
      // Portrait windows get a slightly longer lens.
      lens = aspect > 1 ? 1.35 : 1.7;
    const near = Math.max(1, view.distance * 0.02),
      far = 40000;
    const use = (casting: boolean) => (p: Program) => {
      gl.useProgram(p.program);
      gl.uniform3fv(p.at("eye"), eye);
      gl.uniform3fv(p.at("sun"), this.sun);
      gl.uniformMatrix3fv(p.at("axes"), false, [...right, ...up, ...forward]);
      gl.uniform4f(p.at("lens"), lens, lens * aspect, (far + near) / (far - near), (-2 * far * near) / (far - near));
      gl.uniformMatrix4fv(p.at("sunView"), false, this.sunView);
      gl.uniform1i(p.at("casting"), Number(casting));
      gl.uniform4f(p.at("mesh"), wire, view.target[0], view.target[1], Math.min(2600, 250 + view.distance * 0.9));
      gl.uniform4fv(p.at("around"), this.around);
      gl.uniform1i(p.at("ready"), this.ready);
    };
    gl.enable(gl.DEPTH_TEST);
    gl.disable(gl.BLEND);
    if (this.shadowsStale) {
      this.shadowsStale = false;
      // After sunset nothing is lit by the sun, so any map from above will do.
      this.sunView = sunMatrix(this.sun[2] > 0.03 ? this.sun : [0.6, 0, 0.8], this.site.meta.minM - 65, this.site.meta.maxM + 160);
      // The map cannot be read while it is being drawn.
      gl.activeTexture(gl.TEXTURE7);
      const depth = gl.getParameter(gl.TEXTURE_BINDING_2D);
      gl.bindTexture(gl.TEXTURE_2D, null);
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.shadowMap);
      gl.viewport(0, 0, this.shadowSize, this.shadowSize);
      gl.clear(gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.POLYGON_OFFSET_FILL);
      gl.polygonOffset(1.5, 3);
      this.solids(true, use(true));
      gl.disable(gl.POLYGON_OFFSET_FILL);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.bindTexture(gl.TEXTURE_2D, depth);
    }
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    this.solids(false, use(false));
    // The sky fills what is left, at the far plane.
    use(false)(this.programs.sky);
    gl.bindVertexArray(null);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    if (this.sun[2] < 0.08) {
      use(false)(this.programs.lamps);
      gl.uniform1f(this.programs.lamps.at("pixels"), canvas.width * lens * 0.5);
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
