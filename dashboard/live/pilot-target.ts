// What the V-BAT's mission adds to the picture: a Buk launcher, the rocket that hits it, and the fire and smoke after that.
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
/** Glowing splinters. */
const SPARKS = 110;
/** m/s at which the smoke rises, and metres to where it has thinned out. */
const RISE = 4.8,
  HEIGHT = 125;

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

// Fire, smoke and dust fill a box round the launcher, made from vertex numbers alone. Each pixel looks through it. All in metres from
// the launcher.
export const fireVertex = `
uniform vec3 place;
uniform float since;
uniform vec2 drift;
out vec3 world;
flat out vec3 low, high;
void main() {
  float top = min(${HEIGHT}.,30.+6.*since);
  vec2 lean = drift*top/${RISE};
  low = vec3(min(vec2(-38.),lean-30.),0.);
  high = vec3(max(vec2(38.),lean+30.),top);
  int face = gl_VertexID/6, k = gl_VertexID%6;
  float way = face<3 ? 1. : -1.;
  vec3 c = vec3(way,way*(k==1||k==2||k==4 ? 1. : -1.),k==2||k==4||k==5 ? 1. : -1.);
  c = (face%3==0 ? c : face%3==1 ? c.zxy : c.yzx)*.5+.5;
  world = place+mix(low,high,c);
  gl_Position = project(world);
}`;
export const fireFragment = `
in vec3 world;
flat in vec3 low, high;
uniform vec3 place;
uniform float since;
uniform vec2 drift;
out vec4 color;
float lump(vec3 p) {
  vec3 i = floor(p), f = p-i;
  f *= f*(3.-2.*f);
  vec2 q = i.xy+f.xy+vec2(37.,17.)*i.z;
  return mix(textureLod(grain,(q+.5)/256.,0.).r,textureLod(grain,(q+vec2(37.,17.)+.5)/256.,0.).r,f.z);
}
float billow(vec3 p) { return lump(p)*.52+lump(p*2.3+5.)*.28+lump(p*5.1+11.)*.2; }
// How thick the soot and the dust are at a point, and how hot it is there.
vec3 cloud(vec3 p) {
  vec3 sum = vec3(0.);
  if (since<8.) {
    // The burst, then two more as the missiles on the launcher go up.
    float lumps = billow(vec3(p.xy,p.z-since*5.)*.19);
    for (int i=0;i<3;i++) {
      float age = since-(i==0 ? 0. : i==1 ? 1.3 : 2.6), big = i==0 ? 1. : i==1 ? .5 : .62;
      if (age<=0. || age>5.4) continue;
      float grown = 1.-exp(-age*3.4), r = big*(3.+14.*grown+1.5*age);
      vec3 c = vec3((i==0 ? vec2(0.) : i==1 ? vec2(4.,-2.) : vec2(-3.,3.))+drift*age*.6,big*(2.+9.*grown)+2.9*age);
      float body = 1.-length((p-c)*vec3(1.,1.,1.12))/r+(lumps-.5)*1.5;
      float fade = 1.-smoothstep(2.4,5.4,age);
      sum.x += smoothstep(.0,.3,body)*fade;
      sum.z = max(sum.z,smoothstep(.08,.75,body+.25*exp(-age*2.))*exp(-age*.85)*1.7);
    }
    // Dust runs out along the ground.
    float grown = 1.-exp(-since*1.5), ring = 5.+24.*grown, away = length(p.xy);
    float body = 1.-length(vec2((away-ring)/(5.+6.*grown),p.z/(1.5+4.5*grown)))+(lumps-.5)*1.4;
    sum.y = smoothstep(0.,.6,body)*.5*(1.-smoothstep(1.5,8.,since));
  }
  // What burns on feeds a column of smoke for as long as one looks.
  float age = p.z/${RISE}, reach = since-.7-age;
  if (reach>0.) {
    vec2 axis = drift*age+vec2(sin(p.z*.11-since*.5),cos(p.z*.09-since*.4))*(.3+p.z*.035);
    vec3 q = vec3(p.xy-axis,p.z-${RISE}*since);
    float wide = 2.3+.15*p.z, thin = max(0.,p.z/${HEIGHT}.);
    float body = 1.-length(q.xy)/wide+(billow(q*mix(.42,.15,min(1.,thin*2.2)))-.5)*1.7;
    float d = smoothstep(.0,.45,body)*smoothstep(0.,2.5,reach);
    sum.x += d*mix(1.25,.16,sqrt(thin))*(1.-smoothstep(.72,1.,thin));
    sum.z = max(sum.z,smoothstep(.25,.95,body)*(1.-smoothstep(1.,6.5,p.z+3.*lump(vec3(p.xy*.6,p.z*.4-since*3.))))*1.15);
  }
  return sum;
}
vec3 fire(float t) { return vec3(1.9,.56,.09)*t+vec3(1.3,1.25,.75)*t*t*t; }
void main() {
  vec3 from = eye-place, ray = normalize(world-eye), a = (low-from)/ray, b = (high-from)/ray;
  vec3 near = min(a,b), far = max(a,b);
  float t0 = max(0.,max(near.x,max(near.y,near.z))), t1 = min(far.x,min(far.y,far.z));
  float stride = (t1-t0)/56., left = 1., met = t1;
  // A different start for each pixel turns the steps between samples into fine grain.
  float t = t0+stride*hash(vec3(gl_FragCoord.xy,mod(seconds*60.,64.)));
  vec3 sum = vec3(0.), day = sunlight()*clouded(place.xy), sky = skylight();
  for (int i=0;i<56;i++) {
    vec3 p = from+ray*t;
    vec3 c = cloud(p);
    float thick = c.x+c.y;
    if (thick>.004) {
      if (left>.92) met = t;
      // How much smoke lies between here and the sun.
      float shade = exp(-1.1*(dot(cloud(p+sun*2.2),vec3(1.,.6,0.))+1.8*dot(cloud(p+sun*7.),vec3(1.,.6,0.))));
      vec3 base = mix(mix(vec3(.10,.095,.09),vec3(.33,.32,.31),smoothstep(0.,70.,p.z)),vec3(.47,.40,.30),c.y/thick);
      vec3 light = base*(day*shade*1.5+sky*(.45+.4*min(1.,p.z/12.)))+base*vec3(1.,.45,.14)*blast.w*exp(-.012*dot(p-vec3(0.,0.,6.),p-vec3(0.,0.,6.)));
      float stops = 1.-exp(-stride*(c.x*.62+c.y*.3)), glows = 1.-exp(-stride*c.z*.5);
      if (ir>.5) light = vec3(.36);
      sum += left*(light*stops+(ir>.5 ? vec3(1.) : fire(c.z))*glows*step(.02,c.x));
      left *= 1.-stops;
      if (left<.015) break;
    }
    t += stride;
  }
  if (left>.997) discard;
  float solid = 1.-left;
  vec3 at = eye+ray*met;
  color = vec4(ir>.5 ? sum : air(sum/solid,at)*solid,solid);
  gl_FragDepth = clamp(.5+.5*(lens.z+lens.w/max(.01,dot(at-eye,vec3(axes[2])))),0.,1.);
}`;

