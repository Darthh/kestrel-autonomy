// What the V-BAT's mission adds to the picture: a Buk launcher, the rocket that hits it, and the scorched earth after that.
import { launcher } from "./buk.ts";
import { Shape } from "./shapes.ts";
import type { Paint } from "./shapes.ts";
import type { Program } from "./beam-scene.ts";
import type { Flight, Plains } from "./pilot-model.ts";

/** m/s of the rocket on its last stretch, how steeply it comes down in radians, and where from: launchers stand far to the west.
 *  The real one is about five times as fast, too quick to see. It is also drawn twice as large as it is. */
const FAST = 150,
  DIVE = 1.08,
  FROM = -1.2;
/** Seconds that the rocket is in the picture, and that its trail stays. */
const SEEN = 9,
  TRAIL = 3;

export const thingVertex = `
layout(location=0) in vec3 position;
layout(location=1) in vec3 normal;
layout(location=2) in vec4 finish;
uniform mat3 body;
uniform vec3 place;
out vec3 world, facing, own, side;
out vec4 paint;
void main() {
  own = position;
  side = normal;
  world = place+body*position;
  facing = body*normal;
  paint = finish;
  gl_Position = project(world);
}`;
export const thingFragment = `
in vec3 world, facing, own, side; // the last two as the model has them
in vec4 paint;
uniform float burnt;
out vec4 color;
void main() {
  if (casting!=0) return;
  vec3 n = normalize(facing), v = normalize(eye-world);
  if (dot(n,v)<0.) n = -n;
  // Look at each side straight on, so that patterns do not smear.
  vec3 to = abs(side);
  vec2 flat2 = to.y>max(to.x,to.z) ? own.xz : to.x>to.z ? own.zy : own.xy;
  float near = 1.-smoothstep(40.,260.,seen(world));
  float dirt = noise(flat2*3.7+own.z)*.5+noise(flat2*13.+own.y*9.)*.5, fine = noise(flat2*41.);
  vec3 base = paint.rgb;
  float green = step(.095,paint.g-paint.b);
  // Three colours in patches with sprayed edges, then seams, rivets and worn edges.
  float patchy = noise(own.xz*.62+own.y*.5+3.)*.65+noise(own.xz*1.45+own.y*1.1+9.)*.35;
  base = mix(base,mix(vec3(.45,.40,.28),vec3(.115,.125,.095),step(.5,noise(own.xz*.31+own.y*.4+21.))),green*(smoothstep(.55,.585,patchy)));
  vec2 plate = flat2/vec2(.93,.62), seam = abs(fract(plate)-.5)*vec2(.93,.62), soft = fwidth(flat2)+.004;
  float line = max(smoothstep(.465-soft.x,.465,seam.x),smoothstep(.31-soft.y,.31,seam.y));
  base *= 1.-.32*green*near*line;
  vec2 stud = vec2(abs(seam.x-.43),abs(fract(flat2.y/.155)-.5)*.155);
  base *= 1.-.3*green*near*(1.-smoothstep(.008,.016,length(stud)))*(1.-smoothstep(.004,.02,soft.x));
  base = mix(base,vec3(.42,.41,.38),green*near*.55*smoothstep(.74,.86,dirt*.75+fine*.25));
  // Mud up to the mudguards, dust on what lies flat, and rust round the louvres.
  float mud = (1.-smoothstep(.35,1.25,own.y+.5*(dirt-.5)));
  base = mix(base,vec3(.27,.215,.15)*(.7+.6*fine),mud*.62);
  base = mix(base,vec3(.46,.42,.33),.2*max(0.,side.y)*smoothstep(.35,.7,dirt));
  base = mix(base,vec3(.3,.17,.09),step(.9,paint.a)*.4*smoothstep(.5,.75,dirt));
  base *= .82+.36*dirt;
  // The sky does not reach under the hull, the frame or between the wheels.
  base *= mix(.42,1.,smoothstep(.1,1.05,own.y+.6*max(0.,side.y)));
  vec3 ash = mix(vec3(.035,.032,.03),vec3(.22,.15,.11),smoothstep(.5,.8,dirt));
  base = mix(base,ash,burnt*.95);
  // Paint has a dull sheen, and what burns glows in its cracks.
  float gloss = pow(max(0.,dot(n,normalize(sun+v))),24.)*(1.-burnt);
  vec3 rgb = shine(base,world,n)+flash(base,world,n)+.16*gloss*sunlight()*lit(world,n);
  rgb += burnt*blast.w*vec3(1.6,.42,.07)*smoothstep(.63,.8,noise(world.xy*2.3+seconds*.3)*.6+noise(world.xz*5.1-seconds*.5)*.4);
  if (ir>.5) color = vec4(vec3(mix(paint.a,.9,burnt)+.06*n.z-.12*mud*(1.-burnt)+.06*(dirt-.5)),1.);
  else color = vec4(air(rgb,world),1.);
}`;

