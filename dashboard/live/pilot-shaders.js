// The east/north camera basis, lighting and atmosphere are shared across all passes.
export const common = `#version 300 es
precision highp float;
precision highp int;
uniform vec3 eye;
uniform mat3 axes;
uniform vec2 lens;
uniform float seconds;
uniform sampler2D photo, grain;
uniform highp isampler2D grid;
const vec3 sun = vec3(.831,-.323,.453);
const vec2 span = vec2(50000., -50000.);
vec2 uv(vec2 p) { return .5 + p / span; }
float noise(vec2 p) { return texture(grain,p/256.).r; }
vec4 project(vec3 p) {
  vec3 v = (p-eye)*axes;
  return vec4(v.xy*lens, v.z*1.000009-.12, v.z);
}
float elevation(ivec2 ij) {
  return float(texelFetch(grid,clamp(ij,ivec2(0),ivec2(1600)),0).r)*.1;
}
float ground(vec2 p) {
  vec2 q = 1600.*uv(p), f = fract(q);
  ivec2 i = ivec2(floor(q));
  float b = elevation(i+ivec2(1,0)), c = elevation(i+ivec2(0,1));
  if (f.x+f.y < 1.) {
    float a = elevation(i);
    return a + dot(vec2(b-a,c-a),f);
  }
  float d = elevation(i+1);
  return d + dot(vec2(c-d,b-d),1.-f);
}
vec3 haze(vec3 dir) {
  float s = max(0.,dot(dir,sun));
  return mix(vec3(.79,.853,.902),vec3(1.,.936,.806),s*s*s);
}
vec3 air(vec3 rgb,vec3 p) {
  vec3 ray = p-eye;
  float d = length(ray);
  float f = max(smoothstep(4200.,11000.,d),1.-exp(-.00034*d));
  float edge = max(abs(p.x),abs(p.y));
  f = max(f,smoothstep(24450.,24999.,edge)*smoothstep(0.,150.,d));
  return mix(rgb,haze(normalize(ray)),f);
}
float light(vec2 p) {
  vec2 w = (p + seconds*vec2(-5.,1.))*.00089;
  return .72+.39*smoothstep(.25,.64,noise(w)+.31*noise(2.7*w)-.14);
}
vec3 soil(vec3 base) {
  // Natural-colour reflectance to a sunlit camera exposure. Lift detail in dark fields.
  base = pow(max(base,vec3(.001)),vec3(.78))*vec3(1.24,1.38,1.25);
  return mix(base,vec3(dot(base,vec3(.26,.64,.1))),.19);
}
`;

export const skyVertex = `
out vec3 ray;
void main() {
  vec2 corner = vec2(gl_VertexID==1 ? 3. : -1., gl_VertexID==2 ? 3. : -1.);
  gl_Position = vec4(corner,1.,1.);
  ray = axes * vec3(corner/lens,1.);
}`;

export const skyFragment = `
in vec3 ray;
out vec4 color;
float clouds(vec2 p) {
  mat2 r = mat2(1.65,-1.24,1.24,1.65);
  float a = .51*noise(p);
  p = r*p+19.; a += .25*noise(p);
  p = r*p; a += .125*noise(p);
  p = r*p; a += .064*noise(p);
  p = r*p; a += .032*noise(p);
  return a;
}
void main() {
  vec3 d = normalize(ray);
  float c = max(dot(sun,d),0.);
  vec3 sky = mix(haze(d),vec3(.18,.405,.715),1.-exp(-4.6*max(0.,d.z)));
  sky += vec3(.35,.28,.19)*pow(c,12.);
  vec2 q = (d.xy / max(d.z+.128,.05))*vec2(2.75,3.) - seconds*vec2(.009,.001);
  q += .75*noise(q*.48);
  float mass = clouds(q);
  float rim = clouds(q+vec2(.115,-.05));
  float density = smoothstep(.44,.645,mass);
  vec3 vapor = mix(vec3(.60,.65,.72),vec3(1.12,1.09,1.02),
                   clamp(.99-1.65*(mass-.45)+2.55*(mass-rim),0.,1.));
  sky = mix(sky,vapor,density*smoothstep(.018,.28,d.z)*.88);
  sky += vec3(1.,.93,.78)*(pow(c,135.)*.78+smoothstep(.99981,.99998,c))*(1.-.51*density);
  color = vec4(sky,1.);
}`;

