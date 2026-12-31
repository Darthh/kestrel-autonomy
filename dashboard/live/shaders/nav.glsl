// KestrelNav (nav-scene.ts): the drone's map as a mesh, with the aerial photo where its camera has been, what its lidar has found, and
// the lines and the aircraft over them. Places are metres east, north and up.
//// common
#version 300 es
precision highp float;
precision highp int;
uniform mat3 axes;
uniform vec2 lens;
uniform vec3 eye;
uniform float near;
vec4 project(vec3 p) { vec3 v = (p-eye)*axes; return vec4(v.xy*lens, v.z-2.*near, v.z); }

//// ruling
// How much of a pixel a line covers that repeats every `step` metres. It fades before the lines run together.
float ruled(float v, float step) {
  float wide = max(fwidth(v),1e-5), off = abs(fract(v/step+.5)-.5)*step;
  return clamp(1.15-off/wide,0.,1.)*(1.-smoothstep(.12,.42,wide/step));
}
// From the shore to the ridges.
vec3 height(float z) { return mix(mix(vec3(.10,.42,.52),vec3(.42,.56,.36),smoothstep(4.,60.,z)),vec3(.78,.60,.24),smoothstep(50.,125.,z)); }

//// groundVertex
layout(location=0) in vec3 point;
out vec3 at;
void main() { at = point; gl_Position = project(point); }

//// groundFragment
in vec3 at;
uniform vec4 box;  // west, south, and the metres to the east and the north edge
uniform float haze; // metres to where the ground fades
uniform sampler2D photo, seen, water;
out vec4 color;
void main() {
  vec2 uv = (at.xy-box.xy)/box.zw, down = vec2(uv.x,1.-uv.y);  // pictures begin in the north
  float wet = texture(water,down).r, been = texture(seen,uv).r, far = length(at-eye);
  vec3 n = normalize(cross(dFdx(at),dFdy(at)));
  float light = .45+.55*max(0.,dot(n*sign(n.z),normalize(vec3(-.5,.6,.62))));
  vec3 tone = mix(height(at.z),vec3(.05,.20,.29),smoothstep(.35,.65,wet));
  float mesh = max(max(ruled(at.x,50.),ruled(at.y,50.)),.7*ruled(at.x-at.y,50.)), grid = max(ruled(at.x,500.),ruled(at.y,500.));
  vec3 map = tone*(.19*light+.55*mesh*light+.34*grid);
  vec3 real = pow(texture(photo,down).rgb,vec3(1.08))*1.04+tone*.10*mesh;
  // A bright edge where the camera's strip ends.
  float edge = smoothstep(.12,.5,been)*(1.-smoothstep(.5,.88,been));
  vec3 c = mix(map,real,smoothstep(.4,.6,been))+vec3(1.,.42,.24)*.35*edge;
  vec2 rim = smoothstep(vec2(0.),vec2(.04),uv)*smoothstep(vec2(0.),vec2(.04),1.-uv);
  color = vec4(c*rim.x*rim.y*exp(-far*far/(haze*haze)),1.);
}

//// blockVertex
layout(location=0) in vec4 plan;  // west, south, east, north
layout(location=1) in vec2 rise;  // foot and top
out vec3 at;
flat out vec3 face;
flat out float foot;
void main() {
  // Five faces of six corners each: the roof, then the walls.
  int side = gl_VertexID/6, k = gl_VertexID%6;
  vec2 c = vec2(k==1||k==2||k==4 ? 1. : 0., k==2||k==4||k==5 ? 1. : 0.);
  vec3 u = side==0 ? vec3(c,1.) : side==1 ? vec3(c.x,0.,c.y) : side==2 ? vec3(1.,c.x,c.y) : side==3 ? vec3(1.-c.x,1.,c.y) : vec3(0.,1.-c.x,c.y);
  face = side==0 ? vec3(0.,0.,1.) : side==1 ? vec3(0.,-1.,0.) : side==2 ? vec3(1.,0.,0.) : side==3 ? vec3(0.,1.,0.) : vec3(-1.,0.,0.);
  foot = rise.x;
  at = vec3(mix(plan.xy,plan.zw,u.xy),mix(rise.x,rise.y,u.z));
  gl_Position = project(at);
}

