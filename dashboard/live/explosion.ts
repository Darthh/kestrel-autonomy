// The explosion that Ukraine Sim, KestrelBeam and V-BAT Sim share: a burst, what goes up after it, dust, smoke and glowing splinters.
import type { Program } from "./beam-scene.ts";

/** m/s at which the smoke rises, and metres to where it has thinned out. */
const RISE = 4.8,
  HEIGHT = 125;
/** Glowing splinters. */
const SPARKS = 110;

/** How large an explosion an aircraft of so many metres makes. The Buk's is 1. */
export const burst = (metres: number) => Math.min(1.5, Math.max(0.3, 0.28 * Math.sqrt(metres)));
/** How brightly it lights what is round it, so many seconds after it went off. */
export function shining(since: number) {
  if (since < 0) return 0;
  const flicker = 0.32 + 0.09 * Math.sin(since * 11) + 0.07 * Math.sin(since * 17.3);
  return [[0, 7], [1.3, 3.5], [2.6, 4.5]].reduce((sum, [at, power]) => sum + (since < at ? 0 : power * Math.exp((at - since) * 1.9)), flicker);
}

// Fire, smoke and dust fill a box round the place, made from vertex numbers alone. Each pixel looks through it. All in metres from the
// place, for an explosion of size 1.
const fireVertex = `
uniform vec3 place;
uniform float since, size;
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
  world = place+size*mix(low,high,c);
  gl_Position = project(world);
}`;
const fireFragment = `
in vec3 world;
flat in vec3 low, high;
uniform vec3 place;
uniform float since, size, power;
uniform vec2 drift;
uniform sampler2D puffs;
out vec4 color;
float lump(vec3 p) {
  vec3 i = floor(p), f = p-i;
  f *= f*(3.-2.*f);
  vec2 q = i.xy+f.xy+vec2(37.,17.)*i.z;
  return mix(textureLod(puffs,(q+.5)/256.,0.).r,textureLod(puffs,(q+vec2(37.,17.)+.5)/256.,0.).r,f.z);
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
  vec3 from = (eye-place)/size, ray = normalize(world-eye), a = (low-from)/ray, b = (high-from)/ray;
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
      vec3 light = base*(day*shade*1.5+sky*(.45+.4*min(1.,p.z/12.)))+base*vec3(1.,.45,.14)*power*exp(-.012*dot(p-vec3(0.,0.,6.),p-vec3(0.,0.,6.)));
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
  vec3 at = eye+ray*met*size;
  color = vec4(shown(sum/solid,at)*solid,solid);
  vec4 q = project(at);
  gl_FragDepth = clamp(.5+.5*q.z/max(.01,q.w),0.,1.);
}`;

// Glowing splinters fly off, fall and go out. Each is a streak along its own path.
const sparkVertex = `
uniform vec3 place;
uniform float since, size;
out vec2 at;
out float ember;
const vec2 corners[6] = vec2[6](vec2(-1,-1),vec2(1,-1),vec2(1,1),vec2(-1,-1),vec2(1,1),vec2(-1,1));
vec3 path(vec3 way,float t) { return way*(1.-exp(-t*.9))/.9-vec3(0.,0.,4.9)*t*t; }
void main() {
  float i = float(gl_InstanceID), a = hash(vec3(i,1.,3.)), b = hash(vec3(i,2.,3.)), c = hash(vec3(i,3.,3.));
  float age = since-(i<70. ? 0. : i<90. ? 1.3 : 2.6), life = .9+1.9*c;
  gl_Position = vec4(2.,2.,2.,1.);
  if (age<=0. || age>life) return;
  vec3 way = normalize(vec3(cos(a*6.283),sin(a*6.283),.35+1.9*b))*(13.+34.*c*c+9.*b)*size;
  vec3 p = place+vec3(0.,0.,2.*size)+path(way,age), tail = place+vec3(0.,0.,2.*size)+path(way,max(0.,age-.07));
  if (p.z<place.z) return;
  at = corners[gl_VertexID];
  ember = (1.-age/life)*(.6+.7*b);
  // Never thinner than about a pixel.
  float thin = max((.07+.08*c)*size,distance(p,eye)/lens.x*.0011);
  vec3 side = normalize(cross(p-tail+vec3(.001),p-eye))*thin;
  gl_Position = project(mix(tail,p,at.x*.5+.5)+side*at.y);
}`;
const sparkFragment = `
in vec2 at;
in float ember;
out vec4 color;
void main() {
  float a = (1.-at.y*at.y)*smoothstep(-1.,.4,at.x);
  color = vec4(shown((ir>.5 ? vec3(1.) : mix(vec3(2.2,.55,.08),vec3(2.6,1.9,1.),ember*ember))*ember,eye),1.)*a;
}`;