export const landVertex = `
layout(location=0) in vec2 tile;
out vec3 world;
out float shade;
void main() {
  ivec2 ij = ivec2(tile) + ivec2(gl_VertexID%41,gl_VertexID/41);
  vec2 p = (vec2(ij)/1600.-.5)*span;
  world = vec3(p,elevation(ij));
  vec2 slope = vec2(elevation(ij-ivec2(1,0))-elevation(ij+ivec2(1,0)),
                    elevation(ij+ivec2(0,1))-elevation(ij-ivec2(0,1)));
  shade = .73 + .59*max(0.,dot(normalize(vec3(slope,62.5)),sun));
  gl_Position = project(world);
}`;

export const landFragment = `
in vec3 world;
in float shade;
uniform sampler2D cover;
out vec4 color;
void main() {
  vec2 p = world.xy;
  float d = distance(world,eye);
  vec2 coord = uv(p);
  vec3 surface = texture(cover,coord).rgb;
  vec3 col = soil(texture(photo,coord).rgb);
  float near = 1.-smoothstep(130.,930.,d);
  float clump = noise(p*.091)*.5+noise(p*.39)*.3+noise(p*1.9)*.2;
  float small = noise(p*5.1)*.55+noise(p*17.)*.45;
  float fine = noise(p*62.)-.5;
  col *= .75+.29*noise(p*.016)+.21*noise(p*.044);
  col *= 1. + (clump-.5)*.81 + (small-.5)*.65*near;
  // Tractor lines, irregular stubble and a double-rutted lane through the starter fields.
  vec2 lane = p-vec2(-8700.,1170.);
  float along = dot(lane,vec2(.6691306,.7431448));
  float across = dot(lane,vec2(.7431448,-.6691306));
  float furrow = across+.11*noise(p*.47)+.29*noise(p*.08);
  float rows = sin(furrow*9.6) + .82*sin(furrow*2.17);
  col *= 1.+surface.g*(.05*rows*(1.-smoothstep(40.,220.,d))+.042*sin(furrow*.73)*near);
  // Crisp crop bands, separated by wheel marks that break up in the stubble.
  vec2 row = vec2(across,along);
  float stubble = noise(row*vec2(2.4,.24))-.5;
  float tyres = abs(abs(mod(across+.24*clump,26.)-13.)-1.15);
  float tramlines = (1.-smoothstep(.08,.43,tyres))*smoothstep(.15,.64,noise(row*.019))
                  * (1.-smoothstep(.18,.85,fwidth(across)));
  col *= 1.+near*surface.g*(stubble*.32-.26*tramlines);
  float track = abs(across + 1.5*sin(along*.013) + .25*sin(along*.023))+.68*(clump-.5);
  float laneMask = smoothstep(-700.,-630.,along)*(1.-smoothstep(2510.,2580.,along));
  vec3 earth = vec3(.68,.567,.414)*(.55+.56*clump+.25*small+.14*noise(p*.12));
  float rut = 1.-smoothstep(.32,.63,abs(track-1.04));
  float road = 1.-smoothstep(1.63,2.68,track);
  col = mix(col,earth*(.92+.2*rut),laneMask*(road*(.62+.33*noise(p*.088))+.16*rut));
  col *= 1.+near*(fine*.37 + (noise(p*142.)-.5)*.29);
  col *= (1.-.23*surface.r)*light(p)*shade;
  // A tight contact shadow gives a height cue on approach.
  vec2 rel = p-eye.xy+sun.xy*(eye.z-world.z)/sun.z;
  float blur = abs(eye.z-world.z)*.012;
  col *= 1.-.61*(1.-smoothstep(.07,.19+blur,length(rel)))*(1.-smoothstep(.06,.28,blur));
  if (surface.b > .04) {
    vec2 w = p*vec2(.39,1.17)+seconds*vec2(.43,-.63);
    float wave = noise(w)+.38*noise(w*2.65+seconds*.61)-.69;
    vec3 view = normalize(world-eye);
    vec3 reflected = reflect(view,normalize(vec3(.16*wave,.22*(noise(w*.84)-.5),1.)));
    vec3 lake = mix(vec3(.075,.218,.21),vec3(.49,.65,.76),pow(1.-abs(view.z),3.));
    lake += wave*.096 + pow(max(0.,dot(reflected,sun)),130.)*vec3(1.4,1.2,.9);
    col = mix(col,lake,smoothstep(.13,.68,surface.b));
  }
  color = vec4(air(col,world),1.);
}`;

