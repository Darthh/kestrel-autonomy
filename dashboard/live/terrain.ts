// A textured orthographic terrain mesh. The overlay uses the same camera transform,
// so aircraft can be plotted at their simulated altitude above the launch datum.
const vertex = `
  attribute vec3 position;
  attribute vec2 uv;
  attribute vec4 tint;
  varying vec4 foliage;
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
    foliage = tint;
  }`;
const fragment = `
  precision highp float;
  varying vec2 texCoord;
  varying vec4 foliage;
  uniform sampler2D basemap;
  uniform sampler2D water;
  uniform float showWater;
  uniform float seconds;
  uniform float sea;
  uniform vec4 vessel;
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
    if (foliage.a > 0.) {
      color = foliage.rgb;
    } else if (sea > .5) {
      // Offset the crests at several scales so the water does not tile.
      float swellFactor = clamp((sea - 1.) / 5., 0., 1.);
      vec2 drift = vec2(.17,-.11)*seconds*(1.+swellFactor);
      vec2 flow = world*vec2(.24,.44)+drift;
      float swell = noise(flow*.18 - drift*.4);
      float ripples = noise(flow + vec2(swell*2.,swell));
      float chop = mix(ripples,noise(3.6*flow-drift),.32);
      float glint = smoothstep(.62,.86,chop+.07*swell);
      color = mix(vec3(.042,.205,.24),vec3(.19,.423,.49),.55*swell+.45*chop);
      color += vec3(.38,.44,.46)*glint*(1.-smoothstep(90.,490.,rangeM))*(.32+swellFactor);
      // Widen the wake in deck coordinates. The same wave field breaks up the foam.
      vec2 offset = world - vessel.xy;
      float aft = -dot(offset, vessel.zw);
      float lateral = abs(dot(offset, vec2(vessel.w,-vessel.z)));
      float line = abs(lateral-6.-.145*aft + 2.7*(chop-.5));
      float wake = smoothstep(-12.,-2.,aft)*(1.-smoothstep(6.,95.,aft))
                 * (1.-smoothstep(.2,2.7+.035*max(0.,aft),line));
      float froth = smoothstep(6.,15.,aft)*(1.-smoothstep(14.,55.,aft))*(1.-smoothstep(1.,7.,lateral));
      color = mix(color,vec3(.84,.96,.95),max(wake,froth*.45)*smoothstep(.26,.72,chop));
      color = mix(color,vec3(.44,.60,.68),smoothstep(45.,900.,rangeM));
    } else if (rangeM > 0.) {
      float light = .93 + .07*cos(seconds*.009);
      float shade = smoothstep(.4,.9,noise(world*.003+vec2(.004*seconds,.008*seconds)));
      float detail = .19*noise(world*.62)+.17*noise(world*.14)+.14*noise(world*.037);
      detail += (.18*noise(world*3.3)-.09)*(1.-smoothstep(50.,300.,rangeM));
      color = (color-.32)*1.14+.32;
      color *= light*(.80+detail-.21*shade);
    }
    float air = 1.-exp(-.00038*max(0.,rangeM-35.));
    float fade = mix(air,1.,smoothstep(1300.,3900.,rangeM));
    gl_FragColor = vec4(mix(color,vec3(.78,.84,.88),fade),foliage.a>0. ? foliage.a : 1.);
  }`;

function shader(gl: WebGLRenderingContext, kind: number, source: string) {
  const s = gl.createShader(kind)!;
  gl.shaderSource(s, source);
  gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)!);
  return s;
}

