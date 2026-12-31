// The picture of KestrelNav: the map the drone carries as a mesh, the photo where its camera has been, the blocks its lidar has found,
// where it is and where it thinks it is. x is east, y north and z up, in metres from the middle of KestrelBeam's San Diego area.
import { decode } from "./airframes.ts";
import type { Area } from "./beam-area.ts";
import type { Vec3 } from "./beam-model.ts";
import type { Program } from "./beam-scene.ts";
import { GROUND } from "./nav-model.ts";
import * as glsl from "./shaders/nav.ts";
import { axes } from "./vbat-scene.ts";
import type { Axes } from "./vbat-scene.ts";

/** Metres between the points of the mesh, and across a cell of the record of where the camera has been. */
const MESH = 50,
  CELL = 10;
const WIDE = GROUND.east - GROUND.west,
  HIGH = GROUND.north - GROUND.south;
type Color = [r: number, g: number, b: number, a: number];
/** Where it is, and where it thinks it is. */
export const TRUTH: Color = [0.36, 0.85, 0.65, 1],
  ESTIMATE: Color = [1, 0.69, 0.37, 1];
/** A trail or a set of lines. */
export interface Line {
  /** x, y, z of each point: one line through all of them, or a line for each pair. */
  points: Float32Array<ArrayBuffer>;
  pairs?: boolean;
  color: Color;
  /** Pixels, and metres of a dash. */
  wide: number;
  dash?: number;
  /** Shines through what is before it. */
  glows?: boolean;
}
export interface View {
  eye: Vec3;
  axes: Axes;
  lens: [number, number];
}
/** An aircraft: where it is, how it lies, how many metres across it is drawn, and how far its rotors have turned. */
export interface Craft {
  p: Vec3;
  yaw: number;
  pitch: number;
  roll: number;
  size: number;
  spin: number;
}
interface Part {
  vao: WebGLVertexArrayObject;
  count: number;
  type: number;
  rotor: number;
  pivot: number[];
  axis: number[];
}

export class NavScene {
  declare canvas: HTMLCanvasElement;
  declare gl: WebGL2RenderingContext;
  private declare ground: Program;
  private declare block: Program;
  private declare line: Program;
  private declare craft: Program;
  private mesh: { vao: WebGLVertexArrayObject; count: number } | null = null;
  private declare photo: WebGLTexture;
  private declare water: WebGLTexture;
  private declare seen: WebGLTexture;
  private been = new Uint8Array((WIDE / CELL) * (HIGH / CELL));
  private declare blocks: { vao: WebGLVertexArrayObject; buffer: WebGLBuffer; count: number };
  private declare strips: { strip: WebGLVertexArrayObject; pairs: WebGLVertexArrayObject; buffer: WebGLBuffer };
  private parts: Part[] = [];
  private scale = 1;

