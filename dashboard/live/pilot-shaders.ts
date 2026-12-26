import { CELLS, HALF, TILES, WIDTH } from "./pilot-model.ts";

// The east/north camera basis, lighting and atmosphere are shared across all passes.
export const common = `#version 300 es
precision highp float;
precision highp int;
uniform vec3 eye;
uniform mat3 axes;
uniform vec2 lens;
uniform float seconds, nearest;
uniform float ir;         // 1 in the V-BAT's thermal picture, where the ground is cool and engines are not
uniform sampler2D whole, grain, cover, planNear, planFar;
uniform highp sampler2DArray photo;  // sharp photos of the tiles round the camera
uniform highp isampler2D slots;      // which layer of them each tile has, or -1
const float TILES = ${TILES}.;
uniform vec3 windows[2];  // the squares pilot-ground.ts has painted: middle and width
uniform vec3 pad;         // the landing pad: middle and radius
uniform highp isampler2D grid;
const vec3 sun = vec3(.831,-.323,.453);
const vec2 span = vec2(${WIDTH}., -${WIDTH}.);
vec2 uv(vec2 p) { return .5 + p / span; }
float noise(vec2 p) { return texture(grain,p/256.).r; }
vec4 project(vec3 p) {
  vec3 v = (p-eye)*axes;
  return vec4(v.xy*lens, v.z*1.000009-2.*nearest, v.z);
}
float elevation(ivec2 ij) {
  return float(texelFetch(grid,clamp(ij,ivec2(0),ivec2(${CELLS})),0).r)*.1;
}
float ground(vec2 p) {
  vec2 q = ${CELLS}.*uv(p), f = fract(q);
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
  if (ir>.5) return vec3(.1+.42*dot(rgb,vec3(.3,.5,.2)))*exp(-.00003*length(p-eye))+.02;
  vec3 ray = p-eye;
  // Haze thins with height (about a 1.6 km scale height), so high sightlines stay clear.
  float d = length(ray)*exp(-max(0.,.5*(eye.z+p.z)-150.)/1600.);
  float f = max(smoothstep(4500.,10500.,d),1.-exp(-.00013*d));
  float edge = max(abs(p.x),abs(p.y));
  f = max(f,smoothstep(${HALF - 700}.,${HALF - 1}.,edge)*smoothstep(0.,150.,d));
  return mix(rgb,haze(normalize(ray)),f);
}
float light(vec2 p) {
  vec2 w = (p + seconds*vec2(-5.,1.))*.00089;
  return .72+.39*smoothstep(.25,.64,noise(w)+.31*noise(2.7*w)-.14);
}
float hash(vec3 p) {
  p = fract(p*vec3(.1031,.1030,.0973));
  p += dot(p,p.yxz+33.33);
  return fract((p.x+p.y)*p.z);
}
vec2 planUv(vec2 p,int i) { return .5+(p-windows[i].xy)*vec2(1.,-1.)/windows[i].z; }
float planEdge(vec2 q) { return 1.-smoothstep(.44,.49,max(abs(q.x-.5),abs(q.y-.5))); }
vec3 soil(vec3 base) {
  // Natural-colour reflectance to a sunlit camera exposure. Lift detail in dark fields.
  base = pow(max(base,vec3(.001)),vec3(.78))*vec3(1.24,1.38,1.25);
  // Chalk, sand and white roofs fill the photo's range. Bring them back to what the light leaves room for.
  base = min(base,vec3(.42))+max(base-.42,vec3(0.))*.38;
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
  color = vec4(ir>.5 ? vec3(.12*dot(sky,vec3(.3,.5,.2))) : sky,1.);
}`;

export const landVertex = `
layout(location=0) in vec2 tile;
out vec3 world;
out float shade;
void main() {
  ivec2 ij = ivec2(tile) + ivec2(gl_VertexID%41,gl_VertexID/41);
  vec2 p = (vec2(ij)/${CELLS}.-.5)*span;
  world = vec3(p,elevation(ij));
  vec2 slope = vec2(elevation(ij-ivec2(1,0))-elevation(ij+ivec2(1,0)),
                    elevation(ij+ivec2(0,1))-elevation(ij-ivec2(0,1)));
  shade = .73 + .59*max(0.,dot(normalize(vec3(slope,62.5)),sun));
  gl_Position = project(world);
}`;

