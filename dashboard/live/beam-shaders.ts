// Lighting, sky and haze are shared by every KestrelBeam pass, like the Drone Simulator's shaders.
export const common = `#version 300 es
precision highp float;
precision highp int;
precision highp sampler2D;
precision highp sampler2DArray;
precision highp sampler2DShadow;
uniform vec3 eye, sun;
uniform mat3 axes;
uniform vec4 lens;
uniform mat4 sunView;
uniform bool casting;
uniform vec4 mesh;       // wireframe strength, its centre and its radius
uniform vec4 around;     // where the square lies in the wider map: u, v and the size of a metre
uniform int ready;       // one bit for each photo tile that has arrived
uniform sampler2DArray photo;
uniform sampler2D wide, wideWater, water, glow, heights;
uniform sampler2DShadow shadow;
const float HALF = 2500.;

vec4 project(vec3 p) {
  if (casting) return sunView*vec4(p,1.);
  vec3 v = (p-eye)*axes;
  return vec4(v.xy*lens.xy, v.z*lens.z+lens.w, v.z);
}
float hash(vec3 p) {
  p = fract(p*vec3(.1031,.1030,.0973));
  p += dot(p,p.yxz+33.33);
  return fract((p.x+p.y)*p.z);
}
float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f *= f*(3.-2.*f);
  return mix(mix(hash(vec3(i,1)),hash(vec3(i+vec2(1,0),1)),f.x),
             mix(hash(vec3(i+vec2(0,1),1)),hash(vec3(i+1.,1)),f.x),f.y);
}
float day() { return smoothstep(-.1,.22,sun.z); }
float dark() { return 1.-smoothstep(-.07,.08,sun.z); }
vec3 sunlight() {
  return mix(vec3(1.,.42,.16),vec3(1.,.95,.87),smoothstep(0.,.42,sun.z))*smoothstep(-.03,.1,sun.z);
}
vec3 skylight() { return mix(vec3(.1,.115,.165),vec3(.46,.51,.58),day()); }
vec3 haze(vec3 d) {
  float s = max(0.,dot(d,sun)), low = 1.-smoothstep(.1,.45,sun.z);
  vec3 bright = mix(vec3(.70,.785,.865),vec3(1.,.95,.84),s*s*s*.8);
  vec3 dusk = mix(vec3(.45,.41,.46),vec3(1.05,.5,.2),pow(s,2.5));
  vec3 night = vec3(.05,.052,.07);
  vec3 lit = mix(bright,dusk,low);
  return mix(night+vec3(.34,.13,.03)*pow(s,3.)*smoothstep(-.28,-.02,sun.z),lit,smoothstep(-.12,.12,sun.z));
}
vec3 air(vec3 rgb,vec3 p) {
  vec3 ray = p-eye;
  float d = length(ray);
  // Marine haze thins with height, and hides the far edge of the wider map.
  float f = 1.-exp(-d*.00006*exp(-max(0.,.5*(eye.z+p.z)-100.)/1500.));
  f = max(f,smoothstep(9000.,15500.,length(p.xy)));
  return mix(rgb,haze(ray/d),f);
}
`;

// Photo, shadow and mesh lookups, for fragment shaders only.
export const surface = `
// Shadows in the survey photos have a teal cast. Fade it out of the darkest ground.
vec3 neutral(vec3 rgb) {
  float grey = dot(rgb,vec3(.33,.45,.22));
  return mix(vec3(grey),rgb,smoothstep(.16,.38,grey));
}
vec3 photoAt(vec2 p) {
  vec2 q = clamp(.5+p*vec2(1.,-1.)/(2.*HALF),.00001,.99999)*4.;
  ivec2 t = ivec2(q);
  int layer = t.y*4+t.x;
  vec2 far = around.xy+p*around.zw;
  vec2 dx = dFdx(q), dy = dFdy(q);
  vec3 rough = texture(wide,far).rgb;
  if ((ready>>layer&1)==0 || max(abs(p.x),abs(p.y))>HALF) return neutral(rough);
  return neutral(textureGrad(photo,vec3(fract(q),layer),dx,dy).rgb);
}
float lit(vec3 p,vec3 n) {
  if (max(abs(p.x),abs(p.y))>HALF) return 1.;
  vec4 s = sunView*vec4(p+n*1.6,1.);
  vec3 c = s.xyz*.5+.5;
  c.z -= .0006;
  float px = 1./float(textureSize(shadow,0).x), sum = 0.;
  for (int j=0;j<4;j++) sum += texture(shadow,vec3(c.xy+px*(vec2(j&1,j>>1)*1.5-.75),c.z));
  return sum*.25;
}
vec3 shine(vec3 base,vec3 p,vec3 n) {
  // The square root keeps low sun on flat ground as bright as a camera would.
  return base*(skylight()*(.9+.1*n.z)+.92*sunlight()*sqrt(max(0.,dot(n,sun)))*lit(p,n));
}
float wires(vec3 bary) {
  vec3 w = fwidth(bary);
  vec3 a = smoothstep(w*.2,w*1.05,bary);
  return (1.-min(a.x,min(a.y,a.z)))*(1.-smoothstep(.3,.8,max(w.x,max(w.y,w.z))));
}
vec3 wireframe(vec3 rgb,vec3 p,float line) {
  float near = mesh.x*(1.-smoothstep(mesh.w*.55,mesh.w,distance(p.xy,mesh.yz)));
  rgb = mix(rgb,vec3(dot(rgb,vec3(.3,.6,.1)))*.62,near*.7);
  return mix(rgb,vec3(.95,.97,1.),near*line*.8);
}
`;