// Glowing splinters fly off, fall and go out. Each is a streak along its own path.
export const sparkVertex = `
uniform vec3 place;
uniform float since;
out vec2 at;
out float glow;
const vec2 corners[6] = vec2[6](vec2(-1,-1),vec2(1,-1),vec2(1,1),vec2(-1,-1),vec2(1,1),vec2(-1,1));
vec3 path(vec3 way,float t) { return way*(1.-exp(-t*.9))/.9-vec3(0.,0.,4.9)*t*t; }
void main() {
  float i = float(gl_InstanceID), a = hash(vec3(i,1.,3.)), b = hash(vec3(i,2.,3.)), c = hash(vec3(i,3.,3.));
  float age = since-(i<70. ? 0. : i<90. ? 1.3 : 2.6), life = .9+1.9*c;
  gl_Position = vec4(2.,2.,2.,1.);
  if (age<=0. || age>life) return;
  vec3 way = normalize(vec3(cos(a*6.283),sin(a*6.283),.35+1.9*b))*(13.+34.*c*c+9.*b);
  vec3 p = place+vec3(0.,0.,2.)+path(way,age), tail = place+vec3(0.,0.,2.)+path(way,max(0.,age-.07));
  if (p.z<place.z) return;
  at = corners[gl_VertexID];
  glow = (1.-age/life)*(.6+.7*b);
  // Never thinner than about a pixel.
  float thin = max(.07+.08*c,distance(p,eye)/lens.x*.0011);
  vec3 side = normalize(cross(p-tail+vec3(.001),p-eye))*thin;
  gl_Position = project(mix(tail,p,at.x*.5+.5)+side*at.y);
}`;
export const sparkFragment = `
in vec2 at;
in float glow;
out vec4 color;
void main() {
  float a = (1.-at.y*at.y)*smoothstep(-1.,.4,at.x);
  color = vec4((ir>.5 ? vec3(1.) : mix(vec3(2.2,.55,.08),vec3(2.6,1.9,1.),glow*glow))*glow,1.)*a;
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
  declare programs: Record<"thing" | "mark" | "fire" | "spark" | "trail", Program>;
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
  /** Where it burns, and how brightly that lights what is round it. */
  static blast(f: Flight<Plains>): [x: number, y: number, z: number, power: number] {
    const { strike } = f,
      since = strike ? -strike.left(f) : -1;
    if (since < 0) return [0, 0, 0, 0];
    const flicker = 0.32 + 0.09 * Math.sin(since * 11) + 0.07 * Math.sin(since * 17.3),
      bursts = [[0, 7], [1.3, 3.5], [2.6, 4.5]].reduce((sum, [at, power]) => sum + (since < at ? 0 : power * Math.exp((at - since) * 1.9)), 0);
    return [strike!.x, strike!.y, f.terrain.ground(strike!.x, strike!.y) + 7, bursts + flicker];
  }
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
  /** What one sees through: scorched earth, the trail, fire, smoke and sparks. Blending is on. */
  sheer(f: Flight<Plains>, use: Use) {
    const { gl, programs } = this,
      { mark, fire, spark, trail } = programs,
      strike = f.strike!,
      since = -strike.left(f),
      hit = since >= 0,
      place = [strike.x, strike.y, f.terrain.ground(strike.x, strike.y)];
    // Alpha stays as it is: the camera reads from it what a surface is made of.
    const blend = (from: GLenum, to: GLenum) => gl.blendFuncSeparate(from, to, gl.ZERO, gl.ONE);
    blend(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    gl.bindVertexArray(this.bare);
    use(mark);
    gl.uniform3fv(mark.at("place"), place);
    gl.uniform4f(mark.at("spread"), hit ? 19 : 5.8, 0, hit ? 0.92 : 0.6, hit ? 1 : 0.35);
    gl.drawArrays(gl.TRIANGLES, 0, 6);
    if (since > -SEEN && since < TRAIL) {
      use(trail);
      const away = FAST * Math.max(0, -since);
      gl.uniform3fv(trail.at("place"), place.map((v, i) => v + TargetScene.way[i] * (away + 8)));
      gl.uniform3fv(trail.at("along"), TargetScene.way.map((v) => v * 420));
      gl.uniform1f(trail.at("since"), since);
      gl.drawArrays(gl.TRIANGLES, 0, 6);
    }
    if (!hit) return;
    // Both give their light as it is, over what the smoke lets through.
    blend(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    gl.enable(gl.CULL_FACE);
    gl.cullFace(gl.FRONT);
    use(fire);
    gl.uniform3fv(fire.at("place"), place);
    gl.uniform1f(fire.at("since"), since);
    // More wind than this would lay the smoke flat on the ground.
    const wind = [1.2 + f.wind, 0.5],
      calm = Math.min(1, 3.5 / Math.hypot(...wind));
    gl.uniform2f(fire.at("drift"), wind[0] * calm, wind[1] * calm);
    gl.drawArrays(gl.TRIANGLES, 0, 36);
    gl.disable(gl.CULL_FACE);
    if (since < 5.5) {
      blend(gl.ONE, gl.ONE);
      use(spark);
      gl.uniform3fv(spark.at("place"), place);
      gl.uniform1f(spark.at("since"), since);
      gl.drawArraysInstanced(gl.TRIANGLES, 0, 6, SPARKS);
    }
  }
}