export const landFragment = `
in vec3 world;
in float shade;
uniform sampler2D detail, turf;
out vec4 color;
// The sharp photo where it has arrived, and the small one of the whole map elsewhere.
vec3 photoAt(vec2 coord) {
  vec2 q = clamp(coord,.00001,.99999)*TILES, dx = dFdx(q), dy = dFdy(q);
  int layer = texelFetch(slots,ivec2(q),0).r;
  if (layer<0) return textureGrad(whole,q/TILES,dx/TILES,dy/TILES).rgb;
  return textureGrad(photo,vec3(fract(q),layer),dx,dy).rgb;
}
void main() {
  vec2 p = world.xy;
  float d = distance(world,eye);
  vec2 coord = uv(p);
  vec4 surface = texture(cover,coord);   // woodland, crops, water, town
  // What the painter drew here: the sharp square round the camera, the wide one, or neither.
  vec2 q0 = planUv(p,0), q1 = planUv(p,1);
  float in0 = planEdge(q0), in1 = planEdge(q1);
  vec4 plan = mix(texture(planFar,q1)*in1,texture(planNear,q0),in0);
  float drawn = max(in0,in1);
  // The photo mixes roofs, trees and yards into its pixels. In town, take the colour of the area instead.
  float town = smoothstep(.2,.8,surface.a)*drawn;
  vec3 col = soil(mix(photoAt(coord),textureLod(whole,coord,1.6).rgb,town*.85));
  float near = 1.-smoothstep(130.,930.,d);
  float clump = noise(p*.091)*.5+noise(p*.39)*.3+noise(p*1.9)*.2;
  float small = noise(p*5.1)*.55+noise(p*17.)*.45;
  float fine = noise(p*62.)-.5;
  float crops = surface.g*(1.-town);
  col *= .84+.17*noise(p*.016)+.13*noise(p*.044);
  col *= 1. + (clump-.5)*.6*(.35+.65*near) + (small-.5)*.55*near;
  // Tractor lines, irregular stubble and wheel marks.
  const vec2 direction = vec2(.436,.9);
  float along = dot(p,direction), across = dot(p,vec2(direction.y,-direction.x));
  float furrow = across+.11*noise(p*.47)+.29*noise(p*.08);
  float rows = sin(furrow*9.6) + .82*sin(furrow*2.17);
  col *= 1.+crops*(.05*rows*(1.-smoothstep(40.,220.,d))+.042*sin(furrow*.73)*near);
  vec2 row = vec2(across,along);
  float stubble = noise(row*vec2(2.4,.24))-.5;
  float tyres = abs(abs(mod(across+.24*clump,26.)-13.)-1.15);
  float tramlines = (1.-smoothstep(.08,.43,tyres))*smoothstep(.15,.64,noise(row*.019))
                  * (1.-smoothstep(.18,.85,fwidth(across)));
  col *= 1.+near*crops*(stubble*.32-.26*tramlines);
  float cut = noise(row*vec2(1.23,.093));
  col *= 1.+crops*near*((cut-.5)*.35-.09*smoothstep(.36,.49,abs(fract(across*.095)-.5)));
  // The grass that grows here up close is greener than a satellite sees it from above.
  col *= mix(vec3(1.),vec3(.93,1.04,.7),(1.-crops)*(1.-town)*(1.-smoothstep(60.,700.,d))*(1.-smoothstep(.4,.55,col.g)));
  // Lawns, kitchen gardens and worn earth between the houses.
  float plot = noise(floor((p+clump*3.)/vec2(17.,23.)));
  vec3 lawn = mix(vec3(.25,.325,.135),vec3(.47,.43,.27),smoothstep(.45,.95,plot*.6+clump*.6))*(.62+.62*clump+.2*small);
  col = mix(col,lawn,town*.62);
  // Close by: blades of grass from above where it is green, and straw, clods and stones where it is not.
  float green = clamp(smoothstep(-.03,.07,col.g-max(col.r,col.b))+.35*town,0.,1.)*(1.-crops*.5);
  vec3 flecks = texture(detail,p/5.2).rgb, straw = texture(detail,row*vec2(.072,.18)).rgb;
  vec3 blades = texture(turf,p/2.6).rgb, sward = texture(turf,mat2(.8,.6,-.6,.8)*p/13.).rgb;
  float close = 1.-smoothstep(8.,74.,d), middle = 1.-smoothstep(50.,420.,d);
  col *= mix(1. + (flecks-vec3(.48,.47,.41))*close*1.25, vec3(1.)+(blades-.46)*close*1.7,green);
  col *= 1. + (straw-vec3(.48,.47,.41))*crops*(1.-smoothstep(24.,162.,d))*.92*(1.-green);
  col *= 1. + (sward-.46)*middle*1.05*green;
  col *= 1.-.23*surface.r;
  // Streets, paths and squares, worn and patched, with their shadows.
  float marked = smoothstep(.2,.55,(plan.b-max(plan.r,plan.g))/max(plan.a,.02)), wet = marked*plan.a;
  float worn = noise(p*.7)*.5+noise(p*2.9)*.5, crack = smoothstep(.47,.5,noise(p*1.7+3.*noise(p*.9)))*smoothstep(.53,.5,noise(p*1.7+3.*noise(p*.9)));
  vec3 laid = plan.rgb*(1.+near*((worn-.5)*.3+(small-.5)*.34+fine*.2-.22*crack*close));
  col = col*(1.-plan.a)+laid*(1.-marked);
  col = min(col,vec3(.69,.705,.63))+max(col-vec3(.69,.705,.63),vec3(0.))*.35;
  // The painted landing pad.
  vec2 off = p-pad.xy;
  float radius = length(off), aa = clamp(fwidth(radius),.025,.8);
  vec3 concrete = vec3(.26,.274,.272)*(.74+.22*small+.3*clump+.22*(flecks-.5));
  float stripe = 1.-smoothstep(.29,.29+aa,abs(radius-pad.z+.34));
  float dashed = 1.-smoothstep(.12,.12+aa,abs(radius-pad.z+.98));
  vec2 letter = abs(off);
  float glyph = min(max(abs(letter.x-2.5)-.64,letter.y-4.3),max(letter.y-.62,letter.x-2.8));
  float paint = 1.-smoothstep(-aa*.5,aa*.5,glyph);
  concrete = mix(concrete,vec3(.99,.68,.125),stripe);
  concrete = mix(concrete,vec3(.99,.986,.89),max(paint,dashed));
  col = mix(col,concrete,1.-smoothstep(pad.z+1.,pad.z+1.3,radius));
  col *= 1.+near*(fine*.3 + (noise(p*142.)-.5)*.24);
  col *= light(p)*shade;
  // A tight contact shadow gives a height cue on approach.
  vec2 rel = p-eye.xy+sun.xy*(eye.z-world.z)/sun.z;
  float blur = abs(eye.z-world.z)*.012;
  col *= 1.-.61*(1.-smoothstep(.07,.19+blur,length(rel)))*(1.-smoothstep(.06,.28,blur));
  wet = max(wet,smoothstep(.35,.7,surface.b)*(1.-drawn));
  if (wet > .02) {
    vec2 w = p*vec2(.39,1.17)+seconds*vec2(.43,-.63);
    float wave = noise(w)+.38*noise(w*2.65+seconds*.61)-.69;
    vec3 view = normalize(world-eye);
    vec3 reflected = reflect(view,normalize(vec3(.16*wave,.22*(noise(w*.84)-.5),1.)));
    vec3 lake = mix(vec3(.075,.205,.18),vec3(.49,.65,.76),pow(1.-abs(view.z),3.));
    lake += wave*.075*exp(-d*.0012) + pow(max(0.,dot(reflected,sun)),130.)*vec3(1.4,1.2,.9);
    col = mix(col,lake,wet);
  }
  color = vec4(air(col,world),1.);
}`;