// Decorative trees live only in the perspective scene. Use the same triangles
// as the rendered terrain for their roots and keep the layout stable on replay.
function woodland(mesh: Float32Array, stride: number) {
  const trees: number[] = [],
    shadows: number[] = [];
  let seed = 14217;
  const random = () => (seed = (Math.imul(1664525, seed) + 1013904223) >>> 0) / 4294967296;
  const ground = (x: number, y: number) => {
    const u = (x - mesh[0]) / (mesh[5] - mesh[0]);
    let row = Math.floor((y - mesh[1]) / (mesh[stride * 5 + 1] - mesh[1]));
    const north = (index: number) => mesh[index * stride * 5 + 1];
    while (north(row) < y) row--;
    while (north(row + 1) > y) row++;
    const col = Math.floor(u);
    const i = 5 * (row * stride + col),
      dx = u - col,
      dy = (y - north(row)) / (north(row + 1) - north(row));
    const a = mesh[i + 2],
      b = mesh[i + 7],
      c = mesh[i + stride * 5 + 2],
      d = mesh[i + stride * 5 + 7];
    return dx + dy < 1 ? a + (b - a) * dx + (c - a) * dy : d + (b - d) * (1 - dy) + (c - d) * (1 - dx);
  };
  for (let cluster = 0; cluster < 91; cluster++) {
    const x0 = random() * 1580 - 790,
      y0 = random() * 1470 - 240;
    for (let tree = 0; tree < 7; tree++) {
      const x = x0 + (random() - 0.5) * 110,
        y = y0 + (random() - 0.5) * 95;
      if (Math.hypot(x, y) < 50) continue;
      const z = ground(x, y),
        h = 6 + random() * 10,
        radius = h * (0.15 + random() * 0.11);
      const rim = (angle: number) => {
        const sx = x + radius * Math.cos(angle) - 0.23 * h,
          sy = y + 0.39 * h * Math.sin(angle) + 0.19 * h;
        return [sx, sy, ground(sx, sy) + 0.18, 0.05, 0.075, 0.04, 0.002];
      };
      const cx = x - 0.23 * h,
        cy = y + 0.19 * h;
      for (let j = 0; j < 8; j++)
        shadows.push(
          cx,
          cy,
          ground(cx, cy) + 0.2,
          0.034,
          0.052,
          0.03,
          0.56,
          ...rim((j * Math.PI) / 4),
          ...rim(((j + 1) * Math.PI) / 4)
        );
      const trunk = [0.21, 0.165, 0.096, 1];
      for (const [dx, dy] of [
        [0.018 * h, 0],
        [0, 0.018 * h],
      ])
        trees.push(
          x - dx,
          y - dy,
          z - 0.65,
          ...trunk,
          x + dx,
          y + dy,
          z - 0.65,
          ...trunk,
          x,
          y,
          z + h * 0.78,
          ...trunk
        );
      const warmth = random(),
        base = [0.16 + warmth * 0.1, 0.26 + warmth * 0.08, 0.144 + warmth * 0.025];
      for (let level = 0; level < 6; level++) {
        const start = random() * 6.28,
          ratio = level / 6;
        for (let j = 0; j < 8; j++) {
          const a = start + j * 0.7854,
            width = radius * (1 - 0.75 * ratio) * (0.7 + 0.35 * random());
          const light = 0.48 + 0.36 * ratio + 0.28 * random() + 0.23 * Math.cos(a + 0.51);
          const [r, g, b] = base;
          const tip = (angle: number) => {
            const side = width * (0.75 + random() * 0.27);
            return [
              x + Math.cos(angle) * side,
              y + Math.sin(angle) * side,
              z + h * (0.16 + 0.74 * ratio + 0.09 * random()),
              r * light,
              g * light,
              b * light,
              1,
            ];
          };
          trees.push(
            x,
            y,
            z + h * (0.4 + (0.6 * level) / 5),
            r * (light + 0.3),
            g * (light + 0.3),
            b * (light + 0.3),
            1,
            ...tip(a - 0.55),
            ...tip(a + 0.55)
          );
        }
      }
    }
  }
  return { vertices: new Float32Array(shadows.concat(trees)), first: shadows.length / 7 };
}

/** What the terrain mesh needs from a site: geography.ts's FieldSite, or scene.ts's flattened copy of one. */
export interface TerrainSite {
  baseHeight: number;
  /** [north, east] metres from the launch point at texture coordinates (u, v). */
  atUV(u: number, v: number): readonly number[];
  heightAtUV(u: number, v: number): number;
  ground(n: number, e: number): number | null;
}

