// What the V-BAT's mission adds to the picture: a Buk launcher, the rocket that hits it, and the fire and smoke after that.
import { Shape } from "./shapes.ts";
import type { Paint } from "./shapes.ts";
import type { Flight, Plains } from "./pilot-model.ts";

/** m/s of the rocket on its last stretch, how steeply it comes down in radians, and where from: launchers stand far to the west.
 *  The real one is about twice as fast, too quick to see. It is also drawn twice as large as it is. */
const FAST = 430,
  DIVE = 1.08,
  FROM = -1.2;
/** Seconds that the rocket is in the picture, and that its trail stays. */
const SEEN = 9,
  TRAIL = 3;
/** Puffs of fire, dust and smoke. */
const PUFFS = 190;

export const thingVertex = `
layout(location=0) in vec3 position;
layout(location=1) in vec3 normal;
layout(location=2) in vec4 finish;
uniform mat3 body;
uniform vec3 place;
out vec3 world, facing;
out vec4 paint;
void main() {
  world = place+body*position;
  facing = body*normal;
  paint = finish;
  gl_Position = project(world);
}`;
export const thingFragment = `
in vec3 world, facing;
in vec4 paint;
uniform float burnt;
out vec4 color;
void main() {
  vec3 n = normalize(facing), v = normalize(eye-world);
  if (dot(n,v)<0.) n = -n;
  float dirt = noise(world.xy*3.7+world.z*5.)*.5+noise(world.xy*13.)*.5;
  vec3 rgb = paint.rgb*(.78+.44*dirt)*(.42+.2*n.z+.8*max(0.,dot(n,sun)));
  rgb = mix(rgb,vec3(.05,.045,.04)*(.6+dirt),burnt*.92);
  if (ir>.5) color = vec4(vec3(mix(paint.a,.9,burnt)+.05*n.z),1.);
  else color = vec4(air(rgb,world),1.);
}`;

// Flat on the ground: the launcher's shadow, then the scorched earth.
export const markVertex = `
uniform vec3 place;
uniform vec4 spread; // half its width, how far it lies towards the shadow, and how high
out vec2 at;
out vec3 world;
const vec2 corners[6] = vec2[6](vec2(-1,-1),vec2(1,-1),vec2(1,1),vec2(-1,-1),vec2(1,1),vec2(-1,1));
void main() {
  at = corners[gl_VertexID];
  vec2 p = place.xy+at*spread.x-sun.xy*spread.y;
  world = vec3(p,ground(p)+.12);
  gl_Position = project(world);
}`;
export const markFragment = `
in vec2 at;
in vec3 world;
uniform vec4 spread;
out vec4 color;
void main() {
  float r = length(at)+.25*(noise(world.xy*1.7)-.5);
  color = vec4(ir>.5 ? vec3(spread.w*.8) : vec3(.05,.048,.04),(1.-smoothstep(.35,.95,r))*spread.z);
}`;

