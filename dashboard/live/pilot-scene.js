import { CELLS, STEP, HALF, clamp, seed } from "./pilot-model.mjs";
import * as shader from "./pilot-shaders.js";

function compile(gl, vertex, fragment) {
  const program = gl.createProgram();
  for (const [type, text] of [
    [gl.VERTEX_SHADER, vertex],
    [gl.FRAGMENT_SHADER, fragment],
  ]) {
    const stage = gl.createShader(type);
    gl.shaderSource(stage, shader.common + text);
    gl.compileShader(stage);
    if (!gl.getShaderParameter(stage, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(stage));
    gl.attachShader(program, stage);
    gl.deleteShader(stage);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
  gl.useProgram(program);
  const loc = (name) => gl.getUniformLocation(program, name);
  for (const [index, name] of ["photo", "grain", "grid", "cover", "leaves"].entries()) {
    gl.uniform1i(loc(name), index);
  }
  return {
    program,
    eye: loc("eye"),
    axes: loc("axes"),
    lens: loc("lens"),
    time: loc("seconds"),
    pass: loc("pass"),
  };
}

// Grow each crown once into a transparent atlas. Layer branch forks, shadowed leaf
// clumps and sunlit tips, so very low passes still have gaps between branches.
function foliage() {
  const canvas = document.createElement("canvas");
  canvas.width = 2048;
  canvas.height = 512;
  const c = canvas.getContext("2d");
  let i = 7;
  const random = () => seed(i++, 17) / 4294967296;
  const line = (x, y, u, v, w, color) => {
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
    const blobs = [];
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
  const points = [];
  const face = (a, b, c, d) => points.push(...a, ...b, ...c, ...a, ...c, ...d);
  for (const s of [-1, 1]) {
    face([-1, s, -0.45], [1, s, -0.45], [1, s, 0.72], [-1, s, 0.72]);
    face([s, -1, -0.45], [s, 1, -0.45], [s, 1, 0.72], [s, -1, 0.72]);
    points.push(s, -1, 0.72, s, 1, 0.72, s, 0, 1);
    face([-1.06, 1.08 * s, 0.7], [1.06, 1.08 * s, 0.7], [1.06, 0, 1], [-1.06, 0, 1]);
  }
  return new Float32Array(points);
}

export class FlightScene {
  constructor(canvas, terrain) {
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
    const texture = (i, format, type, internal, size, data, repeat = false) => {
      gl.activeTexture(gl.TEXTURE0 + i);
      gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
      const dem = type === gl.SHORT;
      for (const p of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T])
        gl.texParameteri(gl.TEXTURE_2D, p, repeat ? gl.REPEAT : gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, dem ? gl.NEAREST : gl.LINEAR_MIPMAP_LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, dem ? gl.NEAREST : gl.LINEAR);
      if (size) gl.texImage2D(gl.TEXTURE_2D, 0, internal, size, size, 0, format, type, data);
      else gl.texImage2D(gl.TEXTURE_2D, 0, internal, format, type, data);
      if (!dem) gl.generateMipmap(gl.TEXTURE_2D);
    };
    const limit = gl.getParameter(gl.MAX_TEXTURE_SIZE);
    let photo = terrain.photo;
    if (photo.width > limit) {
      const reduced = document.createElement("canvas");
      reduced.width = reduced.height = limit;
      reduced.getContext("2d").drawImage(photo, 0, 0, limit, limit);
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

    // Reuse one indexed 40x40 patch for every visible portion of the terrain.
    this.tiles = this.instances(2);
    const indices = [];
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
    this.vertices = house.length / 3;
    gl.bufferData(gl.ARRAY_BUFFER, house, gl.STATIC_DRAW);
    gl.enableVertexAttribArray(2);
    gl.vertexAttribPointer(2, 3, gl.FLOAT, false, 0, 0);
    gl.bindVertexArray(null);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    gl.depthFunc(gl.LEQUAL);
  }
  instances(stride) {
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
      upload(data) {
        gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), gl.DYNAMIC_DRAW);
        this.count = data.length / stride;
      },
    };
  }
  populate(f) {
    const t = this.terrain;
    const cx = Math.round(f.x / 100),
      cy = Math.round(f.y / 100);
    if (cx !== this.cx || cy !== this.cy) {
      this.cx = cx;
      this.cy = cy;
      const trees = [],
        homes = [];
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
    if (f.agl < 32 && (gx !== this.gx || gy !== this.gy)) {
      this.gx = gx;
      this.gy = gy;
      const grass = [];
      for (let j = gy * 20 - 76; j <= gy * 20 + 76; j++) {
        for (let i = gx * 20 - 76; i <= gx * 20 + 76; i++) {
          const bits = seed(i, j);
          const x = i / 2 + (bits & 255) / 512,
            y = j / 2 + ((bits >>> 8) & 255) / 512;
          const kind = t.land(x, y);
          if (kind === 80 || kind === 50 || kind === 60) continue;
          const side = 0.7431448 * (x + 8700) - 0.6691306 * (y - 1170),
            along = 0.6691306 * (x + 8700) + 0.7431448 * (y - 1170);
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
            (0.25 + (bits >>> 24) / 512) * (kind === 40 ? 0.82 : 0.57),
            (bits >>> 16) / 65536
          );
        }
      }
      this.grass.upload(grass);
    }
  }
  draw(f, { pitch, roll, yaw }) {
    const gl = this.gl;
    const w = gl.canvas.width,
      h = gl.canvas.height;
    const aspect = w / h,
      lens = Math.max(0.9, 1.36 / aspect);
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
    const use = (p) => {
      gl.useProgram(p.program);
      gl.uniform3f(p.eye, f.x, f.y, f.z);
      gl.uniformMatrix3fv(p.axes, false, axes);
      gl.uniform2f(p.lens, lens, lens * aspect);
      gl.uniform1f(p.time, f.time);
    };
    this.populate(f);
    gl.viewport(0, 0, w, h);
    gl.clear(gl.DEPTH_BUFFER_BIT);
    gl.disable(gl.DEPTH_TEST);
    use(this.sky);
    gl.bindVertexArray(null);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.enable(gl.DEPTH_TEST);
    use(this.land);
    const patches = [];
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
    if (f.agl < 32) {
      gl.bindVertexArray(this.grass.vao);
      gl.enable(gl.BLEND);
      gl.uniform1i(this.plants.pass, 2);
      gl.drawArraysInstanced(gl.TRIANGLES, 0, 12, this.grass.count);
      gl.disable(gl.BLEND);
    }
    return (lens * w) / 2;
  }
}
