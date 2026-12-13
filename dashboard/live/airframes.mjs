// Small renderer for Kestrel's own Blender assets. Static geometry is batched once.
// The only moving nodes are rotors with a translated pivot and a known shaft axis.
export const models = {
  vbat: "V-BAT",
  xbat: "X-BAT",
  ghostx: "Ghost-X",
  bolt: "Bolt",
  mq9: "MQ-9 Reaper",
  mq1b: "MQ-1B Predator",
  mq8b: "MQ-8B Fire Scout",
  rq4b: "RQ-4B Global Hawk",
  rq7b: "RQ-7B Shadow",
  mq8c: "MQ-8C Fire Scout",
};
// Gallery artwork has no simulation profile. Only the hangar uses this combined list.
export const exhibits = {
  lucas: {
    name: "LUCAS",
    scene: "LUCAS",
    summary: "LUCAS came out of a U.S. effort to shorten drone development cycles. The project team presented it in the Pentagon courtyard in July 2025.",
  },
  x47b: {
    maker: "Northrop Grumman",
    name: "X-47B",
    scene: "X-47B",
    summary: "Northrop Grumman built the X-47B to study autonomous flight at sea. The U.S. Navy and industry team won the 2013 Collier Trophy for the project.",
  },
  neuron: {
    maker: "Dassault",
    name: "nEUROn",
    scene: "nEUROn",
    summary: "Dassault Aviation led teams from six European countries in developing this experimental aircraft. Its first flight took place in Istres, France, in 2012.",
  },
  shahed238: {
    name: "Shahed-238",
    scene: "Shahed-238",
    summary: "Iran presented the Shahed-238 at a university exhibition in Tehran in November 2023 as part of a showcase of its aerospace research.",
  },
  shahed136: {
    name: "Shahed-136",
    scene: "Shahed-136",
    summary: "The Shahed-136 is part of an Iranian drone family featured in Kyiv’s War Museum. Its 2023 exhibition documents the impact of the war on civilians in Ukraine.",
  },
  avenger: {
    maker: "General Atomics",
    name: "Avenger",
    scene: "Avenger",
    summary: "General Atomics uses the Avenger as a flying laboratory. Researchers test how autonomous flight software behaves outside the simulator.",
  },
  akinci: {
    name: "Bayraktar AKINCI",
    scene: "Bayraktar-Akinci",
    summary: "Baykar developed the AKINCI in Türkiye. During the 2023 earthquake relief effort, it provided aerial imagery from the affected region in the south.",
  },
  aksungur: {
    name: "TAI Aksungur",
    scene: "TAI-Aksungur",
    summary: "Turkish Aerospace developed the Aksungur. Türkiye’s forestry service uses it to spot wildfires early and help coordinate firefighting crews.",
  },
  mavic3: {
    name: "DJI Mavic 3",
    scene: "DJI-Mavic-3",
    group: "reusable",
    summary: "DJI designed the Mavic 3 for aerial photography and filmmaking. Its Hasselblad and telephoto cameras capture wide views and close-ups in one flight.",
  },
  evomax: {
    name: "Autel EVO Max",
    scene: "Autel-EVO-Max",
    group: "reusable",
    summary: "Autel Robotics makes the EVO Max series for field surveys and inspections. The 4T version shown here pairs visible and thermal imagery for work such as power line inspections.",
  },
};
export const hangarNames = {
  ...models,
  ...Object.fromEntries(Object.entries(exhibits).map(([id, item]) => [id, item.name])),
};
// Groups are a local gallery preference. Kestrel's repeatable simulation presets
// start in Reusable. Ungrouped exhibits stay visible in All.
export function hangarGroup(id, choices = {}) {
  const group = choices[id];
  if (group === "single" || group === "reusable" || group === "") return group;
  return Object.hasOwn(models, id) ? "reusable" : exhibits[id]?.group || "";
}
// The flag represents the lead developer's country, independent of the livery.
export const origins = {
  vbat: "us", xbat: "us", ghostx: "us", bolt: "us",
  mq9: "us", mq1b: "us", mq8b: "us", rq4b: "us", rq7b: "us", mq8c: "us",
  lucas: "us", x47b: "us", neuron: "fr", shahed238: "ir", shahed136: "ir",
  avenger: "us", akinci: "tr", aksungur: "tr", mavic3: "cn", evomax: "cn",
};
export const proxy = {
  vbat: "tailsitter",
  xbat: "tailsitter",
  bolt: "multirotor",
  ghostx: "multirotor",
  mq9: "vtol",
  mq1b: "vtol",
  mq8b: "multirotor",
  rq4b: "vtol",
  rq7b: "vtol",
  mq8c: "multirotor",
};
const spans = {
  vbat: 3.25,
  xbat: 3.67,
  bolt: 1.64,
  ghostx: 2.35,
  mq9: 3.9,
  mq1b: 4.1,
  mq8b: 2.82,
  rq4b: 4.94,
  rq7b: 3.16,
  mq8c: 2.82,
};
const vertex = `
attribute vec3 position,normal;
attribute vec4 finish;
uniform mat3 basis;
uniform vec3 offset,pivot,spin;
uniform vec2 scale;
uniform float perspective;
varying vec3 N;
varying vec4 paint;
vec3 rotate(vec3 p){
  vec3 axis = spin.x < -.5 ? vec3(0.,0.,-1.) : vec3(spin.x,1.-spin.x,0.);
  return p*spin.y + cross(axis,p)*spin.z + axis*dot(axis,p)*(1.-spin.y);
}
void main(){
  vec3 p = basis*(rotate(position)+pivot) + offset;
  N=basis*rotate(normal);
  paint=finish;
  if(perspective>0.) gl_Position=vec4(p.xy*scale,p.z*1.0005-.08,p.z);
  else gl_Position=vec4(p.xy*scale,p.z*.08,1.);
}`;
const fragment = `
precision highp float;
varying vec3 N;
varying vec4 paint;
void main(){
  vec3 n=normalize(N);
  vec3 l=normalize(vec3(.55,.88,-.46));
  float diffuse=max(0.,dot(n,l));
  float rim=pow(1.-abs(n.z),3.);
  float gloss=pow(max(0.,dot(n,normalize(l+vec3(0.,0.,-1.)))),mix(64.,10.,paint.a));
  float fill=max(0.,dot(n,normalize(vec3(-.78,.42,-.24))));
  vec3 light=vec3(.28,.32,.38)+.26*fill+vec3(1.04,.95,.84)*diffuse;
  vec3 c=paint.rgb*light+vec3(.23*gloss+.06*rim);
  gl_FragColor=vec4(pow(c,vec3(1./2.2)),1.);
}`;
export function decode(buffer) {
  const h = new DataView(buffer);
  if (h.getUint32(0, true) !== 0x46546c67 || h.getUint32(4, true) !== 2)
    throw Error("Expected a glTF 2 binary.");
  const length = h.getUint32(12, true),
    data = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 20, length)));
  function read(i) {
    const a = data.accessors[i],
      v = data.bufferViews[a.bufferView];
    const Type = { 5123: Uint16Array, 5125: Uint32Array, 5126: Float32Array }[a.componentType];
    if (!Type || v.byteStride) throw Error("Unsupported mesh data layout.");
    return new Type(
      buffer,
      28 + length + (v.byteOffset || 0) + (a.byteOffset || 0),
      a.count * (a.type === "SCALAR" ? 1 : 3)
    );
  }
  const groups = new Map();
  for (const node of data.nodes) {
    const rotor = node.name.startsWith("Rotor_"),
      name = rotor ? node.name : "Body";
    if (node.rotation || node.scale || node.matrix || node.children || (!rotor && node.translation))
      throw Error("Bake static node transforms before export.");
    if (!groups.has(name))
      groups.set(name, { name, pivot: node.translation || [0, 0, 0], vertices: [], indices: [] });
    const batch = groups.get(name);
    for (const prim of data.meshes[node.mesh].primitives) {
      const pos = read(prim.attributes.POSITION),
        normal = read(prim.attributes.NORMAL);
      const mat = data.materials[prim.material].pbrMetallicRoughness;
      const [r, g, b] = mat.baseColorFactor || [1, 1, 1],
        offset = batch.vertices.length / 10;
      for (let i = 0; i < pos.length; i += 3)
        batch.vertices.push(
          pos[i],
          pos[i + 1],
          pos[i + 2],
          normal[i],
          normal[i + 1],
          normal[i + 2],
          r,
          g,
          b,
          mat.roughnessFactor ?? 0.5
        );
      for (const index of read(prim.indices)) batch.indices.push(index + offset);
    }
  }
  return [...groups.values()].map((b) => {
    if (b.vertices.length / 10 > 65535) throw Error("Aircraft exceeds the 16-bit index limit.");
    return { ...b, vertices: new Float32Array(b.vertices), indices: new Uint16Array(b.indices) };
  });
}