// Puffs that face the camera. Which one it is, and how long ago the hit was, say all there is to know about each.
export const puffVertex = `
uniform vec3 place;
uniform float since;
uniform vec2 drift;
out vec2 at;
out vec4 tone; // colour and opacity
out float hot;
out vec3 world;
const vec2 corners[6] = vec2[6](vec2(-1,-1),vec2(1,-1),vec2(1,1),vec2(-1,-1),vec2(1,1),vec2(-1,1));
void main() {
  float i = float(gl_InstanceID), a = hash(vec3(i,1.,7.)), b = hash(vec3(i,2.,7.)), c = hash(vec3(i,3.,7.));
  vec3 off;
  float size, age = since;
  hot = 0.;
  tone = vec4(0.);
  if (i<34.) {
    // The burst, then two more as the missiles on the launcher go up.
    age -= i<18. ? 0. : i<26. ? 1.3 : 2.6;
    float life = 1.1+a, k = age/life;
    off = vec3(cos(b*6.283),sin(b*6.283),.35+1.3*c)*(3.+15.*(1.-exp(-age*3.4)))*(.4+.6*a);
    size = (2.+9.*sqrt(max(0.,k)))*(.7+.6*c);
    hot = 1.-smoothstep(.35,1.,k);
    tone = vec4(mix(vec3(.16,.14,.12),mix(vec3(1.,.42,.08),vec3(1.,.93,.7),1.-smoothstep(0.,.45,k)),hot),k<0.||k>1. ? 0. : 1.-smoothstep(.55,1.,k));
  } else if (i<64.) {
    // Dust thrown out along the ground.
    float life = 5.+3.*a, k = age/life;
    off = vec3(cos(b*6.283),sin(b*6.283),.09+.12*c)*(5.+34.*(1.-exp(-age*1.5)))*(.6+.4*a);
    size = 4.+10.*max(0.,k);
    tone = vec4(.50,.45,.36,k<0.||k>1. ? 0. : .42*(1.-k));
  } else {
    // The fire feeds a column of smoke for as long as one looks.
    float life = 46., n = float(${PUFFS})-64., born = (i-64.)/n*life;
    age = since-.8-born;
    if (age<0.) { gl_Position = vec4(2.,2.,2.,1.); return; }
    age = mod(age,life);
    float k = age/life;
    off = vec3((vec2(a,b)-.5)*(2.+10.*k)+drift*age*.8,1.+4.6*age*(1.-.38*k));
    size = 1.6+19.*pow(k,.72)*(.75+.5*c);
    hot = (1.-smoothstep(.0,.05,k))*step(.35,a);
    tone = vec4(mix(vec3(.085,.08,.078)+.24*k,vec3(1.,.5,.12),hot),.72*(1.-smoothstep(.25,1.,k)));
  }
  at = corners[gl_VertexID];
  if (tone.a<=0.) { gl_Position = vec4(2.,2.,2.,1.); return; }
  world = place+off+vec3(axes[0])*at.x*size+vec3(axes[1])*at.y*size;
  world.z = max(world.z,place.z+.05);
  gl_Position = project(world);
}`;
export const puffFragment = `
in vec2 at;
in vec4 tone;
in float hot;
in vec3 world;
out vec4 color;
void main() {
  float lump = noise(world.xy*.21+world.z*.17)*.6+noise(world.xz*.63+world.y*.4)*.4;
  float body = 1.-smoothstep(.25,1.,length(at)+.7*(lump-.5));
  vec3 lit = mix(tone.rgb*(.75+.5*at.y*.5+.5*lump),tone.rgb*(1.1+.5*lump),hot);
  color = vec4(ir>.5 ? vec3(mix(.34,1.,hot)) : air(lit,world),body*tone.a);
}`;

// The rocket's trail: a strip between two points that faces the camera.
export const trailVertex = `
uniform vec3 place, along;
uniform float since;
out vec2 at;
out vec3 world;
const vec2 corners[6] = vec2[6](vec2(0,-1),vec2(1,-1),vec2(1,1),vec2(0,-1),vec2(1,1),vec2(0,1));
void main() {
  at = corners[gl_VertexID];
  vec3 p = place+along*at.x, side = normalize(cross(along,p-eye));
  world = p+side*at.y*(.5+2.2*at.x+max(0.,since)*1.4);
  gl_Position = project(world);
}`;
export const trailFragment = `
in vec2 at;
in vec3 world;
uniform float since;
out vec4 color;
void main() {
  float a = (1.-at.y*at.y)*(1.-at.x)*(1.-smoothstep(0.,${TRAIL}.,since))*(.65+.5*noise(world.xy*.2+world.z*.3));
  color = vec4(ir>.5 ? vec3(.75) : vec3(.95,.95,.93),a*.8);
}`;

const OLIVE: Paint = [0.33, 0.37, 0.24, 0.62],
  DEEP: Paint = [0.24, 0.28, 0.18, 0.6],
  BLACK: Paint = [0.09, 0.09, 0.09, 0.72],
  RADOME: Paint = [0.52, 0.53, 0.42, 0.66],
  MISSILE: Paint = [0.6, 0.62, 0.55, 0.5],
  TIP: Paint = [0.78, 0.76, 0.7, 0.5],
  ENGINE: Paint = [0.17, 0.17, 0.15, 1];