// Instanced crossed tree crowns, shadows and near-ground grass. Atlas sections
// contain three different tree silhouettes and a cluster of grass blades.
export const plantVertex = `
layout(location=0) in vec4 base;
layout(location=1) in float variation;
uniform int pass;
out vec3 world;
out vec2 tex;
out vec3 tint;
const vec2 corners[6] = vec2[6](vec2(0,0),vec2(1,0),vec2(1,1),vec2(0,0),vec2(1,1),vec2(0,1));
void main() {
  int side = gl_VertexID/6;
  vec2 q = corners[gl_VertexID%6];
  float height = base.w;
  float dist = distance(base.xyz,eye);
  float angle = variation*6.28 + float(side)*1.0472;
  vec2 right = vec2(cos(angle),sin(angle));
  vec2 pos = base.xy;
  float kind = floor(variation*3.);
  if (pass==2) {
    float size = (1.-smoothstep(2.,48.,dist))*height;
    pos += right*(q.x-.5)*(.5+.38*variation);
    pos.x += .08*q.y*sin(seconds*3.+base.x);
    world = vec3(pos,base.z + q.y*size-.045);
    kind = 3.;
    tint = soil(textureLod(photo,uv(base.xy),0.).rgb)*vec3(1.08,1.19,1.07)*(.7+q.y*.79);
    tint *= .85+.23*variation;
  } else {
    float size = (1.-smoothstep(970.,1330.,dist))*height;
    pos += right*(q.x-.5)*size*.79;
    if (pass==0) {
      pos = base.xy + vec2(.36,.93)*(q.x-.5)*size*.79 - sun.xy*q.y*size*1.89;
      world = vec3(pos,ground(pos)+.09);
    } else {
      vec3 view = normalize(eye - (base.xyz+vec3(0.,0.,size*.6)));
      vec3 across = normalize(vec3(-view.y,view.x,.0001));
      vec3 vertical = cross(view,across);
      // An upright trunk and three layers of foliage at different depths.
      float layer = float(side);
      vec3 center = base.xyz + vec3(0.,0.,size*.595);
      float width = .61+.59*fract(variation*7.3);
      if(side==0) {
        world = center + size*((q.x-.5)*width*across + vec3(0.,0.,q.y-.595));
      } else {
        vec3 offset = vec3(right*.15*width,.11*sin(angle*2.45));
        q.y = .3 + .7*q.y;
        world = center + size*(offset + .57*width*(q.x-.5)*across + .74*(q.y-.56)*vertical);
        kind = mod(kind+layer,3.);
      }
    }
    tint = vec3(.94,.974,.93)*(.79+.32*variation+.24*q.y);
  }
  tex = vec2((kind+q.x)*.25,1.-q.y);
  gl_Position = project(world);
}`;

export const plantFragment = `
in vec3 world;
in vec2 tex;
in vec3 tint;
uniform sampler2D leaves;
uniform int pass;
out vec4 color;
void main() {
  vec4 sprig = texture(leaves,tex);
  if(sprig.a < (pass==2 ? .16 : .34)) discard;
  if (pass==0) {
    color = vec4(.08,.075,.04,.31*sprig.a*(1.-smoothstep(90.,390.,distance(world,eye))));
  } else {
    float opacity = pass==2 ? min(1.,sprig.a*2.)*(1.-smoothstep(3.,31.,distance(world,eye))) : 1.;
    color = vec4(air(sprig.rgb/sprig.a*tint*light(world.xy),world),opacity);
  }
}`;

export const houseVertex = `
layout(location=0) in vec4 base;
layout(location=1) in float variation;
layout(location=2) in vec3 vertex;
out vec3 world;
out vec3 local;
flat out float tone;
void main() {
  local = vertex;
  tone = variation;
  world = base.xyz + vertex*vec3(6.,4.,base.w);
  gl_Position = project(world);
}`;

export const houseFragment = `
in vec3 world;
in vec3 local;
flat in float tone;
out vec4 color;
void main() {
  vec3 n = normalize(cross(dFdx(world), dFdy(world)));
  float side = abs(n.x)>.5?local.y:local.x;
  vec3 wall = vec3(.81,.77,.65)*(.75+.3*tone);
  if(local.z<.57 && local.z>.29 && abs(fract(side*2.)-.5)<.24) wall = vec3(.16,.21,.23);
  vec3 roof = mix(vec3(.29,.345,.36),vec3(.57,.249,.14),smoothstep(.39,.48,tone));
  vec3 col = abs(n.z)>.3 ? roof : wall;
  col *= .57+.55*max(0.,dot(n,sun))+.16*noise(local.xy*52.);
  color = vec4(air(col*light(world.xy),world),1.);
}`;