/** The perspective camera's extras (scene.ts); without one, draw renders the orthographic map. */
export interface PerspectiveCamera {
  t: number;
  sea: boolean;
  /** Sea state, when sea is set. */
  state: number;
  deck?: { n: number; e: number } | null;
  course: number;
}

/** The station map's 3D camera: straight down at pitch 0, level at 90. */
export class MapCamera {
  bearing = -24;
  pitch = 55;
  declare site?: TerrainSite;
  // Centre, pixels per metre, viewport, datum height and bearing/pitch cosines and sines.
  declare n: number;
  declare e: number;
  declare px: number;
  declare w: number;
  declare h: number;
  declare z: number;
  declare cb: number;
  declare sb: number;
  declare cp: number;
  declare sp: number;
  camera(n: number, e: number, px: number, w: number, h: number) {
    this.n = n;
    this.e = e;
    this.px = px;
    this.w = w;
    this.h = h;
    this.z = this.site!.ground(n, e) ?? this.site!.baseHeight;
    const b = (this.bearing * Math.PI) / 180,
      p = (this.pitch * Math.PI) / 180;
    this.cb = Math.cos(b);
    this.sb = Math.sin(b);
    this.cp = Math.cos(p);
    this.sp = Math.sin(p);
  }
  project(n: number, e: number, z: number): [number, number] {
    const dx = e - this.e,
      dy = n - this.n;
    return [
      this.w / 2 + (dx * this.cb - dy * this.sb) * this.px,
      this.h / 2 - ((dx * this.sb + dy * this.cb) * this.cp + (z - this.z) * this.sp) * this.px,
    ];
  }
}