export const skyVertex = `
out vec3 ray;
void main() {
  vec2 corner = vec2(gl_VertexID==1 ? 3. : -1., gl_VertexID==2 ? 3. : -1.);
  gl_Position = vec4(corner,1.,1.);
  ray = axes*vec3(corner/lens.xy,1.);
}`;

export const skyFragment = `
in vec3 ray;
out vec4 color;
float clouds(vec2 p) {
  mat2 r = mat2(1.65,-1.24,1.24,1.65);
  float sum = 0., a = .5;
  for (int i=0;i<5;i++) { sum += a*noise(p); p = r*p+19.; a *= .5; }
  return sum;
}
void main() {
  vec3 d = normalize(ray);
  float c = max(dot(sun,d),0.);
  vec3 high = mix(vec3(.008,.011,.024),mix(vec3(.17,.2,.34),vec3(.16,.37,.68),smoothstep(.02,.4,sun.z)),day());
  vec3 sky = mix(haze(d),high,1.-exp(-4.2*max(0.,d.z)));
  sky += sunlight()*vec3(.3,.25,.18)*pow(c,14.);
  vec2 q = d.xy/max(d.z+.1,.05)*1.9;
  float mass = clouds(q), rim = clouds(q+sun.xy*.16);
  vec3 vapor = haze(d)*mix(.72,1.18,clamp(.6+2.4*(mass-rim),0.,1.));
  sky = mix(sky,vapor,smoothstep(.48,.72,mass)*smoothstep(.02,.26,d.z)*.8);
  sky += sunlight()*(pow(c,180.)*.6+smoothstep(.99985,.99997,c));
  color = vec4(sky,1.);
}`;

// One indexed grid with a skirt, used for the city (its own heights) and for the land around it.
export const landVertex = `
uniform int cells;
uniform vec4 frame;    // west, north and the two cell sizes
out vec3 world, normal;
out vec2 cell;
float z(ivec2 i) { return texelFetch(heights,clamp(i,ivec2(0),ivec2(cells)),0).r; }
void main() {
  ivec2 raw = ivec2(gl_VertexID%(cells+3),gl_VertexID/(cells+3))-1;
  ivec2 i = clamp(raw,ivec2(0),ivec2(cells));
  world = vec3(frame.xy+vec2(i)*frame.zw, z(i)-(raw==i ? 0. : 60.));
  normal = normalize(vec3((z(i-ivec2(1,0))-z(i+ivec2(1,0)))/(2.*frame.z),
                          (z(i-ivec2(0,1))-z(i+ivec2(0,1)))/(2.*frame.w),1.));
  cell = vec2(i);
  gl_Position = project(world);
}`;

