// A textured orthographic terrain mesh. The overlay uses the same camera transform,
// so aircraft can be plotted at their simulated altitude above the launch datum.
const vertex = `
  attribute vec3 position;
  attribute vec2 uv;
  uniform vec3 center;
  uniform vec4 angles;
  uniform vec2 scale;
  uniform float lens;
  varying float rangeM;
  varying vec2 world;
  varying vec2 texCoord;
  void main() {
    vec3 d = position - center;
    float right = d.x * angles.x - d.y * angles.y;
    float forward = d.x * angles.y + d.y * angles.x;
    gl_Position = vec4(right * scale.x, (forward * angles.z + d.z * angles.w) * scale.y,
                       (forward * angles.w - d.z * angles.z) / 12000.0, 1.0);
    rangeM = 0.;
    world = position.xy;
    if(lens > 0.) {
      float depth = forward * angles.w - d.z * angles.z;
      gl_Position = vec4(right * lens, (forward * angles.z + d.z * angles.w) * lens * scale.y,
                         depth * 1.0001 - 0.4, depth);
      rangeM = depth;
    }
    texCoord = uv;
  }`;
const fragment = `
  precision highp float;
  varying vec2 texCoord;
  uniform sampler2D basemap;
  uniform sampler2D water;
  uniform float showWater;
  uniform float seconds;
  uniform float sea;
  varying float rangeM;
  varying vec2 world;
  float grain(vec2 position) {
    vec3 p = fract(vec3(position.xyx) * .1031);
    p += dot(p, p.yzx + 33.33);
    return fract((p.x + p.y) * p.z);
  }
  float noise(vec2 xy) {
    vec2 id = floor(xy);
    vec2 f = smoothstep(vec2(0.), vec2(1.), fract(xy));
    return mix(mix(grain(id),grain(id+vec2(1.,0.)),f.x),mix(grain(id+vec2(0.,1.)),grain(id+vec2(1.)),f.x),f.y);
  }
  void main() {
    vec4 base = texture2D(basemap, texCoord);
    vec4 ink = texture2D(water, texCoord);
    vec3 color = mix(base.rgb, ink.rgb, ink.a * showWater);
    if (rangeM > 0.) {
      float light = .93 + .07*cos(seconds*.009);
      float shade = smoothstep(.4,.9,noise(world*.003+vec2(.004*seconds,.008*seconds)));
      float detail = .14*noise(world*.62)+.14*noise(world*.14)+.12*noise(world*.037);
      color *= light*(.83+detail-.17*shade);
    }
    if(sea > .5){
      float chop = sin(.31*world.x+.5*world.y+seconds) * sin(.48*world.x-.62*world.y+.6*seconds);
      color = vec3(.07,.25,.32) + vec3(.14,.23,.29)*pow(abs(chop),4.);
    }
    gl_FragColor = vec4(mix(color,vec3(.78,.84,.88),smoothstep(90.,3300.,rangeM)),1.);
  }`;

function shader(gl, kind, source) {
  const s = gl.createShader(kind);
  gl.shaderSource(s, source);
  gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
  return s;
}