// Instanced crossed tree crowns and their shadows. The atlas holds three different tree silhouettes.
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
  float dist = distance(base.xyz,eye);
  float angle = variation*6.28 + float(side)*1.0472;
  vec2 right = vec2(cos(angle),sin(angle));
  vec2 pos = base.xy;
  float kind = floor(variation*3.);
  float size = (1.-smoothstep(1900.,2450.,dist))*base.w;
  if (pass==0) {
    pos += vec2(.36,.93)*(q.x-.5)*size*.79 - sun.xy*q.y*size*1.89;
    world = vec3(pos,ground(pos)+.09);
  } else {
    vec3 view = normalize(eye - (base.xyz+vec3(0.,0.,size*.6)));
    vec3 across = normalize(vec3(-view.y,view.x,.0001));
    vec3 vertical = cross(view,across);
    // An upright trunk and three layers of foliage at different depths.
    vec3 center = base.xyz + vec3(0.,0.,size*.595);
    float width = .61+.59*fract(variation*7.3);
    if(side==0) {
      world = center + size*((q.x-.5)*width*across + vec3(0.,0.,q.y-.595));
    } else {
      vec3 offset = vec3(right*.15*width,.11*sin(angle*2.45));
      q.y = .3 + .7*q.y;
      world = center + size*(offset + .57*width*(q.x-.5)*across + .74*(q.y-.56)*vertical);
      kind = mod(kind+float(side),3.);
    }
    world.xy += vec2(.09,.035)*q.y*q.y*sin(base.x*.27+base.y*.13+seconds*1.6);
    tint = mix(vec3(.64,.815,.73),vec3(1.08,.95,.72),fract(variation*8.34))*(.73+.27*variation+.32*q.y);
  }
  tex = vec2((kind+q.x)/3.,1.-q.y);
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
  if (sprig.a < .34) discard;
  if (pass==0) color = vec4(.05,.06,.08,.42*sprig.a*(1.-smoothstep(500.,1500.,distance(world,eye))));
  else color = vec4(air(sprig.rgb/sprig.a*tint*light(world.xy),world),1.);
}`;

// Grass without any vertex data. Each instance is one cell of a square that moves with the camera, and what
// grows there follows from the cell, the land cover, the photo's colour and the painted streets.
export const grassVertex = `
uniform vec4 ring;    // cell size, cells per side, width and height of a tuft
uniform float wind;
out vec3 world;
out vec2 tex;
out vec3 tint;
const vec2 corners[6] = vec2[6](vec2(0,0),vec2(1,0),vec2(1,1),vec2(0,0),vec2(1,1),vec2(0,1));
void main() {
  gl_Position = vec4(2.,2.,2.,1.);
  int n = int(ring.y);
  vec2 cell = floor(eye.xy/ring.x)+vec2(gl_InstanceID%n,gl_InstanceID/n)-floor(ring.y*.5);
  vec3 key = vec3(mod(cell,1021.),ring.x*7.);
  float a = hash(key), b = hash(key+17.3), c = hash(key+41.9), e = hash(key+73.1);
  vec2 pos = (cell+vec2(a,b))*ring.x;
  float reach = ring.x*ring.y*.5, dist = distance(pos,eye.xy);
  if (dist>reach || max(abs(pos.x),abs(pos.y))>${HALF - 10}. || distance(pos,pad.xy)<pad.z+1.6) return;
  vec3 ahead = vec3(pos-eye.xy,ground(pos)-eye.z);
  if (dot(ahead,vec3(axes[2]))<-1.5) return;
  vec2 q0 = planUv(pos,0);
  if (textureLod(planNear,q0,1.).a>.3 && planEdge(q0)>.5) return;
  vec4 land = textureLod(cover,uv(pos),0.);
  if (land.b>.4) return;
  vec2 at = uv(pos)*TILES;
  int layer = texelFetch(slots,ivec2(at),0).r;
  vec3 photoed = land.a>.5 || layer<0 ? textureLod(whole,uv(pos),land.a>.5 ? 1.6 : 0.).rgb : textureLod(photo,vec3(fract(at),layer),1.).rgb;
  vec3 base = soil(photoed);
  float green = smoothstep(-.02,.08,base.g-max(base.r,base.b)), bright = dot(base,vec3(.3,.6,.1));
  float patchy = noise(pos*.13)*.6+noise(pos*.6)*.4;
  if (land.a<.5 && bright>.44 && c<smoothstep(.44,.58,bright)) return;  // little grows on chalk and sand
  float height = ring.w, kind, flowers = smoothstep(.56,.72,noise(pos*.045+31.));
  if (land.g>.5) {
    // Stubble after the harvest, or a crop still standing.
    bool cut = green<.4;
    kind = cut ? 7. : 1.;
    height *= cut ? .42+.2*c : 1.35+.5*c;
  } else if (land.a>.5) {
    if (c>.35+.65*green) return;
    kind = floor(e*2.);
    height *= .28+.45*patchy;
    if (flowers>.4 && c<.1) { kind = 4.; height = max(height,ring.w*.4); }
  } else {
    // Steppe meadow: short and long grass, seed heads and feather grass in drifts, and flowers.
    kind = patchy<.42 ? 0. : patchy<.56 ? 1. : e<.55 ? 2. : 3.;
    height *= .45+1.25*patchy*(.6+.6*c);
    if (c<.05+.16*flowers) kind = 4.+floor(3.*fract(e*5.+noise(pos*.02)*4.));
    if (land.r>.5) { kind = floor(e*2.); height *= .7; }
  }
  height *= 1.-smoothstep(reach*.7,reach,length(ahead));
  int side = gl_VertexID/6;
  vec2 q = corners[gl_VertexID%6];
  float angle = e*6.283+float(side)*1.571;
  vec2 right = vec2(cos(angle),sin(angle));
  float bend = q.y*q.y*height;
  vec2 lean = .16*(vec2(a,c)-.5)*2.;
  // Gusts roll over the meadow, and the rotors press the grass flat below the drone.
  float gust = noise(pos*.09-seconds*vec2(1.1,.25)*(1.+wind*.35))-.35;
  lean += vec2(.9,.22)*gust*(.22+.09*wind)+.05*sin(seconds*(3.+2.*b)+pos.x*1.7);
  vec2 away = pos-eye.xy;
  float wash = exp(-dot(away,away)*.12)*smoothstep(9.,.8,eye.z-ground(pos));
  lean += normalize(away+.001)*wash*(1.1+.25*sin(seconds*31.+a*20.));
  world = vec3(pos+right*(q.x-.5)*ring.z*(.75+.5*c)+lean*bend,ahead.z+eye.z-.03+q.y*height*(1.-.35*min(1.,dot(lean,lean))));
  tint = mix(base,vec3(bright)*vec3(1.05,1.,.72),land.g>.5||kind>1.5&&kind<3.5 ? .4 : .12);
  if (land.a>.5) tint = mix(tint,vec3(.27,.35,.14),.5);
  tint *= mix(vec3(.86,1.1,.72),vec3(1.22,1.1,.84),b)*(.42+.82*q.y);
  tex = vec2((kind+.03+.94*q.x)/8.,1.-q.y);
  gl_Position = project(world);
}`;

export const grassFragment = `
in vec3 world;
in vec2 tex;
in vec3 tint;
uniform sampler2D sprigs;
out vec4 color;
void main() {
  vec4 sprig = texture(sprigs,tex);
  if (sprig.a<.22) discard;
  vec3 leaf = sprig.rgb/sprig.a;
  // Blades take the colour of the ground. Petals are the only strong colours in the atlas.
  float petal = smoothstep(.28,.5,max(leaf.r,max(leaf.g,leaf.b))-min(leaf.r,min(leaf.g,leaf.b)))+smoothstep(.86,.93,min(leaf.r,min(leaf.g,leaf.b)));
  vec3 rgb = mix(leaf*tint*2.15,leaf*.95,min(1.,petal))*light(world.xy);
  color = vec4(air(rgb,world),smoothstep(.18,.62,sprig.a));
}`;

// Real outlines from beam-model.ts's meshes. Facades, roofs and fences are drawn from what such buildings look
// like in Ukrainian towns: cottages under slate, plastered walk-ups, brick and panel blocks, works and garages.
export const cityVertex = `
layout(location=0) in vec2 place;
layout(location=1) in vec3 level;    // z, base and top in decimetres
layout(location=2) in vec2 run;      // distance along the wall and its length in decimetres
layout(location=3) in vec2 look;     // direction and seed
uniform vec2 block;
out vec3 world;
out vec3 wall;                       // metres along, metres up, metres long
flat out vec3 normal, kind;          // kind: seed, height, roof
void main() {
  world = vec3(block+(place/65535.-.5)*vec2(8000.,-8000.),level.x*.1);
  bool sloped = run.y==0. && look.x<254.5, roof = sloped || look.x>254.5;
  float a = look.x/254.*6.2831853, pitch = sloped ? run.x*.01 : roof ? 0. : 1.5707963;
  normal = vec3(vec2(cos(a),sin(a))*sin(pitch),cos(pitch));
  kind = vec3(look.y,(level.z-level.y)*.1,sloped ? 2. : float(roof));
  wall = vec3(run.x,level.x-level.y,run.y)*.1;
  gl_Position = project(world);
}`;

export const cityFragment = `
in vec3 world, wall;
flat in vec3 normal, kind;
out vec4 color;
// How much of a pixel falls inside the bars of width w centred in each unit cell.
float bars(float x,float w) {
  float soft = max(fwidth(x),.0001);
  float edge = abs(fract(x)-.5);
  return mix(1.-smoothstep(w*.5-soft*.5,w*.5+soft*.5,edge),w,smoothstep(.35,.9,soft));
}
vec3 bricks(vec2 p,vec3 base) {
  p *= vec2(3.9,13.);
  p.x += .5*mod(floor(p.y),2.);
  vec2 f = abs(fract(p)-.5), s = fwidth(p);
  float joint = smoothstep(.41,.47,max(f.x,f.y-.02))*(1.-smoothstep(.3,.8,max(s.x,s.y)));
  return base*(.86+.28*hash(vec3(floor(p),3.))*(1.-smoothstep(.4,1.,s.y))+.14*smoothstep(.4,1.,s.y))*(1.-.24*joint);
}
void main() {
  float seed = kind.x, tall = kind.y, far = distance(world,eye);
  float close = 1.-smoothstep(50.,240.,far), touch = 1.-smoothstep(12.,60.,far);
  vec3 n = normal, d = (world-eye)/far, rgb, gleam = vec3(0);
  if (dot(n,d)>0.) n = -n;
  float a = hash(vec3(seed,1.,7.)), b = hash(vec3(seed,2.,7.)), c = hash(vec3(seed,3.,7.));
  float grime = noise(world.xy*.31+world.z*.17)*.6+noise(vec2(wall.x*1.3,wall.y*.3))*.4;
  if (kind.z>1.5) {
    // Hipped roofs: asbestos slate, painted sheet metal or tile, run down the slope in waves.
    rgb = a<.45 ? vec3(.47,.47,.45) : a<.6 ? vec3(.47,.21,.155) : a<.72 ? vec3(.34,.225,.17)
        : a<.82 ? vec3(.2,.32,.235) : a<.93 ? vec3(.25,.26,.28) : vec3(.2,.3,.43);
    float across = dot(world.xy,normalize(vec2(-n.y,n.x)+1e-5)), course = world.z/max(.25,1.5*length(n.xy));
    float wave = .5+.5*cos(across*36.);
    rgb *= 1.-.3*(1.-wave)*touch*(1.-smoothstep(.3,.9,fwidth(across)*5.7));
    rgb *= 1.-.26*close*smoothstep(.93,.985,fract(course))*(1.-smoothstep(.2,.6,fwidth(course)));
    rgb *= .78+.22*hash(vec3(floor(course),floor(across/1.1),seed))*close+.11*(1.-close)+.34*(noise(world.xy*.9)-.4);
    if (a<.45) rgb = mix(rgb,vec3(.3,.31,.19),.55*smoothstep(.55,.8,noise(world.xy*.55+seed)));
  } else if (kind.z>.5) {
    if (wall.z>.05) {
      // A bridge deck.
      float across = wall.z-.1, soft = max(fwidth(across),.02);
      rgb = vec3(.33,.33,.32)*(.93+.14*noise(world.xy*.6))*(1.+close*.2*(noise(world.xy*11.)-.5));
      float middle = abs(across-tall*.5);
      rgb = mix(rgb,vec3(.85),step(fract(wall.x/8.),.4)*(1.-smoothstep(.08,.08+soft,middle))*(1.-smoothstep(.3,1.6,soft))*step(7.,tall));
      rgb = mix(rgb,vec3(.5,.49,.47),1.-smoothstep(.75,.8,min(across,tall-across)));
    } else {
      // Bitumen in strips, patched and stained, with vents on the taller blocks.
      rgb = mix(vec3(.27,.275,.28),vec3(.47,.455,.43),seed<.5 ? hash(vec3(tall*9.,2.,2.)) : a);
      float strip = abs(fract(dot(world.xy,vec2(.8,.6)))-.5);
      rgb *= 1.-.16*close*smoothstep(.46,.49,strip);
      rgb *= .74+.36*noise(world.xy*.23+seed)+.2*noise(world.xy*1.9);
      rgb = mix(rgb,rgb*.82,smoothstep(.5,.8,noise(world.xy*.11+seed*3.)));
      if (tall>10. && seed>.5) {
        vec2 g = world.xy/7.3, f = abs(fract(g)-.5)*7.3;
        float vent = step(.72,hash(vec3(floor(g),seed)))*(1.-smoothstep(.45,.5,max(f.x,f.y)));
        rgb = mix(rgb,vec3(.58,.56,.52),vent*close);
      }
    }
  } else if (seed<.5 && abs(tall-2.5)<.02) {
    // The side and railing of a bridge.
    rgb = wall.y<1.6 ? vec3(.5,.49,.47) : vec3(.42,.5,.55)*(.75+.25*bars(wall.x*3.,.3));
    rgb *= .85+.25*grime;
  } else if (seed<.5 && tall<2.9) {
    // Fences: sheet metal, boards, cast concrete with its diamonds, or brick between posts.
    float pick = hash(vec3(wall.z*3.1,tall*7.,1.)), hue = hash(vec3(wall.z*5.3,tall*3.,2.)), up = wall.y/tall;
    if (pick<.36) {
      rgb = hue<.35 ? vec3(.17,.3,.21) : hue<.65 ? vec3(.34,.19,.14) : hue<.85 ? vec3(.38,.13,.14) : vec3(.42,.45,.48);
      rgb *= 1.-.3*close*bars(wall.x*4.6,.38);
    } else if (pick<.68) {
      float board = floor(wall.x*6.5);
      rgb = mix(vec3(.42,.37,.31),hue<.4 ? vec3(.2,.38,.42) : hue<.7 ? vec3(.24,.36,.2) : vec3(.48,.42,.34),.6);
      rgb *= (.74+.42*hash(vec3(board,hue,4.)))*(1.-.6*close*(1.-bars(wall.x*6.5,.86)));
    } else if (pick<.84) {
      vec2 g = abs(fract(vec2(wall.x*1.6,wall.y*1.6))-.5);
      rgb = vec3(.6,.59,.56)*(1.+close*.34*(.5-(g.x+g.y))*step(.12,up)*step(up,.9));
    } else rgb = mix(bricks(wall.xy,vec3(.56,.31,.23)),vec3(.6,.58,.54),step(.93,up));
    if (abs(wall.x-wall.z*.5)>wall.z*.5-.13) rgb = vec3(.36,.35,.34);
    rgb *= .8+.35*grime;
  } else if (seed<.5 && tall<5.3) {
    // Garages and sheds: brick or whitewash, with a pair of painted steel doors in every bay.
    float hue = hash(vec3(wall.z*3.1,tall*7.,5.));
    rgb = hue<.5 ? bricks(wall.xy,vec3(.57,.36,.28)) : hue<.8 ? bricks(wall.xy,vec3(.68,.66,.61)) : vec3(.62,.6,.55);
    if (wall.z>5.) {
      float bays = max(1.,floor(wall.z/3.7)), bay = wall.x/wall.z*bays, tone = hash(vec3(floor(bay),wall.z,6.));
      float door = bars(bay,.7)*(1.-smoothstep(2.5,2.55,wall.y))*step(.4,wall.y);
      vec3 steel = tone<.3 ? vec3(.36,.2,.15) : tone<.55 ? vec3(.21,.3,.23) : tone<.8 ? vec3(.36,.39,.41) : vec3(.2,.3,.42);
      rgb = mix(rgb,steel*(1.-.45*close*(1.-smoothstep(.0,.03,abs(fract(bay)-.5)))),door);
    }
    rgb *= .8+.35*grime;
  } else if (seed<.5) {
    // Workshops: concrete panels, brick or sheet metal with ribbons of dusty glass.
    float hue = hash(vec3(tall*7.,floor(tall),8.));
    rgb = hue<.45 ? vec3(.58,.565,.53) : hue<.75 ? bricks(wall.xy,vec3(.55,.35,.27)) : vec3(.47,.53,.57)*(1.-.16*close*bars(wall.x*3.,.4));
    float up = wall.y/tall, ribbon = max(smoothstep(.3,.31,up)*smoothstep(.52,.51,up),tall>9. ? smoothstep(.68,.69,up)*smoothstep(.86,.85,up) : 0.);
    float column = 1.-bars(wall.x/6.,.88);
    vec2 pane = vec2(wall.x/1.5,wall.y/1.2);
    float glass = ribbon*(1.-column)*bars(pane.x,.9)*bars(pane.y,.88);
    vec3 dust = mix(vec3(.19,.24,.25),vec3(.44,.47,.44),step(.72,hash(vec3(floor(pane),2.)))*close+.28*(1.-close));
    rgb = mix(rgb,dust,glass);
    rgb *= 1.-.16*column;
    if (up<.29 && wall.z>14.) {
      float gate = bars(wall.x/18.,.26)*step(wall.y,4.6)*step(.4,wall.y);
      rgb = mix(rgb,vec3(.29,.35,.36)*(1.-.25*close*bars(wall.x*1.6,.12)),gate);
    }
    rgb *= .74+.42*grime;
  } else {
    float body = tall>6.5 ? tall-1.4 : tall-.5;  // without the plinth, and the parapet of a flat roof
    bool cottage = tall<5.7, walkup = tall<11.2, panel = tall>20.;
    float floors = max(1.,round(body/3.05)), bays = max(1.,round(wall.z/(cottage ? 3.5 : 3.2)));
    vec2 grid = vec2(wall.x/max(wall.z,.1)*bays,(wall.y-.8)/body*floors), cell = fract(grid), room = floor(grid);
    vec3 trim = vec3(.86,.85,.81);
    if (cottage) {
      rgb = a<.3 ? vec3(.78,.75,.67) : a<.5 ? bricks(wall.xy,vec3(.58,.33,.24)) : a<.72 ? bricks(wall.xy,vec3(.72,.7,.65))
          : a<.82 ? vec3(.62,.7,.7) : a<.9 ? vec3(.7,.72,.58) : vec3(.74,.64,.47);
      trim = c<.35 ? vec3(.16,.36,.55) : c<.5 ? vec3(.14,.38,.3) : c<.6 ? vec3(.35,.2,.13) : trim;
    } else if (walkup) rgb = a<.35 ? vec3(.78,.67,.47) : a<.55 ? vec3(.75,.59,.5) : a<.7 ? vec3(.78,.74,.64) : a<.8 ? vec3(.64,.69,.58) : bricks(wall.xy,vec3(.6,.4,.31));
    else if (!panel) rgb = a<.55 ? bricks(wall.xy,vec3(.73,.71,.67)) : a<.85 ? vec3(.62,.61,.58) : bricks(wall.xy,vec3(.6,.4,.31));
    else rgb = a<.6 ? vec3(.68,.665,.63) : vec3(.72,.68,.6);
    bool upper = wall.y>.8 && room.y<floors;
    // Panels meet in dark seams. Here and there a flat has its own patch of insulation, in its own colour.
    vec2 fuzzy = fwidth(grid);
    float seam = close*(1.-smoothstep(.2,.6,max(fuzzy.x,fuzzy.y)))*max(smoothstep(.485,.495,abs(cell.x-.5)),smoothstep(.485,.495,abs(cell.y-.5)));
    if (!cottage && !walkup && (panel || a>=.55 && a<.85)) rgb *= 1.-.3*seam;
    float flat2 = hash(vec3(floor(room.x*.5),room.y,seed+3.));
    if (!cottage && !walkup && upper && flat2>.93) rgb = mix(rgb,flat2>.98 ? vec3(.72,.6,.42) : flat2>.955 ? vec3(.58,.66,.62) : vec3(.76,.68,.62),.8);
    vec2 open = cottage ? vec2(.36,.44) : vec2(.46,.5);
    vec2 middle = vec2(.5,cottage ? .52 : .54), at = abs(cell-middle)/open;
    float pane = bars(grid.x,open.x)*bars(grid.y-middle.y+.5,open.y)*float(upper);
    bool gable = !cottage && wall.z<16.;  // the narrow ends have few windows
    float some = hash(vec3(room,seed+8.));
    if (gable) pane *= step(.5,hash(vec3(room.x,seed,8.)));
    else if (cottage && some<.22) pane *= 1.-close;
    if (wall.z<1.6) pane = 0.;
    vec3 r = reflect(d,n);
    float fresnel = .14+.86*pow(1.-abs(dot(d,n)),4.);
    // Frames, a transom, net curtains in some rooms, and the shade of the reveal.
    float frame = pane*close*max(smoothstep(.82,.9,max(at.x,at.y)),1.-smoothstep(.03,.06,abs(cell.x-middle.x-.05)));
    float reveal = pane*close*smoothstep(.55,1.,(cell.y-middle.y)/open.y*2.);
    vec3 inside = mix(vec3(.1,.125,.145),vec3(.55,.54,.5),.6*step(.62,hash(vec3(room,seed+2.)))*close);
    rgb = mix(rgb,mix(inside,trim,frame*.9)*(1.-.4*reveal),pane);
    float glass = pane*(1.-frame);
    if (cottage) rgb = mix(rgb,trim,close*.85*bars(grid.x,open.x*1.22)*bars(grid.y-middle.y+.5,open.y*1.2)*(1.-pane)*float(upper)*(some<.22 ? 0. : 1.)*step(.4,b));
    // Columns of balconies, each closed in by its owner with whatever was at hand.
    if (!cottage && !gable && floors>2.5 && room.y>.5 && upper && mod(room.x+floor(b*4.),4.)<1.) {
      float own = hash(vec3(room,seed+5.)), wide = bars(grid.x,.86);
      vec3 sheet = own<.25 ? vec3(.66,.65,.6) : own<.42 ? vec3(.42,.52,.58) : own<.6 ? vec3(.63,.55,.42) : own<.75 ? vec3(.46,.5,.38) : own<.88 ? vec3(.47,.33,.26) : vec3(.74,.73,.71);
      sheet *= .9+.12*bars(wall.x*4.,.5)*close;
      float parapet = 1.-smoothstep(.36,.38,cell.y);
      vec3 above;
      if (hash(vec3(room,seed+6.))>.38) {
        float bar = bars(cell.x*4.,.9)*(1.-smoothstep(.85,.87,cell.y));
        above = mix(vec3(.8,.79,.76),vec3(.16,.2,.23),bar);
        glass = mix(glass,bar*(1.-parapet),wide);
      } else {
        above = rgb*.5;
        glass *= 1.-wide*.6;
      }
      vec3 balcony = mix(above,sheet,parapet);
      balcony *= 1.-.45*smoothstep(.94,1.,cell.y);
      rgb = mix(rgb,balcony,wide);
      rgb *= 1.-.35*close*smoothstep(.0,.05,.05-abs(cell.x-.07));
    }
    // Entrances under small canopies, and a dark plinth.
    if (!gable && wall.y<3.2 && hash(vec3(room.x,seed,5.))>(cottage ? .72 : .8)) {
      float door = (1.-smoothstep(.16,.17,abs(cell.x-.5)))*step(wall.y,2.9)*step(.5,wall.y);
      rgb = mix(rgb,(cottage ? trim*.7 : vec3(.28,.22,.19)),door*close);
      glass *= 1.-door*close;
      rgb = mix(rgb,vec3(.55,.54,.52),close*(1.-smoothstep(.27,.28,abs(cell.x-.5)))*step(2.9,wall.y));
    }
    if (wall.y<.8) rgb = vec3(.4,.39,.37);
    rgb *= .8+.32*grime;
    rgb *= 1.-.14*close*smoothstep(.55,.8,noise(vec2(wall.x*2.7,wall.y*.12)+seed));
    gleam = mix(haze(r),vec3(.3,.45,.66),clamp(r.z*2.,0.,.7))*fresnel*glass*.55;
  }
  float lit = max(0.,dot(n,sun));
  rgb *= mix(vec3(.62,.66,.73),vec3(1.24,1.18,1.06),lit)*light(world.xy);
  if (kind.z<.5) rgb *= .72+.28*smoothstep(-.2,2.6,wall.y);
  color = vec4(air(rgb+gleam,world),1.);
}`;