export const landFragment = `
in vec3 world, normal;
in vec2 cell;
uniform bool outside;
out vec4 color;
void main() {
  if (casting) return;
  vec2 p = world.xy;
  if (outside && max(abs(p.x),abs(p.y))<HALF) discard;
  vec2 far = around.xy+p*around.zw, near = .5+p*vec2(1.,-1.)/(2.*HALF);
  float sea = outside ? smoothstep(.1,.22,texture(wideWater,far).a) : smoothstep(.35,.65,texture(water,near).r);
  vec3 image = photoAt(p);
  // The mapped bay runs under piers and boats, which are pale in the photo.
  if (!outside) sea *= 1.-smoothstep(.36,.52,dot(image,vec3(.4,.4,.2)));
  vec3 n = normalize(normal);
  vec3 rgb = shine(image*1.12,world,n);
  float pool = outside ? 0. : texture(glow,near).r;
  rgb += dark()*pool*(image*.8+.08)*vec3(1.25,.74,.34);
  if (outside) {
    // Street light over the wider map, where only the photo says what is built.
    float town = smoothstep(.36,.62,dot(image,vec3(.33)))*(1.-sea);
    vec2 block = p/52.;
    float lamp = smoothstep(.34,.1,length(fract(block)-.5))*step(.55,hash(vec3(floor(block),3)));
    lamp = mix(lamp,.07,smoothstep(.25,.8,max(fwidth(block.x),fwidth(block.y))));
    rgb += dark()*town*lamp*vec3(1.,.68,.34);
  }
  if (sea>0.) {
    vec3 d = normalize(world-eye);
    float dist = distance(world,eye);
    vec2 slope = vec2(noise(p*.11)-noise(p*.11+7.),noise(p*.13+31.)-noise(p*.13+47.))
               + .7*vec2(noise(p*.45)-noise(p*.45+7.),noise(p*.41+3.)-noise(p*.41+17.))*exp(-dist/2500.);
    vec3 w = normalize(vec3(slope*.05,1.));
    vec3 r = reflect(d,w); r.z = abs(r.z);
    float fresnel = .03+.97*pow(1.-max(0.,dot(-d,w)),5.);
    vec3 deep = mix(vec3(.07,.24,.27),image,.42)*(skylight()*1.2+.7*sunlight());
    vec3 sky = mix(haze(r),mix(vec3(.01,.014,.03),vec3(.2,.4,.68),day()),1.-exp(-4.2*r.z));
    vec3 bay = mix(deep,sky,min(.85,fresnel))
             + sunlight()*pow(max(0.,dot(r,sun)),260.)*1.4+dark()*pool*vec3(.5,.3,.14);
    rgb = mix(rgb,bay,sea);
  }
  vec2 f = fract(cell);
  float line = wires(f.x+f.y<1. ? vec3(f,1.-f.x-f.y) : vec3(1.-f,f.x+f.y-1.));
  if (!outside) rgb = mix(wireframe(rgb,world,line*.62),rgb,sea);
  color = vec4(air(rgb,world),1.);
}`;

export const cityVertex = `
layout(location=0) in vec2 place;
layout(location=1) in vec3 level;    // z, base and top in decimetres
layout(location=2) in vec2 run;      // distance along the wall and its length in decimetres
layout(location=3) in vec2 look;     // direction and seed
out vec3 world, bary;
out vec3 wall;                       // metres along, metres up, metres long
flat out vec3 normal, kind;          // kind: seed, height, roof
void main() {
  world = vec3((place/65535.-.5)*vec2(2.,-2.)*HALF,level.x*.1);
  bool roof = look.x>254.5;
  float a = look.x/254.*6.2831853;
  normal = roof ? vec3(0,0,1) : vec3(cos(a),sin(a),0);
  kind = vec3(look.y,(level.z-level.y)*.1,float(roof));
  wall = vec3(run.x,level.x-level.y,run.y)*.1;
  int k = gl_VertexID%3;
  bary = vec3(k==0,k==1,k==2);
  gl_Position = project(world);
}`;

export const cityFragment = `
in vec3 world, bary, wall;
flat in vec3 normal, kind;
out vec4 color;
// How much of a pixel falls inside the bars of width w centred in each unit cell.
float bars(float x,float w) {
  float soft = max(fwidth(x),.0001);
  float edge = abs(fract(x)-.5);
  return mix(1.-smoothstep(w*.5-soft*.5,w*.5+soft*.5,edge),w,smoothstep(.35,.9,soft));
}
void main() {
  if (casting) return;
  float seed = kind.x, tall = kind.y;
  vec3 rgb, emit = vec3(0);
  vec3 image = photoAt(world.xy);
  float a = hash(vec3(seed,1.,7.)), b = hash(vec3(seed,2.,7.));
  if (kind.z>.5) {
    // Aerial photos lean tall roofs away from the camera, so towers get a plain gravel roof.
    vec3 plain = mix(vec3(.42,.41,.4),vec3(.66,.65,.62),a)*(.9+.2*noise(world.xy*.35));
    rgb = mix(image*1.12,plain,seed<.5 ? 0. : smoothstep(18.,45.,tall)*.8);
  } else if (seed<.5) {
    rgb = vec3(.56,.56,.55);
  } else {
    // San Diego stucco and concrete, with more glass the taller the building is.
    vec3 paint = a<.3 ? vec3(.74,.70,.63) : a<.55 ? vec3(.66,.60,.51) : a<.75 ? vec3(.72,.72,.70)
               : a<.88 ? vec3(.57,.50,.44) : vec3(.60,.44,.36);
    bool glass = tall>38. && b>.45;
    if (tall>38.) paint = mix(paint,vec3(.62,.63,.63),.55);
    float floors = max(1.,round(tall/3.5)), bays = max(1.,round(wall.z/(glass ? 1.7 : 2.6+2.*b)));
    vec2 grid = vec2(wall.x/max(wall.z,.1)*bays,wall.y/max(tall,.1)*floors);
    float pane = bars(grid.x,glass ? .9 : tall<9. ? .34 : .56)*bars(grid.y,glass ? .8 : tall<9. ? .4 : .5);
    pane *= step(1.2,wall.z);
    vec3 d = normalize(world-eye), r = reflect(d,normal);
    float fresnel = .16+.84*pow(1.-abs(dot(d,normal)),4.);
    vec3 pale = glass ? mix(vec3(.16,.25,.3),vec3(.22,.3,.32),a) : vec3(.12,.14,.16);
    rgb = mix(paint*(.94+.1*hash(vec3(floor(grid.y),seed,2.))),pale,pane);
    emit = haze(r)*fresnel*pane*(glass ? .62 : .3)*(1.-dark());
    // Lit rooms, averaged once they are too small to see one by one.
    vec2 room = floor(grid);
    float share = tall<9. ? .22 : .34;
    float on = step(1.-share,hash(vec3(room,seed)));
    on = mix(on,share,smoothstep(.4,1.1,max(fwidth(grid.x),fwidth(grid.y))));
    vec3 lamp = mix(vec3(1.,.72,.38),vec3(.86,.93,1.),step(.62,hash(vec3(floor(grid.y),seed,9.)))*step(20.,tall));
    emit += dark()*pane*on*lamp*(.95+.75*hash(vec3(room,seed+4.)));
    rgb *= mix(.72,1.,smoothstep(0.,14.,wall.y));
  }
  rgb = shine(rgb,world,normal)+emit;
  color = vec4(air(wireframe(rgb,world,wires(bary)),world),1.);
}`;