export class TerrainView {
  constructor(canvas, transparent = false) {
    this.canvas = canvas;
    const gl = canvas.getContext("webgl", { alpha: transparent, antialias: true });
    if (!gl) throw new Error("3D requires WebGL in this browser.");
    this.gl = gl;
    this.program = gl.createProgram();
    for (const [kind, source] of [
      [gl.VERTEX_SHADER, vertex],
      [gl.FRAGMENT_SHADER, fragment],
    ]) {
      const s = shader(gl, kind, source);
      gl.attachShader(this.program, s);
      gl.deleteShader(s);
    }
    gl.linkProgram(this.program);
    if (!gl.getProgramParameter(this.program, gl.LINK_STATUS))
      throw new Error(gl.getProgramInfoLog(this.program));
    gl.useProgram(this.program);
    this.uniform = {};
    for (const name of ["center", "angles", "scale", "basemap", "water", "showWater", "lens", "seconds", "sea"])
      this.uniform[name] = gl.getUniformLocation(this.program, name);
    this.points = gl.createBuffer();
    this.indices = gl.createBuffer();
    this.textures = new Map();
    this.bearing = -24;
    this.pitch = 55;
    gl.enable(gl.DEPTH_TEST);
    gl.clearColor(0.095, 0.14, 0.15, 1);
  }
  setSite(site) {
    if (this.site === site) return;
    const gl = this.gl;
    for (const tex of this.textures.values()) gl.deleteTexture(tex);
    this.textures.clear();
    this.site = site;
    const cells = 250, // 251^2 vertices: within 16-bit indices, about 64 m apart on a 16 km map
      stride = cells + 1;
    const vertices = new Float32Array(stride ** 2 * 5),
      indices = new Uint16Array(cells ** 2 * 6);
    let vi = 0,
      ii = 0;
    for (let j = 0; j <= cells; j++)
      for (let i = 0; i <= cells; i++) {
        const u = i / cells,
          v = j / cells,
          [n, e] = site.atUV(u, v);
        vertices.set([e, n, site.heightAtUV(u, v), u, v], vi);
        vi += 5;
        if (i < cells && j < cells) {
          const a = j * stride + i;
          indices.set([a, a + stride, a + 1, a + 1, a + stride, a + stride + 1], ii);
          ii += 6;
        }
      }
    gl.bindBuffer(gl.ARRAY_BUFFER, this.points);
    gl.bufferData(gl.ARRAY_BUFFER, vertices, gl.STATIC_DRAW);
    for (const [name, count, offset] of [
      ["position", 3, 0],
      ["uv", 2, 12],
    ]) {
      const loc = gl.getAttribLocation(this.program, name);
      gl.enableVertexAttribArray(loc);
      gl.vertexAttribPointer(loc, count, gl.FLOAT, false, 20, offset);
    }
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, this.indices);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, indices, gl.STATIC_DRAW);
    this.count = indices.length;
  }
  texture(image) {
    const gl = this.gl;
    if (!this.textures.has(image.src)) {
      const texture = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, texture);
      let source = image;
      const max = gl.getParameter(gl.MAX_TEXTURE_SIZE);
      if (image.width > max || image.height > max) {
        source = document.createElement("canvas");
        const k = max / Math.max(image.width, image.height);
        source.width = Math.round(k * image.width);
        source.height = Math.round(k * image.height);
        source.getContext("2d").drawImage(image, 0, 0, source.width, source.height);
      }
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, source);
      for (const p of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T])
        gl.texParameteri(gl.TEXTURE_2D, p, gl.CLAMP_TO_EDGE);
      for (const p of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER])
        gl.texParameteri(gl.TEXTURE_2D, p, gl.LINEAR);
      this.textures.set(image.src, texture);
    }
    return this.textures.get(image.src);
  }
  camera(n, e, px, w, h) {
    this.n = n;
    this.e = e;
    this.px = px;
    this.w = w;
    this.h = h;
    this.z = this.site.ground(n, e) ?? this.site.baseHeight;
    const b = (this.bearing * Math.PI) / 180,
      p = (this.pitch * Math.PI) / 180;
    this.cb = Math.cos(b);
    this.sb = Math.sin(b);
    this.cp = Math.cos(p);
    this.sp = Math.sin(p);
  }
  project(n, e, z) {
    const dx = e - this.e,
      dy = n - this.n;
    return [
      this.w / 2 + (dx * this.cb - dy * this.sb) * this.px,
      this.h / 2 - ((dx * this.sb + dy * this.cb) * this.cp + (z - this.z) * this.sp) * this.px,
    ];
  }
  draw(base, water, showWater, camera = null) {
    const gl = this.gl,
      uni = this.uniform;
    gl.viewport(0, 0, this.canvas.width, this.canvas.height);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    if (!base.complete || !base.naturalWidth || !water.complete || !water.naturalWidth) return;
    for (const [i, img, loc] of [
      [0, base, uni.basemap],
      [1, water, uni.water],
    ]) {
      gl.activeTexture(gl.TEXTURE0 + i);
      gl.bindTexture(gl.TEXTURE_2D, this.texture(img));
      gl.uniform1i(loc, i);
    }
    gl.uniform3f(uni.center, this.e, this.n, this.z);
    gl.uniform4f(uni.angles, this.cb, this.sb, this.cp, this.sp);
    gl.uniform1f(uni.lens, camera ? 1.28 : 0);
    gl.uniform1f(uni.seconds, camera?.t || 0);
    gl.uniform1f(uni.sea, camera?.sea ? 1 : 0);
    gl.uniform2f(uni.scale, (2 * this.px) / this.w, camera ? this.w / this.h : (2 * this.px) / this.h);
    gl.uniform1f(uni.showWater, showWater ? 1 : 0);
    gl.drawElements(gl.TRIANGLES, this.count, gl.UNSIGNED_SHORT, 0);
  }
}