/** The 9A310 launcher of the Buk: 9.3 m long and 3.3 m wide on tracks, its radar in front and four missiles on top. */
export function launcher() {
  const s = new Shape();
  // Hull, its sloped nose, the cab's hatches, and the engine deck at the back.
  s.box([-4.4, 3.7], [0.75, 1.75], [-1.45, 1.45], OLIVE, [0.5, 0.15, 0.08]);
  s.box([3.2, 4.65], [0.6, 1.35], [-1.4, 1.4], OLIVE, [1.1, 0, 0.1]);
  s.box([2.2, 3.1], [1.75, 1.95], [-1.1, -0.3], DEEP);
  s.box([2.2, 3.1], [1.75, 1.95], [0.3, 1.1], DEEP);
  s.box([-4.3, -2.4], [1.75, 1.95], [-1.2, 1.2], ENGINE);
  for (const z of [-1, 1]) {
    // Tracks with six wheels, a drive sprocket and an idler, under a skirt.
    s.box([-4.1, 3.9], [0.02, 0.2], [z * 1.63 - 0.24, z * 1.63 + 0.24], BLACK);
    s.box([-4.3, 4.1], [0.88, 1.02], [z * 1.63 - 0.24, z * 1.63 + 0.24], BLACK);
    for (let k = 0; k < 6; k++) s.bar([-3.2 + 1.27 * k, 0.45, z * 1.4], [-3.2 + 1.27 * k, 0.45, z * 1.82], 0.38, DEEP, 0.38, 12);
    for (const x of [-4.2, 4]) s.bar([x, 0.62, z * 1.4], [x, 0.62, z * 1.82], 0.33, BLACK, 0.33, 10);
    s.box([-4.3, 4], [1.02, 1.3], [z * 1.64 - 0.05, z * 1.64 + 0.05], OLIVE);
  }
  // Turret, and the drum of the Fire Dome radar over the nose.
  s.bar([0, 1.75, 0], [0, 1.95, 0], 1.35, DEEP, 1.35, 18);
  s.box([-2.3, 1.9], [1.95, 2.75], [-1.05, 1.05], OLIVE, [0.35, 0.2, 0.12]);
  s.bar([1.5, 2.55, 0], [2.7, 2.55, 0], 0.72, OLIVE, 0.78, 16);
  s.bar([2.7, 2.55, 0], [3.15, 2.55, 0], 0.78, RADOME, 0.38, 16);
  s.box([-0.6, 0.5], [2.75, 3.05], [0.55, 1], DEEP);
  // Four missiles side by side on their rails, raised by 20 degrees.
  const [c, d] = [Math.cos(0.35), Math.sin(0.35)],
    at = (x: number, y: number, z: number) => [-2 + x * c - y * d, 2.95 + x * d + y * c, z];
  for (const z of [-1.26, -0.42, 0.42, 1.26]) {
    s.bar(at(-0.4, -0.28, z), at(4.2, -0.28, z), 0.1, DEEP, 0.1, 4);
    s.bar(at(-0.9, 0, z), at(3.55, 0, z), 0.2, MISSILE, 0.2, 10);
    s.bar(at(3.55, 0, z), at(4.65, 0, z), 0.2, TIP, 0.02, 10);
    for (const [y, w] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      s.face([at(-0.8, 0.2 * y, z + 0.2 * w), at(1.7, 0.2 * y, z + 0.2 * w), at(0.6, 0.42 * y, z + 0.42 * w), at(-0.5, 0.42 * y, z + 0.42 * w)], MISSILE);
      s.face([at(-0.95, 0.2 * y, z + 0.2 * w), at(-0.5, 0.2 * y, z + 0.2 * w), at(-0.7, 0.5 * y, z + 0.5 * w), at(-0.95, 0.5 * y, z + 0.5 * w)], DEEP);
    }
  }
  for (const z of [-0.9, 0.9]) s.bar([-2.2, 2.6, z], [-2.6, 4.4, z], 0.02, BLACK, 0.01, 4);
  return new Float32Array(s.data);
}
/** The HIMARS rocket, nose at the origin: 3.94 m long and 0.23 m wide, here twice that. */
function rocket() {
  const s = new Shape(),
    body: Paint = [0.5, 0.52, 0.44, 0.95];
  s.bar([-7.9, 0, 0], [-1.3, 0, 0], 0.23, body, 0.23, 10);
  s.bar([-1.3, 0, 0], [0, 0, 0], 0.23, body, 0.02, 10);
  for (const [y, z] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
    s.face([[-7.9, 0.2 * y, 0.2 * z], [-6.9, 0.2 * y, 0.2 * z], [-7.4, 0.95 * y, 0.95 * z], [-7.9, 0.95 * y, 0.95 * z]], body);
    s.face([[-1.9, 0.2 * y, 0.2 * z], [-1.4, 0.2 * y, 0.2 * z], [-1.7, 0.6 * y, 0.6 * z], [-1.9, 0.6 * y, 0.6 * z]], body);
  }
  return new Float32Array(s.data);
}

