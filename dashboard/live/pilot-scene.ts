import {
  CELLS,
  STEP,
  HALF,
  clamp,
  seed,
  starts,
  pad,
  village,
  nearbyTown,
  flatRoof,
  roofHalf,
  course,
} from "./pilot-model.ts";
import type { Flight, Plains, CameraPose } from "./pilot-model.ts";
import * as shader from "./pilot-shaders.ts";

function compile(gl: WebGL2RenderingContext, vertex: string, fragment: string) {
  const program = gl.createProgram();
  for (const [type, text] of [
    [gl.VERTEX_SHADER, vertex],
    [gl.FRAGMENT_SHADER, fragment],
  ] as const) {
    const stage = gl.createShader(type)!;
    gl.shaderSource(stage, shader.common + text);
    gl.compileShader(stage);
    if (!gl.getShaderParameter(stage, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(stage)!);
    gl.attachShader(program, stage);
    gl.deleteShader(stage);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program)!);
  gl.useProgram(program);
  const loc = (name: string) => gl.getUniformLocation(program, name);
  for (const [index, name] of ["photo", "grain", "grid", "cover", "leaves", "detail"].entries()) {
    gl.uniform1i(loc(name), index);
  }
  gl.uniform4f(loc("towns"), starts[0].x, starts[0].y, pad.x, pad.y);
  gl.uniform1f(loc("padRadius"), pad.radius);
  gl.uniform1f(loc("flatRoof"), flatRoof);
  gl.uniform2fv(loc("roofHalf"), roofHalf);
  return {
    program,
    eye: loc("eye"),
    axes: loc("axes"),
    lens: loc("lens"),
    time: loc("seconds"),
    pass: loc("pass"),
    district: loc("district"),
  };
}
type Program = ReturnType<typeof compile>;

/** An instanced attribute buffer. count is set by the first upload. */
interface Instances {
  vao: WebGLVertexArrayObject;
  count: number;
  upload(data: number[]): void;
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
  canvas.width = 2048;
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
  for (let j = 0; j < 80; j++) {
    const x = 60 + random() * 385,
      y = 15 + random() * 315;
    line(x, 515, x * 1.25 - 64, y, 2 + random() * 4, "hsl(70 16% " + (55 + 44 * random()) + "%)");
  }
  return canvas;
}

function cottage() {
  const points: number[] = [];
  const face = (part: number, a: number[], b: number[], c: number[], d: number[]) => {
    for (const v of [a, b, c, a, c, d]) points.push(...v, part);
  };
  // One instanced mesh. Hip roof, brick chimney and roadside gate use their
  // own material IDs. Flat-roof variants omit the chimney and fence.
  for (const s of [-1, 1]) {
    face(0, [-1, s, -0.48], [1, s, -0.48], [1, s, 0.59], [-1, s, 0.59]);
    face(0, [s, -1, -0.48], [s, 1, -0.48], [s, 1, 0.59], [s, -1, 0.59]);
    face(1, [-1.06, 1.08 * s, 0.57], [1.06, 1.08 * s, 0.57], [0.48, 0, 1], [-0.48, 0, 1]);
    face(1, [s * 1.06, -1.08, 0.57], [s * 1.06, 1.08, 0.57], [s * 0.48, 0, 1], [s * 0.48, 0, 1]);
    const x = 0.28 + 0.054 * s,
      y = 0.18 + 0.065 * s;
    face(2, [x, 0.115, 0.79], [x, 0.245, 0.79], [x, 0.245, 1.13], [x, 0.115, 1.13]);
    face(2, [0.226, y, 0.79], [0.334, y, 0.79], [0.334, y, 1.13], [0.226, y, 1.13]);
  }
  face(2, [0.226, 0.115, 1.13], [0.334, 0.115, 1.13], [0.334, 0.245, 1.13], [0.226, 0.245, 1.13]);
  face(3, [-8, -6.4, -0.3], [8, -6.4, -0.3], [8, -6.4, 1.5], [-8, -6.4, 1.5]);
  return new Float32Array(points);
}