export class TerrainView extends MapCamera {
  declare canvas: HTMLCanvasElement;
  declare gl: WebGLRenderingContext;
  declare program: WebGLProgram;
  declare uniform: Record<string, WebGLUniformLocation | null>;
  declare points: WebGLBuffer;
  declare indices: WebGLBuffer;
  declare wood: WebGLBuffer;
  declare position: number;
  declare tint: number;
  declare uv: number;
  declare textures: Map<string, WebGLTexture>;
  declare count: number;
  declare treeCount: number;
  declare firstTree: number;
  /** scene.ts tags the view with the site it last loaded. */
  declare key?: string;
  constructor(canvas: HTMLCanvasElement, transparent = false) {
    super();
    this.canvas = canvas;
    const gl = canvas.getContext("webgl", { alpha: transparent, antialias: true });
    if (!gl) throw new Error("3D requires WebGL in this browser.");
    this.gl = gl;
    this.program = gl.createProgram();
    for (const [kind, source] of [
      [gl.VERTEX_SHADER, vertex],
      [gl.FRAGMENT_SHADER, fragment],
    ] as const) {
      const s = shader(gl, kind, source);
      gl.attachShader(this.program, s);
      gl.deleteShader(s);
    }
    gl.linkProgram(this.program);
    if (!gl.getProgramParameter(this.program, gl.LINK_STATUS))
      throw new Error(gl.getProgramInfoLog(this.program)!);
    gl.useProgram(this.program);
    this.uniform = {};
    for (const name of [
      "center",
      "angles",
      "scale",
      "basemap",
      "water",
      "showWater",
      "lens",
      "seconds",
      "sea",
      "vessel",
    ])
      this.uniform[name] = gl.getUniformLocation(this.program, name);
    this.points = gl.createBuffer();
    this.indices = gl.createBuffer();
    this.wood = gl.createBuffer();
    this.position = gl.getAttribLocation(this.program, "position");
    this.tint = gl.getAttribLocation(this.program, "tint");
    this.uv = gl.getAttribLocation(this.program, "uv");
    this.textures = new Map();
    gl.enable(gl.DEPTH_TEST);
    gl.clearColor(0.095, 0.14, 0.15, 1);
  }
  setSite(site: TerrainSite, withTrees = false) {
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
    ] as const) {
      const loc = gl.getAttribLocation(this.program, name);
      gl.enableVertexAttribArray(loc);
      gl.vertexAttribPointer(loc, count, gl.FLOAT, false, 20, offset);
    }
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, this.indices);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, indices, gl.STATIC_DRAW);
    this.count = indices.length;
    this.treeCount = 0;
    if (withTrees) {
      const { vertices: wood, first } = woodland(vertices, stride);
      gl.bindBuffer(gl.ARRAY_BUFFER, this.wood);
      gl.bufferData(gl.ARRAY_BUFFER, wood, gl.STATIC_DRAW);
      this.firstTree = first;
      this.treeCount = wood.length / 7 - first;
    }
  }
  texture(image: HTMLImageElement) {
    const gl = this.gl;
    if (!this.textures.has(image.src)) {
      const texture = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, texture);
      let source: HTMLImageElement | HTMLCanvasElement = image;
      const max = gl.getParameter(gl.MAX_TEXTURE_SIZE);
      if (image.width > max || image.height > max) {
        source = document.createElement("canvas");
        const k = max / Math.max(image.width, image.height);
        source.width = Math.round(k * image.width);
        source.height = Math.round(k * image.height);
        source.getContext("2d")!.drawImage(image, 0, 0, source.width, source.height);
      }
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, source);
      for (const p of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T])
        gl.texParameteri(gl.TEXTURE_2D, p, gl.CLAMP_TO_EDGE);
      for (const p of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER])
        gl.texParameteri(gl.TEXTURE_2D, p, gl.LINEAR);
      this.textures.set(image.src, texture);
    }
    return this.textures.get(image.src)!;
  }
  draw(base: HTMLImageElement, water: HTMLImageElement, showWater: boolean, camera: PerspectiveCamera | null = null) {
    const gl = this.gl,
      uni = this.uniform;
    gl.viewport(0, 0, this.canvas.width, this.canvas.height);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    if (!base.complete || !base.naturalWidth || !water.complete || !water.naturalWidth) return;
    for (const [i, img, loc] of [
      [0, base, uni.basemap],
      [1, water, uni.water],
    ] as const) {
      gl.activeTexture(gl.TEXTURE0 + i);
      gl.bindTexture(gl.TEXTURE_2D, this.texture(img));
      gl.uniform1i(loc, i);
    }
    gl.uniform3f(uni.center, this.e, this.n, this.z);
    gl.uniform4f(uni.angles, this.cb, this.sb, this.cp, this.sp);
    gl.uniform1f(uni.lens, camera ? 1.28 : 0);
    gl.uniform1f(uni.seconds, camera?.t || 0);
    gl.uniform1f(uni.sea, camera?.sea ? 1 + camera.state : 0);
    if (camera?.deck)
      gl.uniform4f(uni.vessel, camera.deck.e, camera.deck.n, Math.sin(camera.course), Math.cos(camera.course));
    gl.uniform2f(uni.scale, (2 * this.px) / this.w, camera ? this.w / this.h : (2 * this.px) / this.h);
    gl.uniform1f(uni.showWater, showWater ? 1 : 0);
    gl.vertexAttrib4f(this.tint, 0, 0, 0, 0);
    gl.drawElements(gl.TRIANGLES, this.count, gl.UNSIGNED_SHORT, 0);
    if (this.treeCount && camera && !camera.sea) {
      gl.bindBuffer(gl.ARRAY_BUFFER, this.wood);
      gl.vertexAttribPointer(this.position, 3, gl.FLOAT, false, 28, 0);
      gl.disableVertexAttribArray(this.uv);
      gl.enableVertexAttribArray(this.tint);
      gl.vertexAttribPointer(this.tint, 4, gl.FLOAT, false, 28, 12);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
      gl.depthMask(false);
      gl.drawArrays(gl.TRIANGLES, 0, this.firstTree);
      gl.depthMask(true);
      gl.disable(gl.BLEND);
      gl.drawArrays(gl.TRIANGLES, this.firstTree, this.treeCount);
      gl.disableVertexAttribArray(this.tint);
      gl.enableVertexAttribArray(this.uv);
      gl.bindBuffer(gl.ARRAY_BUFFER, this.points);
      gl.vertexAttribPointer(this.position, 3, gl.FLOAT, false, 20, 0);
    }
  }
}