// Flat on the ground: where the launcher keeps out the sky's light, then the scorched earth.
export const markVertex = `
uniform vec3 place;
uniform vec4 spread; // half its width, nothing, how dark, and how hot
out vec2 at;
out vec3 world;
const vec2 corners[6] = vec2[6](vec2(-1,-1),vec2(1,-1),vec2(1,1),vec2(-1,-1),vec2(1,1),vec2(-1,1));
void main() {
  at = corners[gl_VertexID];
  vec2 p = place.xy+at*spread.x;
  world = vec3(p,ground(p)+.1);
  gl_Position = project(world);
}`;
export const markFragment = `
in vec2 at;
in vec3 world;
uniform vec4 spread;
out vec4 color;
void main() {
  // Soot and earth thrown out in streaks.
  float turn = atan(at.y,at.x), streak = noise(vec2(turn*7.+40.,length(at)*1.6))*.7+noise(vec2(turn*23.+90.,length(at)*3.))*.3;
  float r = length(at)+spread.w*.75*(streak-.5)+.2*(noise(world.xy*1.7)-.5);
  vec3 soil = mix(vec3(.03,.028,.026),vec3(.12,.095,.07),smoothstep(.1,.7,r)*noise(world.xy*3.1));
  vec3 rgb = shine(soil,world,vec3(0.,0.,1.))+flash(soil,world,vec3(0.,0.,1.))*.5;
  color = vec4(ir>.5 ? vec3(spread.w*.8) : air(rgb,world),(1.-smoothstep(.3,.95,r))*spread.z);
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
  float body = noise(world.xy*.35+world.z*.5)*.6+noise(world.xz*1.3)*.4;
  float a = smoothstep(0.,.7,1.-abs(at.y)+.9*(body-.5))*(1.-at.x)*(1.-smoothstep(0.,${TRAIL}.,since));
  vec3 rgb = vec3(.86)*(skylight()+.75*sunlight()*(.6+.4*at.y));
  color = vec4(ir>.5 ? vec3(.75) : air(rgb,world),a*.8);
}`;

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