  constructor(canvas: HTMLCanvasElement) {
    this.canvas = canvas;
    const gl = canvas.getContext("webgl2", { antialias: true, powerPreference: "high-performance" });
    if (!gl) throw Error("KestrelNav needs WebGL 2. Turn on graphics acceleration in the browser and reload.");
    this.gl = gl;
    this.ground = this.link(glsl.groundVertex, glsl.groundFragment);
    this.block = this.link(glsl.blockVertex, glsl.blockFragment);
    this.line = this.link(glsl.lineVertex, glsl.lineFragment);
    this.craft = this.link(glsl.craftVertex, glsl.craftFragment);
    // Until the photos arrive the ground is dark, and dry.
    this.photo = this.texture(gl.RGBA8, 1, 1, gl.RGBA, new Uint8Array([40, 44, 46, 255]));
    this.water = this.texture(gl.R8, 1, 1, gl.RED, new Uint8Array(1));
    this.seen = this.texture(gl.R8, WIDE / CELL, HIGH / CELL, gl.RED, this.been);

    const buffer = gl.createBuffer(),
      vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    this.attributes([[0, 4, 24, 0], [1, 2, 24, 16]], 1);
    this.blocks = { vao, buffer, count: 0 };
    const [strip, pairs, points] = [gl.createVertexArray(), gl.createVertexArray(), gl.createBuffer()];
    gl.bindBuffer(gl.ARRAY_BUFFER, points);
    gl.bindVertexArray(strip);
    this.attributes([[0, 3, 12, 0], [1, 3, 12, 12]], 1);
    gl.bindVertexArray(pairs);
    this.attributes([[0, 3, 24, 0], [1, 3, 24, 12]], 1);
    gl.bindVertexArray(null);
    this.strips = { strip, pairs, buffer: points };
  }
  private attributes(list: [slot: number, size: number, stride: number, offset: number][], divisor = 0) {
    const { gl } = this;
    for (const [slot, size, stride, offset] of list) {
      gl.enableVertexAttribArray(slot);
      gl.vertexAttribPointer(slot, size, gl.FLOAT, false, stride, offset);
      gl.vertexAttribDivisor(slot, divisor);
    }
  }
  private texture(inside: number, width: number, height: number, format: number, data: Uint8Array<ArrayBuffer> | null) {
    const { gl } = this,
      texture = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    gl.texImage2D(gl.TEXTURE_2D, 0, inside, width, height, 0, format, gl.UNSIGNED_BYTE, data);
    for (const side of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, side, gl.CLAMP_TO_EDGE);
    for (const way of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, way, gl.LINEAR);
    return texture;
  }
  private link(vertex: string, fragment: string): Program {
    const { gl } = this,
      program = gl.createProgram();
    for (const [kind, text] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, glsl.ruling + fragment]] as const) {
      const stage = gl.createShader(kind)!;
      gl.shaderSource(stage, glsl.common + text);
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
      at: (name) => {
        if (!places.has(name)) places.set(name, gl.getUniformLocation(program, name));
        return places.get(name)!;
      },
    };
  }

  /** The ground as the drone's map has it. */
  lay(area: Area) {
    const { gl } = this,
      cols = WIDE / MESH + 1,
      rows = HIGH / MESH + 1,
      points = new Float32Array(3 * cols * rows),
      faces = new Uint32Array(6 * (cols - 1) * (rows - 1));
    for (let row = 0, k = 0, f = 0; row < rows; row++)
      for (let col = 0; col < cols; col++, k++) {
        const [x, y] = [GROUND.west + col * MESH, GROUND.south + row * MESH];
        points.set([x, y, area.height(x, y)], 3 * k);
        if (row < rows - 1 && col < cols - 1) faces.set([k, k + 1, k + cols + 1, k, k + cols + 1, k + cols], f), (f += 6);
      }
    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, points, gl.STATIC_DRAW);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, faces, gl.STATIC_DRAW);
    this.attributes([[0, 3, 12, 0]]);
    gl.bindVertexArray(null);
    this.mesh = { vao, count: faces.length };
  }
  /** The photos of the ground, each with its west, north and width in metres, and the water of all of it. */
  paint(tiles: { image: ImageBitmap; west: number; north: number; wide: number }[], water: ImageBitmap) {
    const { gl } = this,
      dense = tiles[0].image.width / tiles[0].wide,
      [w, h] = [WIDE * dense, HIGH * dense];
    gl.deleteTexture(this.photo);
    gl.deleteTexture(this.water);
    this.photo = this.texture(gl.RGBA8, w, h, gl.RGBA, null);
    // Their first row is the north, and the shader reads them so: a browser does not turn an ImageBitmap over.
    for (const { image, west, north } of tiles) gl.texSubImage2D(gl.TEXTURE_2D, 0, (west - GROUND.west) * dense, (GROUND.north - north) * dense, gl.RGBA, gl.UNSIGNED_BYTE, image);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    this.water = this.texture(gl.RGBA8, 1, 1, gl.RGBA, null);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, water);
  }
  /** The camera has seen a square `wide` metres across round a place. */
  see(x: number, y: number, wide: number) {
    const { gl } = this,
      cols = WIDE / CELL,
      rows = HIGH / CELL,
      cell = (v: number, most: number) => Math.max(0, Math.min(most - 1, Math.floor(v / CELL)));
    const [c0, c1, r0, r1] = [cell(x - wide / 2 - GROUND.west, cols), cell(x + wide / 2 - GROUND.west, cols), cell(y - wide / 2 - GROUND.south, rows), cell(y + wide / 2 - GROUND.south, rows)];
    for (let r = r0; r <= r1; r++) this.been.fill(255, r * cols + c0, r * cols + c1 + 1);
    gl.bindTexture(gl.TEXTURE_2D, this.seen);
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, r0, cols, r1 - r0 + 1, gl.RED, gl.UNSIGNED_BYTE, this.been.subarray(r0 * cols, (r1 + 1) * cols));
  }
  /** What the lidar has found, all of it again: west, south, east, north, foot and top of each block. */
  build(found: Float32Array<ArrayBuffer>) {
    const { gl, blocks } = this;
    gl.bindBuffer(gl.ARRAY_BUFFER, blocks.buffer);
    gl.bufferData(gl.ARRAY_BUFFER, found, gl.DYNAMIC_DRAW);
    blocks.count = found.length / 6;
  }
  /** Before a new flight nothing has been seen. */
  forget() {
    this.been.fill(0);
    this.see(GROUND.west, GROUND.south, 0);
    this.been.fill(0);
    const { gl } = this;
    gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, WIDE / CELL, HIGH / CELL, gl.RED, gl.UNSIGNED_BYTE, this.been);
    this.blocks.count = 0;
  }
  /** The hangar's own model of the drone, scaled to 1 m across. */
  async load(id: string) {
    const response = await fetch(`assets/aircraft/${id}.glb`);
    if (!response.ok) throw new Error("The drone did not load. Reload the page to try again.");
    const { gl } = this,
      parts = decode(await response.arrayBuffer()).filter((part) => part.name !== "Stowed");
    let reach = 0;
    for (const { vertices, pivot } of parts) for (let i = 0; i < vertices.length; i += 10) reach = Math.max(reach, Math.abs(vertices[i] + pivot[0]), Math.abs(vertices[i + 2] + pivot[2]));
    this.scale = 0.5 / reach;
    this.parts = parts.map(({ name, vertices, indices, pivot, axis }) => {
      const vao = gl.createVertexArray();
      gl.bindVertexArray(vao);
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER, vertices, gl.STATIC_DRAW);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, indices, gl.STATIC_DRAW);
      this.attributes([[0, 3, 40, 0], [1, 3, 40, 12], [2, 4, 40, 24]]);
      gl.bindVertexArray(null);
      return { vao, count: indices.length, type: indices instanceof Uint32Array ? gl.UNSIGNED_INT : gl.UNSIGNED_SHORT, pivot, axis, rotor: name.startsWith("Rotor_") ? (name.includes("CCW") ? -1 : 1) : 0 };
    });
  }

  /** `over` leaves the ground out, for a picture that lies over the real place, and paints the aircraft in their own colors. The
   *  ground fades `haze` metres away. */
  draw({ eye, axes: { forward, right, up }, lens }: View, lines: Line[], crafts: Craft[], over = false, haze = 11000) {
    const { gl, canvas } = this;
    gl.viewport(0, 0, canvas.width, canvas.height);
    if (over) gl.clearColor(0, 0, 0, 0);
    else gl.clearColor(0.012, 0.014, 0.018, 1);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST);
    const use = ({ program, at }: Program) => {
      gl.useProgram(program);
      gl.uniformMatrix3fv(at("axes"), false, [...right, ...up, ...forward]);
      gl.uniform2fv(at("lens"), lens);
      gl.uniform3fv(at("eye"), eye);
      gl.uniform1f(at("near"), 2);
      return at;
    };
    if (this.mesh && !over) {
      const at = use(this.ground);
      gl.uniform4f(at("box"), GROUND.west, GROUND.south, WIDE, HIGH);
      gl.uniform1f(at("haze"), haze);
      for (const [i, [name, texture]] of ([["photo", this.photo], ["seen", this.seen], ["water", this.water]] as const).entries()) {
        gl.activeTexture(gl.TEXTURE0 + i);
        gl.bindTexture(gl.TEXTURE_2D, texture);
        gl.uniform1i(at(name), i);
      }
      gl.activeTexture(gl.TEXTURE0);
      gl.bindVertexArray(this.mesh.vao);
      gl.drawElements(gl.TRIANGLES, this.mesh.count, gl.UNSIGNED_INT, 0);
    }
    if (this.blocks.count) {
      use(this.block);
      gl.bindVertexArray(this.blocks.vao);
      gl.drawArraysInstanced(gl.TRIANGLES, 0, 30, this.blocks.count);
    }

    const at = use(this.craft);
    gl.uniform1f(at("own"), Number(over));
    for (const { p, yaw, pitch, roll, size, spin } of crafts) {
      const body = axes(yaw, pitch, roll);
      gl.uniformMatrix3fv(at("body"), false, [...body.forward, ...body.up, ...body.right].map((v) => v * this.scale * size));
      gl.uniform3fv(at("place"), p);
      for (const part of this.parts) {
        gl.uniform3fv(at("pivot"), part.pivot);
        gl.uniform3fv(at("axis"), part.axis);
        gl.uniform2f(at("turn"), Math.cos(spin * part.rotor), Math.sin(spin * part.rotor));
        gl.bindVertexArray(part.vao);
        gl.drawElements(gl.TRIANGLES, part.count, part.type, 0);
      }
    }

    const to = use(this.line);
    gl.uniform2f(to("size"), canvas.width, canvas.height);
    gl.enable(gl.BLEND);
    gl.depthMask(false);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.strips.buffer);
    for (const { points, pairs, color, wide, dash = 0, glows } of lines) {
      const count = pairs ? points.length / 6 : points.length / 3 - 1;
      if (count < 1) continue;
      if (glows) gl.disable(gl.DEPTH_TEST);
      else gl.enable(gl.DEPTH_TEST);
      gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      const [r, g, b, a] = color;
      gl.uniform4f(to("paint"), r * a, g * a, b * a, a);
      gl.uniform1f(to("wide"), wide * Math.min(2, devicePixelRatio));
      gl.uniform1f(to("dash"), dash);
      gl.bufferData(gl.ARRAY_BUFFER, points, gl.DYNAMIC_DRAW);
      gl.bindVertexArray(pairs ? this.strips.pairs : this.strips.strip);
      gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, count);
    }
    gl.bindVertexArray(null);
    gl.depthMask(true);
    gl.disable(gl.BLEND);
  }
}