/** The shaders, vertex and fragment. They read eye, axes, sun, seconds, project(), hash(), sunlight(), skylight(), clouded(p), ir, how warm
 *  the picture is, and shown(rgb, at), which makes the picture's colour of light from a point. `world` declares those that a scene lacks. */
export const blastShaders = (world: string) => ({ fire: [world + fireVertex, world + fireFragment], spark: [world + sparkVertex, world + sparkFragment] }) as const;

/** What goes off, and where. */
export interface Blast {
  at: number[];
  size: number;
  /** Seconds since. */
  since: number;
}
export class Explosion {
  declare gl: WebGL2RenderingContext;
  declare fire: Program;
  declare spark: Program;
  declare bare: WebGLVertexArrayObject;
  /** The last texture unit there is, which no scene uses. */
  declare unit: number;
  constructor(gl: WebGL2RenderingContext, programs: { fire: Program; spark: Program }) {
    Object.assign(this, { gl, ...programs, bare: gl.createVertexArray() });
    this.unit = gl.getParameter(gl.MAX_COMBINED_TEXTURE_IMAGE_UNITS) - 1;
    gl.activeTexture(gl.TEXTURE0 + this.unit);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8, 256, 256, 0, gl.RED, gl.UNSIGNED_BYTE, Uint8Array.from({ length: 65536 }, () => Math.random() * 256));
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.activeTexture(gl.TEXTURE0);
  }
  /** Over everything solid. `use` starts a program with the scene's own uniforms, and `drift` is the wind, m/s to the east and north. */
  draw({ at: place, size, since }: Blast, use: (p: Program) => void, drift: number[] = [1.2, 0.5]) {
    const { gl, fire, spark } = this,
      set = ({ at }: Program) => {
        gl.uniform3fv(at("place"), place);
        gl.uniform1f(at("since"), since);
        gl.uniform1f(at("size"), size);
      };
    // More wind than this would lay the smoke flat on the ground.
    const calm = Math.min(1, 3.5 / Math.hypot(...drift, 0.1));
    gl.bindVertexArray(this.bare);
    gl.enable(gl.BLEND);
    gl.depthMask(false);
    // Both give their light as it is, over what the smoke lets through. Alpha stays: the camera reads from it what a surface is made of.
    gl.blendFuncSeparate(gl.ONE, gl.ONE_MINUS_SRC_ALPHA, gl.ZERO, gl.ONE);
    gl.enable(gl.CULL_FACE);
    gl.cullFace(gl.FRONT);
    use(fire);
    set(fire);
    gl.uniform1i(fire.at("puffs"), this.unit);
    gl.uniform1f(fire.at("power"), shining(since));
    gl.uniform2f(fire.at("drift"), drift[0] * calm, drift[1] * calm);
    gl.drawArrays(gl.TRIANGLES, 0, 36);
    gl.cullFace(gl.BACK);
    gl.disable(gl.CULL_FACE);
    if (since < 5.5) {
      gl.blendFuncSeparate(gl.ONE, gl.ONE, gl.ZERO, gl.ONE);
      use(spark);
      set(spark);
      gl.drawArraysInstanced(gl.TRIANGLES, 0, 6, SPARKS);
    }
    gl.depthMask(true);
    gl.disable(gl.BLEND);
  }
}