// Crowns are six-sided and lathed; slim, tall ones are palms.
export const treeVertex = `
layout(location=0) in vec2 place;
layout(location=1) in vec2 size;     // height and radius in decimetres
layout(location=2) in vec3 shape;    // unit crown (z from 0 to 1), or the trunk (z below 0)
uniform sampler2D surface;
out vec3 world, bary, normal, leaf;
void main() {
  vec2 p = (place/65535.-.5)*vec2(2.,-2.)*HALF;
  vec2 q = (.5+p*vec2(1.,-1.)/(2.*HALF))*float(textureSize(surface,0).x-1);
  ivec2 i = ivec2(q);
  vec2 f = fract(q);
  float z = mix(mix(texelFetch(surface,i,0).r,texelFetch(surface,i+ivec2(1,0),0).r,f.x),
                mix(texelFetch(surface,i+ivec2(0,1),0).r,texelFetch(surface,i+1,0).r,f.x),f.y);
  float tall = size.x*.1, r = size.y*.1, spin = hash(vec3(place,1.))*6.28;
  bool palm = tall>8. && r<2.6;
  float foot = palm ? tall-2.6 : tall*.22;
  bool trunk = shape.z<0.;
  vec2 xy = mat2(cos(spin),sin(spin),-sin(spin),cos(spin))*shape.xy;
  world = vec3(p+xy*(trunk ? .28 : r),z+(trunk ? (shape.z+1.)*foot*2.*step(-.75,shape.z)+0. : mix(foot,tall,shape.z)));
  if (trunk) world.z = z+(shape.z>-.75 ? foot+.4 : -.5);
  normal = normalize(vec3(xy,(shape.z-.35)*1.3));
  leaf = trunk ? vec3(.3,.25,.19) : mix(vec3(.17,.23,.11),vec3(.30,.33,.18),hash(vec3(place,2.)));
  int k = gl_VertexID%3;
  bary = vec3(k==0,k==1,k==2);
  gl_Position = project(world);
}`;

export const treeFragment = `
in vec3 world, bary, normal, leaf;
out vec4 color;
void main() {
  if (casting) return;
  vec3 rgb = mix(leaf,photoAt(world.xy)*.8,.35)*(.8+.4*noise(world.xy*1.7+world.z));
  rgb = shine(rgb,world,normalize(normal))*1.1;
  color = vec4(air(wireframe(rgb,world,wires(bary)*.6),world),1.);
}`;

export const lampVertex = `
layout(location=0) in vec3 lamp;
uniform float pixels;
out vec3 tint;
void main() {
  vec3 p = vec3((lamp.xy/65535.-.5)*vec2(2.,-2.)*HALF,(lamp.z>32767. ? lamp.z-65536. : lamp.z)*.1);
  gl_Position = project(p);
  float d = distance(p,eye);
  gl_PointSize = clamp(pixels*4.5/d,2.6,30.);
  tint = mix(vec3(1.,.66,.3),vec3(1.,.9,.75),step(.7,hash(lamp)))*dark()*clamp(4200./d,.45,1.);
}`;

export const lampFragment = `
in vec3 tint;
out vec4 color;
void main() {
  float r = length(gl_PointCoord-.5)*2.;
  color = vec4(tint*(pow(max(0.,1.-r),2.)*.9+smoothstep(.4,.1,r)*.6),1.);
}`;