//// blockFragment
in vec3 at;
flat in vec3 face;
flat in float foot;
out vec4 color;
void main() {
  vec3 tone = mix(mix(vec3(.12,.50,.60),vec3(.86,.84,.74),smoothstep(5.,55.,at.z)),vec3(1.,.48,.27),smoothstep(45.,130.,at.z));
  float light = .34+.5*max(0.,dot(face,normalize(vec3(-.5,.6,.62))))+.16*face.z;
  // The cells of 2 m that the lidar's map is made of.
  vec3 cells = vec3(ruled(at.x,2.),ruled(at.y,2.),ruled(at.z,2.))*(1.-abs(face));
  color = vec4(tone*light*(1.-.45*max(cells.x,max(cells.y,cells.z)))*exp(-dot(at-eye,at-eye)/1.2e8),1.);
}

//// lineVertex
layout(location=0) in vec3 a;
layout(location=1) in vec3 b;
uniform vec2 size;  // of the picture, pixels
uniform float wide; // pixels
out float side;
out float along;
void main() {
  vec4 p = project(a), q = project(b);
  // Cut at the near plane, or a line past the camera would turn over.
  if (p.w<near) p = mix(p,q,clamp((near-p.w)/(q.w-p.w),0.,1.));
  if (q.w<near) q = mix(q,p,clamp((near-q.w)/(p.w-q.w),0.,1.));
  vec2 way = (q.xy/max(q.w,1e-3)-p.xy/max(p.w,1e-3))*size;
  way = length(way)>1e-4 ? normalize(way) : vec2(1.,0.);
  bool end = gl_VertexID>1;
  side = gl_VertexID%2==0 ? -1. : 1.;
  along = end ? length(b-a) : 0.;
  gl_Position = end ? q : p;
  gl_Position.xy += (vec2(-way.y,way.x)*side+way*(end ? .5 : -.5))*(wide+1.)/size*gl_Position.w;
  gl_Position.z -= .0004*gl_Position.w;  // before what it lies on
}

//// lineFragment
in float side;
in float along;
uniform vec4 paint;
uniform float wide, dash; // dash: metres, or 0
out vec4 color;
void main() {
  if (dash>0. && fract(along/dash)>.55) discard;
  color = paint*clamp((1.-abs(side))*(wide+1.)*.5+.15,0.,1.);
}

//// craftVertex
layout(location=0) in vec3 point;
layout(location=1) in vec3 normal;
layout(location=2) in vec4 tint;
uniform mat3 body;
uniform vec3 place, pivot, axis;
uniform vec2 turn;
out vec3 n;
out vec4 skin;
vec3 spun(vec3 v) { return v*turn.x+cross(axis,v)*turn.y+axis*dot(axis,v)*(1.-turn.x); }
void main() {
  n = normalize(body*spun(normal));
  skin = tint;
  gl_Position = project(place+body*(spun(point)+pivot));
}

//// craftFragment
in vec3 n;
in vec4 skin; // its color, and how rough it is: the fraction
uniform float own; // 1 in its own colors, 0 in the color of what the drone thinks
out vec4 color;
void main() {
  vec3 m = normalize(n), sun = normalize(vec3(-.4,.5,.77));
  float light = .35+.65*max(0.,dot(m,sun))+.15*max(0.,-m.z);
  float gloss = pow(max(0.,dot(m,normalize(sun-axes[2]))),mix(60.,9.,fract(skin.a)));
  vec3 real = pow(skin.rgb*(.35+.35*m.z*step(0.,m.z)+1.15*max(0.,dot(m,sun)))+.22*gloss,vec3(1./2.2));
  color = vec4(mix(mix(vec3(1.,.40,.20),skin.rgb,.12)*(.45+light),real,own),1.);
}