function renderer() {
  const canvas = document.createElement("canvas");
  const gl = canvas.getContext("webgl", { alpha: true, antialias: true });
  if (!gl) throw Error("Aircraft previews need WebGL.");
  const program = gl.createProgram();
  for (const [kind, source] of [
    [gl.VERTEX_SHADER, vertex],
    [gl.FRAGMENT_SHADER, fragment],
  ]) {
    const shader = gl.createShader(kind);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(shader));
    gl.attachShader(program, shader);
    gl.deleteShader(shader);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
  gl.useProgram(program);
  gl.enable(gl.DEPTH_TEST);
  const uniforms = Object.fromEntries(
    ["basis", "offset", "pivot", "spin", "scale", "perspective"].map((s) => [
      s,
      gl.getUniformLocation(program, s),
    ])
  );
  const attributes = ["position", "normal", "finish"].map((s) => gl.getAttribLocation(program, s));
  const load = (target, data) => {
    const storage = gl.createBuffer();
    gl.bindBuffer(target, storage);
    gl.bufferData(target, data, gl.STATIC_DRAW);
    return storage;
  };
  const batches = new Map();
  function upload(name, buffer) {
    const parts = decode(buffer);
    batches.set(name, {
      points: previewPoints(parts),
      meshes: parts.map(({ vertices, indices, ...part }) => ({
        ...part,
        vertex: load(gl.ARRAY_BUFFER, vertices),
        index: load(gl.ELEMENT_ARRAY_BUFFER, indices),
        count: indices.length,
      })),
    });
  }
  function frame(id, basis, yaw, pitch, aspect) {
    const batch = batches.get(id);
    if (!batch) return null;
    const last = batch.frame;
    if (!last || last.yaw !== yaw || last.pitch !== pitch || last.aspect !== aspect) {
      batch.frame = { yaw, pitch, aspect, ...previewFrame(batch.points, basis, aspect) };
    }
    return batch.frame;
  }
  function draw(ctx, name, transform, offset, zoom, t, wing, w, h, perspective) {
    if (!batches.has(name) || gl.isContextLost()) return false;
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
    }
    gl.viewport(0, 0, w, h);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.uniformMatrix3fv(uniforms.basis, false, [
      ...transform(1, 0, 0),
      ...transform(0, 1, 0),
      ...transform(0, 0, 1),
    ]);
    gl.uniform3fv(uniforms.offset, offset);
    gl.uniform1f(uniforms.perspective, perspective ? 1 : 0);
    gl.uniform2f(uniforms.scale, zoom, (zoom * w) / h);
    for (const part of batches.get(name).meshes) {
      gl.bindBuffer(gl.ARRAY_BUFFER, part.vertex);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, part.index);
      attributes.forEach((loc, i) => {
        gl.enableVertexAttribArray(loc);
        gl.vertexAttribPointer(loc, i === 2 ? 4 : 3, gl.FLOAT, false, 40, i * 12);
      });
      const x = part.name.startsWith("Rotor_X");
      const spin = part.name !== "Body";
      const a = spin ? t * 11.3 * (part.name.includes("CCW") ? -1 : 1) : 0;
      gl.uniform3fv(uniforms.pivot, part.pivot);
      gl.uniform3f(uniforms.spin, x ? 1 : part.name.startsWith("Rotor_Y") ? -1 : 0, Math.cos(a), Math.sin(a));
      gl.drawElements(gl.TRIANGLES, part.count, gl.UNSIGNED_SHORT, 0);
    }
    ctx.drawImage(canvas, 0, 0);
    return true;
  }
  return { upload, draw, frame, hasRotors: (id) => batches.get(id)?.meshes.length > 1 };
}
let gpu;
const requests = new Map();
export const modelLoading = (id) => requests.get(id) === "loading";
export async function loadModels(onchange, catalogue = models) {
  gpu ??= renderer();
  await Promise.all(
    Object.keys(catalogue).map(async (id) => {
      if (requests.has(id)) return;
      requests.set(id, "loading");
      try {
        const r = await fetch("assets/aircraft/" + id + ".glb");
        if (!r.ok) throw Error("Unavailable aircraft model " + id);
        gpu.upload(id, await r.arrayBuffer());
        requests.set(id, "ready");
      } catch (error) {
        requests.delete(id); // Retry missing exhibits the next time the hangar opens.
        throw error;
      } finally {
        onchange(id);
      }
    })
  );
}
// Bound each spinning part by its full sweep. The camera stays still as the
// blades turn, even when a long blade would otherwise extend beyond the frame.
export function previewPoints(parts) {
  const points = [];
  for (const { name, pivot, vertices } of parts) {
    if (name === "Body") {
      for (let i = 0; i < vertices.length; i += 10) points.push(vertices[i], vertices[i + 1], vertices[i + 2]);
      continue;
    }
    const axis = { X: 0, Y: 2, Z: 1 }[name.split("_")[1]]; // Blender Z-up to glTF Y-up
    const u = (axis + 1) % 3,
      v = (axis + 2) % 3;
    let radius = 0,
      half = 0;
    for (let i = 0; i < vertices.length; i += 10) {
      radius = Math.max(radius, Math.hypot(vertices[i + u], vertices[i + v]));
      half = Math.max(half, Math.abs(vertices[i + axis]));
    }
    const sides = 48;
    radius /= Math.cos(Math.PI / sides);
    for (const h of [-half, half]) {
      const p = [...pivot];
      p[axis] += h;
      for (let i = 0; i < sides; i++) {
        const a = (2 * Math.PI * i) / sides;
        p[u] = pivot[u] + radius * Math.cos(a);
        p[v] = pivot[v] + radius * Math.sin(a);
        points.push(...p);
      }
    }
  }
  return new Float32Array(points);
}
export function previewFrame(vertices, basis, aspect) {
  const axes = [basis(1, 0, 0), basis(0, 1, 0), basis(0, 0, 1)];
  let left = Infinity,
    right = -Infinity,
    bottom = Infinity,
    top = -Infinity;
  for (let i = 0; i < vertices.length; i += 3) {
    const x = vertices[i],
      y = vertices[i + 1],
      z = vertices[i + 2];
    const u = axes[0][0] * x + axes[1][0] * y + axes[2][0] * z;
    const v = axes[0][1] * x + axes[1][1] * y + axes[2][1] * z;
    left = Math.min(left, u);
    right = Math.max(right, u);
    bottom = Math.min(bottom, v);
    top = Math.max(top, v);
  }
  return {
    offset: [-(left + right) / 2, -(bottom + top) / 2, 0],
    scale: 1.72 / Math.max(right - left, aspect * (top - bottom)),
  };
}