interface Program {
  program: WebGLProgram;
}
interface Mesh {
  vao: WebGLVertexArrayObject;
  count: number;
}
export class TargetScene {
  declare gl: WebGL2RenderingContext;
  declare programs: Record<"thing" | "mark" | "puff" | "trail", Program>;
  declare buk: Mesh;
  declare rocket: Mesh;
  declare bare: WebGLVertexArrayObject;
  places = new Map<WebGLProgram, Map<string, WebGLUniformLocation | null>>();
  constructor(gl: WebGL2RenderingContext, programs: TargetScene["programs"]) {
    Object.assign(this, { gl, programs });
    this.buk = this.mesh(launcher());
    this.rocket = this.mesh(rocket());
    this.bare = gl.createVertexArray();
  }
  private mesh(vertices: Float32Array<ArrayBuffer>): Mesh {
    const { gl } = this,
      vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, vertices, gl.STATIC_DRAW);
    for (const [slot, size, offset] of [[0, 3, 0], [1, 3, 12], [2, 4, 24]]) {
      gl.enableVertexAttribArray(slot);
      gl.vertexAttribPointer(slot, size, gl.FLOAT, false, 40, offset);
    }
    return { vao, count: vertices.length / 10 };
  }
  private at({ program }: Program, name: string) {
    let known = this.places.get(program);
    if (!known) this.places.set(program, (known = new Map()));
    if (!known.has(name)) known.set(name, this.gl.getUniformLocation(program, name));
    return known.get(name)!;
  }
  /** The way the rocket comes, from the launcher up. */
  static way = [Math.sin(FROM) * Math.cos(DIVE), Math.cos(FROM) * Math.cos(DIVE), Math.sin(DIVE)];
  /** What is solid: the launcher, and the rocket on its last kilometres. */
  solid(f: Flight<Plains>, use: (p: Program) => void) {
    const { gl, programs } = this,
      { thing } = programs,
      strike = f.strike!,
      left = strike.left(f);
    use(thing);
    const put = ({ vao, count }: Mesh, place: number[], ahead: number[]) => {
      // Model axes in the world: ahead, up and to the right.
      const flat = Math.hypot(ahead[0], ahead[1]),
        right = [ahead[1] / flat, -ahead[0] / flat, 0],
        up = [right[1] * ahead[2], -right[0] * ahead[2], right[0] * ahead[1] - right[1] * ahead[0]];
      gl.uniformMatrix3fv(this.at(thing, "body"), false, [...ahead, ...up, ...right]);
      gl.uniform3fv(this.at(thing, "place"), place);
      gl.bindVertexArray(vao);
      gl.drawArrays(gl.TRIANGLES, 0, count);
    };
    const z = f.terrain.ground(strike.x, strike.y);
    gl.uniform1f(this.at(thing, "burnt"), left <= 0 ? 1 : 0);
    put(this.buk, [strike.x, strike.y, z], [Math.sin(strike.yaw), Math.cos(strike.yaw), 0]);
    if (left <= 0 || left > SEEN) return;
    gl.uniform1f(this.at(thing, "burnt"), 0);
    put(this.rocket, TargetScene.way.map((v, i) => [strike.x, strike.y, z + 1][i] + v * FAST * left), TargetScene.way.map((v) => -v));
  }
  /** What one sees through: the shadow, scorched earth, fire, smoke and the trail. Blending is on. */
  sheer(f: Flight<Plains>, use: (p: Program) => void) {
    const { gl, programs } = this,
      { mark, puff, trail } = programs,
      strike = f.strike!,
      since = -strike.left(f),
      hit = since >= 0,
      place = [strike.x, strike.y, f.terrain.ground(strike.x, strike.y)];
    gl.bindVertexArray(this.bare);
    use(mark);
    gl.uniform3fv(this.at(mark, "place"), place);
    gl.uniform4f(this.at(mark, "spread"), hit ? 13 : 5.5, hit ? 0 : 2.2, hit ? 0.8 : 0.55, hit ? 1 : 0.45);
    gl.drawArrays(gl.TRIANGLES, 0, 6);
    if (since > -SEEN && since < TRAIL) {
      use(trail);
      const away = FAST * Math.max(0, -since);
      gl.uniform3fv(this.at(trail, "place"), place.map((v, i) => v + TargetScene.way[i] * (away + 8)));
      gl.uniform3fv(this.at(trail, "along"), TargetScene.way.map((v) => v * 900));
      gl.uniform1f(this.at(trail, "since"), since);
      gl.drawArrays(gl.TRIANGLES, 0, 6);
    }
    if (!hit) return;
    use(puff);
    gl.uniform3fv(this.at(puff, "place"), place);
    gl.uniform1f(this.at(puff, "since"), since);
    gl.uniform2f(this.at(puff, "drift"), 1.5 + f.windX, 0.6 + f.windY);
    gl.drawArraysInstanced(gl.TRIANGLES, 0, 6, PUFFS);
  }
}