interface Mesh {
  vao: WebGLVertexArrayObject;
  count: number;
}
type Use = (p: Program) => void;
export class TargetScene {
  declare gl: WebGL2RenderingContext;
  declare programs: Record<"thing" | "mark" | "trail", Program>;
  declare buk: Mesh & { hull: number; bare: number };
  declare rocket: Mesh;
  declare bare: WebGLVertexArrayObject;
  constructor(gl: WebGL2RenderingContext, programs: TargetScene["programs"]) {
    Object.assign(this, { gl, programs });
    const { data, ...parts } = launcher();
    this.buk = { ...this.mesh(data), ...parts };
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
  /** The way the rocket comes, from the launcher up. */
  static way = [Math.sin(FROM) * Math.cos(DIVE), Math.cos(FROM) * Math.cos(DIVE), Math.sin(DIVE)];
  /** What is solid: the launcher, and the rocket on its last kilometres. */
  solid(f: Flight<Plains>, use: Use) {
    const { gl, programs } = this,
      { thing } = programs,
      strike = f.strike!,
      left = strike.left(f);
    use(thing);
    const put = (vao: WebGLVertexArrayObject, first: number, end: number, place: number[], ahead: number[]) => {
      // Model axes in the world: ahead, up and to the right.
      const flat = Math.hypot(ahead[0], ahead[1]),
        right = [ahead[1] / flat, -ahead[0] / flat, 0],
        up = [right[1] * ahead[2], -right[0] * ahead[2], right[0] * ahead[1] - right[1] * ahead[0]];
      gl.uniformMatrix3fv(thing.at("body"), false, [...ahead, ...up, ...right]);
      gl.uniform3fv(thing.at("place"), place);
      gl.bindVertexArray(vao);
      gl.drawArrays(gl.TRIANGLES, first, end - first);
    };
    const z = f.terrain.ground(strike.x, strike.y);
    gl.uniform1f(thing.at("burnt"), left <= 0 ? 1 : 0);
    // It stands along the slope of the ground.
    const { buk } = this,
      [s, c] = [Math.sin(strike.yaw), Math.cos(strike.yaw)],
      rise = (f.terrain.ground(strike.x + 3 * s, strike.y + 3 * c) - f.terrain.ground(strike.x - 3 * s, strike.y - 3 * c)) / 6,
      ahead = [s, c, rise].map((v) => v / Math.hypot(1, rise));
    put(buk.vao, 0, buk.hull, [strike.x, strike.y, z - (left <= 0 ? 0.12 : 0)], ahead);
    if (left <= 0) {
      // The hit lifts the turret off its ring, and the missiles are gone.
      const turn = strike.yaw + 0.7;
      put(buk.vao, buk.hull, buk.bare, [strike.x + 0.5, strike.y - 0.4, z - 0.75], [Math.sin(turn) * 0.94, Math.cos(turn) * 0.94, -0.34]);
      return;
    }
    put(buk.vao, buk.hull, buk.count, [strike.x, strike.y, z], ahead);
    if (left > SEEN) return;
    gl.uniform1f(thing.at("burnt"), 0);
    put(this.rocket.vao, 0, this.rocket.count, TargetScene.way.map((v, i) => [strike.x, strike.y, z + 1][i] + v * FAST * left), TargetScene.way.map((v) => -v));
  }
  /** Darken the earth round a place. Blending is on. */
  scorch(place: number[], spread: number[], use: Use) {
    const { gl } = this,
      { mark } = this.programs;
    // Alpha stays as it is: the camera reads from it what a surface is made of.
    gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ZERO, gl.ONE);
    gl.bindVertexArray(this.bare);
    use(mark);
    gl.uniform3fv(mark.at("place"), place);
    gl.uniform4fv(mark.at("spread"), spread);
    gl.drawArrays(gl.TRIANGLES, 0, 6);
  }
  /** What one sees through: scorched earth and the trail. Blending is on. */
  sheer(f: Flight<Plains>, use: Use) {
    const { gl, programs } = this,
      { trail } = programs,
      strike = f.strike!,
      since = -strike.left(f),
      hit = since >= 0,
      place = [strike.x, strike.y, f.terrain.ground(strike.x, strike.y)];
    this.scorch(place, hit ? [19, 0, 0.92, 1] : [5.8, 0, 0.6, 0.35], use);
    if (since > -SEEN && since < TRAIL) {
      use(trail);
      const away = FAST * Math.max(0, -since);
      gl.uniform3fv(trail.at("place"), place.map((v, i) => v + TargetScene.way[i] * (away + 8)));
      gl.uniform3fv(trail.at("along"), TargetScene.way.map((v) => v * 420));
      gl.uniform1f(trail.at("since"), since);
      gl.drawArrays(gl.TRIANGLES, 0, 6);
    }
  }
}