export class FlightScene {
  declare gl: WebGL2RenderingContext;
  declare terrain: Plains;
  declare sky: Program;
  declare land: Program;
  declare plants: Program;
  declare houses: Program;
  declare tiles: Instances;
  declare trees: Instances;
  declare grass: Instances;
  declare homes: Instances;
  declare vertices: number;
  // The 100 m and 10 m cells last populated, unset until the first frame.
  declare cx?: number;
  declare cy?: number;
  declare gx?: number;
  declare gy?: number;
  constructor(canvas: HTMLCanvasElement, terrain: Plains) {
    const gl = canvas.getContext("webgl2", {
      alpha: false,
      antialias: true,
      powerPreference: "high-performance",
    });
    if (!gl) throw Error("WebGL 2 is unavailable. Enable graphics acceleration in Chrome and reload.");
    this.gl = gl;
    this.terrain = terrain;
    this.sky = compile(gl, shader.skyVertex, shader.skyFragment);
    this.land = compile(gl, shader.landVertex, shader.landFragment);
    this.plants = compile(gl, shader.plantVertex, shader.plantFragment);
    this.houses = compile(gl, shader.houseVertex, shader.houseFragment);
    const texture = (
      i: number,
      format: GLenum,
      type: GLenum,
      internal: GLint,
      size: number,
      data: ArrayBufferView | TexImageSource,
      repeat = false
    ) => {
      gl.activeTexture(gl.TEXTURE0 + i);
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
    const limit: number = gl.getParameter(gl.MAX_TEXTURE_SIZE);
    let photo: HTMLImageElement | HTMLCanvasElement = terrain.photo;
    if (photo.width > limit) {
      const reduced = document.createElement("canvas");
      reduced.width = reduced.height = limit;
      reduced.getContext("2d")!.drawImage(photo, 0, 0, limit, limit);
      photo = reduced;
    }
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    texture(0, gl.RGBA, gl.UNSIGNED_BYTE, gl.RGBA, 0, photo);
    const aniso = gl.getExtension("EXT_texture_filter_anisotropic");
    if (aniso) gl.texParameterf(gl.TEXTURE_2D, aniso.TEXTURE_MAX_ANISOTROPY_EXT, 4);
    const noise = Uint8Array.from({ length: 256 * 256 }, (_, i) => seed(i, 12) & 255);
    texture(1, gl.RED, gl.UNSIGNED_BYTE, gl.R8, 256, noise, true);
    texture(2, gl.RED_INTEGER, gl.SHORT, gl.R16I, CELLS + 1, terrain.z);
    const land = new Uint8Array(2500 * 2500 * 3);
    // Fractional cover smooths boundaries at distance. Collision uses the full grid.
    for (let j = 0; j < 5000; j++) {
      for (let i = 0; i < 5000; i++) {
        const kind = terrain.cover[j * 5000 + i];
        const offset = ((j >> 1) * 2500 + (i >> 1)) * 3;
        if (kind === 10) land[offset] += 63;
        if (kind === 40) land[offset + 1] += 63;
        if (kind === 80) land[offset + 2] += 63;
      }
    }
    texture(3, gl.RGB, gl.UNSIGNED_BYTE, gl.RGB8, 2500, land);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
    texture(4, gl.RGBA, gl.UNSIGNED_BYTE, gl.RGBA, 0, foliage());
    texture(5, gl.RGBA, gl.UNSIGNED_BYTE, gl.RGBA, 0, fieldDetail(), true);
    if (aniso) gl.texParameterf(gl.TEXTURE_2D, aniso.TEXTURE_MAX_ANISOTROPY_EXT, 4);

    // Reuse one indexed 40x40 patch for every visible portion of the terrain.
    this.tiles = this.instances(2);
    const indices: number[] = [];
    for (let j = 0; j < 40; j++)
      for (let i = 0; i < 40; i++) {
        const a = 41 * j + i;
        indices.push(a, a + 41, a + 1, a + 1, a + 41, a + 42);
      }
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(indices), gl.STATIC_DRAW);
    this.trees = this.instances(5);
    this.grass = this.instances(5);
    this.homes = this.instances(5);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    const house = cottage();
    this.vertices = house.length / 4;
    gl.bufferData(gl.ARRAY_BUFFER, house, gl.STATIC_DRAW);
    gl.enableVertexAttribArray(2);
    gl.vertexAttribPointer(2, 4, gl.FLOAT, false, 0, 0);
    gl.bindVertexArray(null);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    gl.depthFunc(gl.LEQUAL);
  }
  instances(stride: number): Instances {
    const gl = this.gl,
      vao = gl.createVertexArray(),
      buffer = gl.createBuffer();
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    for (let slot = 0; slot * 4 < stride; slot++) {
      gl.enableVertexAttribArray(slot);
      gl.vertexAttribPointer(slot, Math.min(4, stride - slot * 4), gl.FLOAT, false, stride * 4, slot * 16);
      gl.vertexAttribDivisor(slot, 1);
    }
    return {
      vao,
      upload(data: number[]) {
        gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), gl.DYNAMIC_DRAW);
        this.count = data.length / stride;
      },
    } as Instances;
  }
  populate(f: Flight, axes: number[]) {
    const t = this.terrain;
    // From altitude, grow trees and houses around where the camera looks, not under the drone.
    const down = -axes[8];
    const reach = down > 0.02 ? (f.z - t.ground(f.x, f.y)) / down : 0;
    const far = reach > 1200 ? Math.min(reach, 9000) : 0;
    const cx = Math.round((f.x + axes[6] * far) / 100),
      cy = Math.round((f.y + axes[7] * far) / 100);
    if (cx !== this.cx || cy !== this.cy) {
      this.cx = cx;
      this.cy = cy;
      const trees: number[] = [],
        homes: number[] = [];
      for (let j = -144; j <= 144; j++)
        for (let i = -144; i <= 144; i++) {
          if (i * i + j * j > 144 * 144) continue;
          const p = t.object(2500 + 10 * cx + i, 2500 - 10 * cy + j);
          if (p) (p.house ? homes : trees).push(p.x, p.y, p.z, p.height, p.r);
        }
      this.trees.upload(trees);
      this.homes.upload(homes);
    }
    const gx = Math.round(f.x / 10),
      gy = Math.round(f.y / 10);
    if (f.agl < 48 && (gx !== this.gx || gy !== this.gy)) {
      this.gx = gx;
      this.gy = gy;
      const grass: number[] = [];
      for (let j = gy * 20 - 76; j <= gy * 20 + 76; j++) {
        for (let i = gx * 20 - 76; i <= gx * 20 + 76; i++) {
          const bits = seed(i, j);
          const x = i / 2 + (bits & 255) / 512,
            y = j / 2 + ((bits >>> 8) & 255) / 512;
          const kind = t.land(x, y);
          if (kind === 80 || kind === 50 || kind === 60) continue;
          const town = village(x, y);
          if (town && (town.circle || (town.road < 3.6 && town.side > -10))) continue;
          const east = x - starts[0].x,
            north = y - starts[0].y;
          const side = Math.cos(course) * east - Math.sin(course) * north,
            along = Math.sin(course) * east + Math.cos(course) * north;
          if (
            along > -700 &&
            along < 2580 &&
            Math.abs(side + 1.5 * Math.sin(along * 0.013) + 0.25 * Math.sin(along * 0.023)) < 2
          )
            continue;
          grass.push(
            x,
            y,
            t.ground(x, y),
            (0.23 + (bits >>> 24) / 450) * (town ? 0.27 : kind === 40 ? 1.16 : 0.72),
            (bits >>> 16) / 65536
          );
        }
      }
      this.grass.upload(grass);
    }
  }
  draw(f: Flight, { pitch, roll, yaw, zoom = 1 }: CameraPose) {
    const gl = this.gl;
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
    const use = (p: Program) => {
      gl.useProgram(p.program);
      gl.uniform3f(p.eye, f.x, f.y, f.z);
      gl.uniformMatrix3fv(p.axes, false, axes);
      gl.uniform2f(p.lens, lens, lens * aspect);
      gl.uniform1f(p.time, f.time);
    };
    this.populate(f, axes);
    gl.viewport(0, 0, w, h);
    gl.clear(gl.DEPTH_BUFFER_BIT);
    gl.disable(gl.DEPTH_TEST);
    use(this.sky);
    gl.bindVertexArray(null);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.enable(gl.DEPTH_TEST);
    use(this.land);
    const town = nearbyTown(f.x, f.y, 2400);
    gl.uniform2f(this.land.district, town?.x ?? 50000, town?.y ?? 50000);
    const patches: number[] = [];
    for (let j = 0; j < CELLS; j += 40)
      for (let i = 0; i < CELLS; i += 40) {
        const x = (i + 20) * STEP - HALF - f.x,
          y = HALF - (j + 20) * STEP - f.y,
          z = 125 - f.z;
        const d = x * axes[6] + y * axes[7] + z * axes[8];
        if (x * x + y * y > 12000 ** 2 || d < -900) continue;
        if (Math.abs(x * axes[0] + y * axes[1] + z * axes[2]) > d / lens + 1400) continue;
        patches.push(i, j);
      }
    this.tiles.upload(patches);
    gl.bindVertexArray(this.tiles.vao);
    gl.drawElementsInstanced(gl.TRIANGLES, 40 * 40 * 6, gl.UNSIGNED_SHORT, 0, this.tiles.count);
    use(this.houses);
    gl.bindVertexArray(this.homes.vao);
    gl.enable(gl.BLEND);
    gl.depthMask(false);
    gl.uniform1i(this.houses.pass, 1);
    gl.drawArraysInstanced(gl.TRIANGLES, 0, 12, this.homes.count);
    gl.uniform1i(this.houses.pass, 0);
    gl.depthMask(true);
    gl.disable(gl.BLEND);
    gl.drawArraysInstanced(gl.TRIANGLES, 0, this.vertices, this.homes.count);
    use(this.plants);
    gl.bindVertexArray(this.trees.vao);
    gl.enable(gl.BLEND);
    gl.depthMask(false);
    gl.uniform1i(this.plants.pass, 0);
    gl.drawArraysInstanced(gl.TRIANGLES, 0, 6, this.trees.count);
    gl.depthMask(true);
    gl.disable(gl.BLEND);
    gl.uniform1i(this.plants.pass, 1);
    gl.drawArraysInstanced(gl.TRIANGLES, 0, 24, this.trees.count);
    if (f.agl < 48) {
      gl.bindVertexArray(this.grass.vao);
      gl.enable(gl.BLEND);
      gl.uniform1i(this.plants.pass, 2);
      gl.drawArraysInstanced(gl.TRIANGLES, 0, 12, this.grass.count);
      gl.disable(gl.BLEND);
    }
    return { focal: (lens * (gl.canvas as HTMLCanvasElement).clientWidth) / 2, axes };
  }
}