export function hasRotors(id) {
  return gpu?.hasRotors(id) ?? false;
}

export const studioAngles = [2.51, 0.55];

export function previewBasis(yaw, pitch) {
  const sn = Math.sin(yaw),
    cs = Math.cos(yaw),
    sp = Math.sin(pitch),
    cp = Math.cos(pitch);
  return (x, y, z) => [cs * z - sn * x, (x * cs + z * sn) * sp + y * cp, (x * cs + z * sn) * cp - y * sp];
}
export function previewModel(canvas, id, yaw = studioAngles[0], pitch = studioAngles[1], t = 0) {
  const basis = previewBasis(yaw, pitch);
  const ctx = canvas.getContext("2d"),
    { width: w, height: h } = canvas;
  ctx.clearRect(0, 0, w, h);
  const fit = gpu?.frame(id, basis, yaw, pitch, w / h);
  return !!fit && gpu.draw(ctx, id, basis, fit.offset, fit.scale, t, false, w, h, false);
}
export function pose([q, r, s, f], x, up, y) {
  const z = -up;
  return [
    (1 - 2 * (s * s + f * f)) * x + 2 * (r * s - q * f) * y + 2 * (r * f + q * s) * z,
    2 * (r * s + q * f) * x + (1 - 2 * (r * r + f * f)) * y + 2 * (s * f - q * r) * z,
    -2 * (r * f - q * s) * x - 2 * (s * f + q * r) * y - (1 - 2 * (r * r + s * s)) * z,
  ];
}
export function flightModel(ctx, a, t, eye, sn, cs, sp, cp) {
  const view = ([n, e, u]) => {
    const forward = n * cs + e * sn;
    return [e * cs - n * sn, forward * sp + u * cp, forward * cp - u * sp];
  };
  const basis = (...axis) => view(pose(a.attitude, ...axis));
  return gpu?.draw(
    ctx,
    a.model,
    basis,
    view(a.p.map((v, i) => v - eye[i])),
    1.28,
    a.outcome === "flying" ? t : 0,
    a.wing,
    ctx.canvas.width,
    ctx.canvas.height,
    true
  );
}

let symbol;
export function mapModel(ctx, a, x, y, t, scene, selected) {
  if (!gpu) return false;
  if (!symbol) symbol = document.createElement("canvas");
  const size = selected ? 60 : 43;
  symbol.width = symbol.height = 104;
  const basis = (...axis) => {
    const [n, e, z] = pose(a.attitude, ...axis);
    const front = e * scene.sb + n * scene.cb;
    return [e * scene.cb - n * scene.sb, front * scene.cp + z * scene.sp, front * scene.sp - z * scene.cp];
  };
  const c = symbol.getContext("2d");
  if (
    !gpu.draw(
      c,
      a.model,
      basis,
      [0, 0, 0],
      1.85 / spans[a.model],
      a.outcome === "flying" ? t : 0,
      a.wing,
      104,
      104,
      false
    )
  )
    return false;
  ctx.save();
  ctx.shadowColor = "#080b0c";
  ctx.shadowOffsetY = 2;
  ctx.shadowBlur = 4;
  ctx.drawImage(symbol, x - size / 2, y - size / 2, size, size);
  ctx.restore();
  return true;
}
