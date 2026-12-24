// Lighting, sky and haze are shared by every KestrelBeam pass, like the Drone Simulator's shaders.
/** For an area of so many metres east to west and north to south, whose photo comes in tiles of 1 km. */
export const common = ([width, height]: readonly [number, number]) => `#version 300 es
precision highp float;
precision highp int;
precision highp sampler2D;
precision highp sampler2DArray;
precision highp sampler2DShadow;
precision highp isampler2D;
uniform vec3 eye, sun;
uniform mat3 axes;
uniform vec4 lens;
uniform mat4 sunView, sunClose; // the whole city or a wide part of it, and a sharper square around the view
uniform mat4 sunMoving;
uniform bool dynamicShadows;
uniform int casting;            // 0 on screen, or which of those shadow maps is being drawn
uniform vec4 mesh;       // wireframe strength, its centre and its radius
uniform vec4 around;     // where the middle of the area lies on the land around: u, v and the size of a metre
uniform vec3 pool;       // the square with painted lamp light: its middle and half its side
uniform isampler2D slots; // per tile: its layer in the half-size photos, the sharp ones, its own ground and shore, and the 4 km photos, or -1
uniform sampler2DArray photo, sharp, mid, shore, relief;
uniform sampler2D wide, wideWater, water, glow, heights, whole;
uniform sampler2DShadow shadow, shadowClose, shadowMoving;
const vec2 HALF = vec2(${(width / 2).toFixed(1)},${(height / 2).toFixed(1)});
const float TILE = 1000.;

// Tiles east and south of the north-west corner.
vec2 tiled(vec2 p) { return (HALF+p*vec2(1.,-1.))/TILE; }
float beyond(vec2 p) { vec2 d = abs(p)-HALF; return max(d.x,d.y); }

vec4 project(vec3 p) {
  if (casting==1) return sunView*vec4(p,1.);
  if (casting==2) return sunClose*vec4(p,1.);
  if (casting==3) return sunMoving*vec4(p,1.);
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
  // Marine haze thins with height, and hides the far edge of the land around.
  float f = 1.-exp(-d*.00006*exp(-max(0.,.5*(eye.z+p.z)-100.)/1500.));
  f = max(f,smoothstep(9000.,18500.,beyond(p.xy)));
  return mix(rgb,haze(ray/d),f);
}
`;

// Photo, shadow and mesh lookups, for fragment shaders only.
export const surface = `
uniform bool hdr, detail;
uniform sampler2D skyMap;
uniform sampler2DArray groundMap;
uniform float seconds;

// Rotate the panorama with the sun. Its upper hemisphere covers the full texture height.
vec2 skyUV(vec3 d) {
  float azimuth = atan(d.y,d.x+1.e-7)-atan(sun.y,sun.x);
  return vec2(.595+azimuth*.15915494, acos(clamp(d.z,0.,1.))*.63661977);
}
vec3 environment(vec3 d,float rough) {
  if (!hdr) return haze(d);
  vec2 uv = skyUV(d);
  // Match the captured disc (48 degrees) to the current solar elevation, keeping the horizon fixed.
  float at = clamp(acos(clamp(sun.z,0.,1.))*.63661977,.05,.94);
  uv.y = uv.y<at ? .467*uv.y/at : .467+.533*(uv.y-at)/(1.-at);
  vec3 radiance = textureLod(skyMap,uv,rough*6.).rgb;
  vec3 sky = sqrt(radiance*1.14/(1.+.55*radiance));
  sky *= mix(vec3(1.2,.66,.44),vec3(1.),smoothstep(.04,.38,sun.z));
  sky = mix(haze(d),sky,smoothstep(.01,.22,sun.z)*smoothstep(0.,.14,d.z));
  return sky*mix(.32,1.,smoothstep(-.26,0.,d.z));
}
vec3 ambient(vec3 n) {
  if (!hdr) return skylight()*(.9+.1*n.z);
  // The last level holds cosine-weighted sky irradiance, separate from the direct sun.
  vec3 light = textureLod(skyMap,skyUV(n),7.).rgb;
  vec3 bounce = vec3(.12,.095,.075)*(.5-.5*n.z);
  return mix(skylight(),.76*sqrt(light)*(.9+.1*n.z)+bounce,smoothstep(.0,.28,sun.z));
}
// Shadows in the survey photos have a teal cast. Fade it out of the darkest ground.
vec3 neutral(vec3 rgb) {
  float grey = dot(rgb,vec3(.33,.45,.22));
  return mix(vec3(grey),rgb,smoothstep(.16,.38,grey));
}
vec3 photoAt(vec2 p) {
  vec2 q = clamp(tiled(p),vec2(.0001),2.*HALF/TILE-.0001);
  ivec4 slot = texelFetch(slots,ivec2(q),0);
  vec2 far = around.xy+p*around.zw, share = q*TILE/(2.*HALF);
  vec2 dx = dFdx(q), dy = dFdy(q);
  vec3 rough = texture(wide,far).rgb;
  if (beyond(p)>0.) return neutral(rough);
  if (slot.y>=0) return neutral(textureGrad(sharp,vec3(fract(q),slot.y),dx,dy).rgb);
  if (slot.x>=0) return neutral(textureGrad(photo,vec3(fract(q),slot.x),dx,dy).rgb);
  if (slot.w>=0) return neutral(textureGrad(mid,vec3(fract(q*.25),slot.w),dx*.25,dy*.25).rgb);
  return neutral(textureGrad(whole,share,dx*TILE/(2.*HALF),dy*TILE/(2.*HALF)).rgb);
}
float cityLight(vec3 p,vec3 n) {
  // Land outside the square can lie past the far end of the maps. Not every graphics chip clamps that depth to 1 itself.
  vec3 c = min((sunClose*vec4(p+n*.35,1.)).xyz*.5+.5,1.);
  float edge = max(abs(c.x-.5),abs(c.y-.5)), sum = 0.;
  if (edge<.49) {
    float px = 1./float(textureSize(shadowClose,0).x);
    for (int j=0;j<9;j++) sum += texture(shadowClose,vec3(c.xy+px*1.1*(vec2(j%3,j/3)-1.),c.z-.00022));
    sum /= 9.;
    if (edge<.44) return sum;
  }
  c = min((sunView*vec4(p+n*2.4,1.)).xyz*.5+.5,1.);
  float rim = max(abs(c.x-.5),abs(c.y-.5));
  if (rim>.499) return 1.;
  float px = 1./float(textureSize(shadow,0).x), wide = 0.;
  for (int j=0;j<4;j++) wide += texture(shadow,vec3(c.xy+px*(vec2(j&1,j>>1)*1.5-.75),c.z-.0007));
  return mix(sum,mix(wide*.25,1.,smoothstep(.46,.499,rim)),edge<.49 ? (edge-.44)/.05 : 1.);
}
float lit(vec3 p,vec3 n) {
  float s = cityLight(p,n);
  if (!dynamicShadows) return s;
  vec3 c = (sunMoving*vec4(p+n*.06,1.)).xyz*.5+.5;
  float edge = max(abs(c.x-.5),abs(c.y-.5));
  if (edge>=.5) return s;
  float px = 1./float(textureSize(shadowMoving,0).x), moving = 0.;
  for (int j=0;j<4;j++)
    moving += texture(shadowMoving,vec3(c.xy+px*(vec2(j&1,j>>1)-.5),c.z-.000004));
  return min(s,mix(moving*.25,1.,smoothstep(.42,.5,edge)));
}
vec3 shine(vec3 base,vec3 p,vec3 n) {
  // The square root keeps low sun on flat ground as bright as a camera would.
  return base*(ambient(n)+.92*sunlight()*sqrt(max(0.,dot(n,sun)))*lit(p,n));
}
// Scans carry tangent normals, relative albedo and roughness. Preserve the survey colours and markings.
vec3 groundLight(vec3 base,vec3 p,vec3 n,float grass,float sand) {
  float amount = 1.-smoothstep(95.,380.,distance(p,eye));
  if (!detail || amount<=0.) return shine(base,p,n);
  vec2 uv = p.xy/4.5;
  vec4 mat = mix(texture(groundMap,vec3(uv,0.)),texture(groundMap,vec3(uv*.79,1.)),grass);
  mat = mix(mat,texture(groundMap,vec3(uv*1.18,2.)),sand);
  n = normalize(n+vec3((mat.xy-.5)*vec2(2.,-2.)*amount,0.));
  base *= 1.+amount*(mat.z*2.-1.);
  vec3 view = normalize(eye-p);
  float gloss = pow(max(dot(n,normalize(sun+view)),0.),mix(95.,7.,mat.w));
  return shine(base,p,n)+amount*(1.-mat.w)*sunlight()*gloss*lit(p,n)*.34;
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
  if (hdr && sun.z>.0) {
    vec3 sky = environment(vec3(d.xy,max(d.z,0.)),0.);
    sky += sunlight()*(pow(c,230.)*.4+smoothstep(.99985,.99997,c)*2.);
    color = vec4(sky,1.);
    return;
  }
  vec3 sky = mix(haze(d),high,1.-exp(-4.2*max(0.,d.z)));
  sky += sunlight()*vec3(.3,.25,.18)*pow(c,14.);
  vec2 q = d.xy/max(d.z+.1,.05)*1.9;
  float mass = clouds(q), rim = clouds(q+sun.xy*.16);
  vec3 vapor = haze(d)*mix(.72,1.18,clamp(.6+2.4*(mass-rim),0.,1.));
  sky = mix(sky,vapor,smoothstep(.48,.72,mass)*smoothstep(.02,.26,d.z)*.8);
  sky += sunlight()*(pow(c,180.)*.6+smoothstep(.99985,.99997,c));
  color = vec4(sky,1.);
}`;

// One indexed grid with a skirt, used for tiles with ground of their own, blocks of the coarse ground and the land around.
export const landVertex = `
uniform int cells, plot; // cells a side, and the layer with the tile's own ground or -1
uniform ivec3 block;   // the first cell east and south, and how many cells each step takes
uniform vec4 frame;    // west, north and the two cell sizes
uniform sampler2D ground;  // the area's coarse ground
uniform bool outside;
out vec3 world, normal;
out vec2 cell;
float z(ivec2 i) {
  if (plot>=0) return texelFetch(relief,ivec3(i+1,plot),0).r; // it starts one point outside the tile
  return texelFetch(heights,clamp(i,ivec2(0),textureSize(heights,0)-1),0).r;
}
void main() {
  ivec2 raw = ivec2(gl_VertexID%(cells+3),gl_VertexID/(cells+3))-1;
  ivec2 near = clamp(raw,ivec2(0),ivec2(cells)), i = near*block.z+block.xy;
  world = vec3(frame.xy+vec2(i)*frame.zw, z(i)-(raw==near ? 0. : 60.));
  if (outside && beyond(world.xy)<1500.) {
    // The land around bends down to the edge of the area, a little below its ground, so that no sky shows between the two.
    vec2 size = vec2(textureSize(ground,0)-1), q = clamp((HALF+world.xy*vec2(1.,-1.))/(2.*HALF)*size,vec2(0.),size-.001), f = fract(q);
    ivec2 c = ivec2(q);
    float edge = mix(mix(texelFetch(ground,c,0).r,texelFetch(ground,c+ivec2(1,0),0).r,f.x),
                     mix(texelFetch(ground,c+ivec2(0,1),0).r,texelFetch(ground,c+1,0).r,f.x),f.y);
    world.z = mix(edge-15.*smoothstep(1.,30.,edge),world.z,smoothstep(0.,1500.,beyond(world.xy)));
  }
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
  if (casting!=0) return;
  vec2 p = world.xy;
  if (outside && beyond(p)<-.002*distance(world,eye)) discard; // a pixel or two under the edge, against cracks
  vec2 far = around.xy+p*around.zw, q = clamp(tiled(p),vec2(.0001),2.*HALF/TILE-.0001);
  int own = outside ? -1 : texelFetch(slots,ivec2(q),0).z;
  float wet = outside ? texture(wideWater,far).r : own>=0 ? textureLod(shore,vec3(fract(q),own),0.).r : texture(water,q*TILE/(2.*HALF)).r;
  float sea = smoothstep(.35,.65,wet);
  vec3 image = photoAt(p);
  // The mapped bay runs under piers and boats, which are pale in the photo.
  if (!outside) sea *= 1.-smoothstep(.36,.52,dot(image,vec3(.4,.4,.2)));
  vec3 n = normalize(normal);
  // The photo runs out at 0.6 m. Close by, add the grain of asphalt, or tufts where it is green.
  float near2 = 1.-smoothstep(120.,520.,distance(world,eye));
  if (!detail && near2>0. && sea<1.) {
    float green = smoothstep(.0,.05,image.g-max(image.r,image.b));
    float grain = mix(noise(p*7.)*.5+noise(p*19.)*.5,noise(p*2.1)*.55+noise(p*6.3)*.45,green)-.5;
    image *= 1.+near2*grain*mix(.16,.5,green);
  }
  float grass = smoothstep(.005,.064,image.g-max(image.r,image.b));
  float sand = smoothstep(.03,.15,image.r-image.b)*smoothstep(.23,.52,image.r)*(1.-grass);
  vec3 rgb = groundLight(image*1.12,world,n,grass,sand);
  vec2 spot = (p-pool.xy)/max(pool.z,1.);
  float glare = pool.z==0. ? 0. : texture(glow,.5+.5*spot).r*(1.-smoothstep(.9,1.,max(abs(spot.x),abs(spot.y))));
  rgb += dark()*glare*(image*.8+.08)*vec3(1.25,.74,.34);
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
    p += seconds*vec2(.56,.32);
    vec2 slope = vec2(noise(p*.11)-noise(p*.11+7.),noise(p*.13+31.)-noise(p*.13+47.))
               + .7*vec2(noise(p*.45)-noise(p*.45+7.),noise(p*.41+3.)-noise(p*.41+17.))*exp(-dist/2500.);
    vec3 w = normalize(vec3(slope*.05,1.));
    vec3 r = reflect(d,w); r.z = abs(r.z);
    float fresnel = .03+.97*pow(1.-max(0.,dot(-d,w)),5.);
    vec3 deep = mix(vec3(.07,.24,.27),image,.42)*(skylight()*1.2+.7*sunlight());
    vec3 sky = mix(haze(r),mix(vec3(.01,.014,.03),vec3(.2,.4,.68),day()),1.-exp(-4.2*r.z));
    if (hdr) sky = environment(r,.15);
    vec3 bay = mix(deep,sky,min(.9,fresnel*(hdr ? 1.2 : 1.)))
             + sunlight()*pow(max(0.,dot(r,sun)),260.)*1.4+dark()*glare*vec3(.5,.3,.14);
    if (dynamicShadows) bay *= .68+.32*lit(world,n);
    rgb = mix(rgb,bay,sea);
  }
  vec2 f = fract(cell);
  float line = wires(f.x+f.y<1. ? vec3(f,1.-f.x-f.y) : vec3(1.-f,f.x+f.y-1.));
  if (!outside) rgb = mix(wireframe(rgb,world,line*.62),rgb,sea);
  color = vec4(air(rgb,world),sea>.5 ? .5 : 1.);
}`;

export const cityVertex = `
layout(location=0) in vec2 place;
layout(location=1) in vec3 level;    // z, base and top in decimetres
layout(location=2) in vec2 run;      // distance along the wall and its length in decimetres
layout(location=3) in vec2 look;     // direction and seed
uniform vec3 part;                   // the middle of the part of the map it stands on, and half its span
out vec3 world, bary;
out vec3 wall;                       // metres along, metres up, metres long
flat out vec3 normal, kind;          // kind: seed, height, roof
void main() {
  world = vec3(part.xy+(place/65535.-.5)*vec2(2.,-2.)*part.z,level.x*.1);
  bool sloped = run.y==0. && look.x<254.5, roof = sloped || look.x>254.5;
  float a = look.x/254.*6.2831853, pitch = sloped ? run.x*.01 : roof ? 0. : 1.5707963;
  normal = vec3(vec2(cos(a),sin(a))*sin(pitch),cos(pitch));
  kind = vec3(look.y,(level.z-level.y)*.1,sloped ? 2. : float(roof));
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
  if (casting!=0) return;
  float seed = kind.x, tall = kind.y, far = distance(world,eye);
  float close = 1.-smoothstep(90.,420.,far);
  vec3 rgb, emit = vec3(0), n = normal;
  vec3 image = photoAt(world.xy);
  float a = hash(vec3(seed,1.,7.)), b = hash(vec3(seed,2.,7.));
  if (kind.z>.5) {
    // Aerial photos lean tall roofs away from the camera, so towers get a plain gravel roof.
    vec3 plain = mix(vec3(.42,.41,.4),vec3(.66,.65,.62),a)*(.9+.2*noise(world.xy*.35));
    rgb = mix(image*1.12,plain,seed<.5 ? 0. : smoothstep(18.,45.,tall)*.8);
    if (wall.z>.05 && kind.z<1.5) {
      // A bridge deck. Photos show it shifted by its height, so it gets fresh asphalt and paint.
      float across = wall.z-.1, soft = max(fwidth(across),.02);
      rgb = vec3(.36,.36,.355)*(.93+.14*noise(world.xy*.6))*(1.+close*.2*(noise(world.xy*11.)-.5));
      if (tall>7.5) {
        float shoulder = min(across,tall-across)-.9, lane = abs(fract(across/3.6-.25)-.5)*3.6;
        float paint = 1.-smoothstep(.08,.08+soft,abs(shoulder));
        paint = max(paint,step(1.6,shoulder)*step(fract(wall.x/12.),.3)*(1.-smoothstep(.08,.08+soft,lane)));
        rgb = mix(rgb,vec3(.85),paint*(1.-smoothstep(.3,1.6,soft)));
      }
    } else if (kind.z>1.5) {
      // Courses of tile or shingle run level across the slope.
      float course = fract(world.z*4.2);
      rgb *= 1.-close*.2*smoothstep(.72,.98,course)*(1.-smoothstep(.2,.7,fwidth(world.z*4.2)));
    } else rgb *= 1.+close*.16*(noise(world.xy*9.)-.5);
  } else if (seed<.5) {
    rgb = vec3(.56,.56,.55)*(1.+close*.12*(noise(vec2(wall.x,wall.y)*1.7)-.5));
  } else {
    if (tall>7.4) tall -= .9;            // the parapet above the roof is plain wall
    bool parapet = wall.y>tall, house = tall<9.;
    // San Diego stucco and concrete, with more glass the taller the building is.
    vec3 paint = a<.3 ? vec3(.74,.70,.63) : a<.55 ? vec3(.66,.60,.51) : a<.75 ? vec3(.72,.72,.70)
               : a<.88 ? vec3(.57,.50,.44) : vec3(.60,.44,.36);
    bool glass = tall>38. && b>.45, balconies = !glass && tall>14. && b<.3;
    if (tall>38.) paint = mix(paint,vec3(.62,.63,.63),.55);
    float floors = max(1.,round(tall/3.5)), bays = max(1.,round(wall.z/(glass ? 1.7 : 2.6+2.*b)));
    vec2 grid = vec2(wall.x/max(wall.z,.1)*bays,wall.y/max(tall,.1)*floors);
    vec2 cell = fract(grid), room = floor(grid);
    bool shop = !house && room.y<.5 && b>.12;
    vec2 open = glass ? vec2(.9,.8) : house ? vec2(.34,.4) : shop ? vec2(.86,.74) : balconies ? vec2(.8,.62) : vec2(.56,.5);
    float pane = bars(grid.x,open.x)*bars(grid.y,open.y);
    if (wall.z<1.2 || parapet) pane = 0.;
    // Houses skip some windows and have a door by the ground.
    if (house && hash(vec3(room,seed+8.))<.25) pane *= 1.-close;
    vec3 d = normalize(world-eye), r = reflect(d,normal);
    float fresnel = .16+.84*pow(1.-abs(dot(d,normal)),4.);
    vec3 pale = glass ? mix(vec3(.16,.25,.3),vec3(.22,.3,.32),a) : vec3(.12,.14,.16);
    // A window sits back from the wall: its head is in shade and its frame catches light.
    vec2 off = abs(cell-.5)/open;
    float frame = pane*smoothstep(.40,.47,max(off.x,off.y))*close;
    float reveal = close*pane*smoothstep(.16,.5,(cell.y-.5)/open.y);
    // A lighter curtain or blind in some rooms.
    float blind = close*step(.6,hash(vec3(room,seed+2.)))*step(cell.y,.5+open.y*.5)*step(.5-open.y*.1,cell.y);
    vec3 inside = mix(pale,vec3(.52,.5,.46),glass ? 0. : blind*.6);
    rgb = paint*(.94+.1*hash(vec3(room.y,seed,2.)))*(1.+close*.1*(noise(vec2(wall.x*.5,wall.y*.16)*3.)-.5));
    rgb = mix(rgb,inside,pane);
    rgb = mix(rgb,glass ? vec3(.35,.38,.4) : vec3(.8,.79,.76),frame*.75)*(1.-.45*reveal);
    // Floor slabs, or balcony edges with their shadow below.
    float slab = (glass ? .0 : 1.)*smoothstep(balconies ? .84 : .93,1.,cell.y)*(1.-smoothstep(.25,.7,fwidth(grid.y)));
    if (!house && !parapet) rgb = mix(rgb,paint*(balconies ? 1.12 : .82),slab*(balconies ? .9 : .5));
    if (shop) rgb = mix(rgb,mix(vec3(.45,.16,.12),vec3(.13,.25,.3),a),close*smoothstep(.86,.89,cell.y)*step(.35,a));
    if (house && room.y<.5 && hash(vec3(room.x,seed,5.))>.86) {
      float door = step(abs(cell.x-.5),.16)*step(cell.y,.6);
      rgb = mix(rgb,mix(vec3(.3,.17,.1),vec3(.16,.24,.3),b),door*close);
      pane *= 1.-door;
    }
    emit = environment(r,.22)*fresnel*(pane-frame*.8)*(glass ? .62 : .3)*(1.-dark())*(1.-reveal);
    // Lit rooms, averaged once they are too small to see one by one.
    float share = house ? .22 : shop ? .7 : .34;
    float on = step(1.-share,hash(vec3(room,seed)));
    on = mix(on,share,smoothstep(.4,1.1,max(fwidth(grid.x),fwidth(grid.y))));
    vec3 lamp = mix(vec3(1.,.72,.38),vec3(.86,.93,1.),step(.62,hash(vec3(room.y,seed,9.)))*step(20.,tall));
    emit += dark()*(pane-frame*.8)*on*lamp*(.95+.75*hash(vec3(room,seed+4.)));
    rgb *= mix(.72,1.,smoothstep(0.,14.,wall.y))*(1.-.28*close*smoothstep(1.2,0.,wall.y));
  }
  rgb = (kind.z>.5 && wall.z>.05 && kind.z<1.5 ? groundLight(rgb,world,n,0.,0.) : shine(rgb,world,n))+emit;
  color = vec4(air(wireframe(rgb,world,wires(bary)),world),1.);
}`;

// Landmarks: models of their own, with a table of materials (tools/beam_landmarks/kit.py).
export const markVertex = `
layout(location=0) in vec3 place;
layout(location=1) in vec3 facing;
layout(location=2) in vec2 spot;     // along and up the wall, in 1/20 m
layout(location=3) in float material;
out vec3 world, normal;
out vec2 wall, quad;
flat out int look;
void main() {
  world = place;
  normal = facing;
  wall = spot*.05;
  look = int(material+.5);
  int k = gl_VertexID%4;
  quad = vec2(k==1||k==2,k>1);
  gl_Position = project(world);
}`;

export const markFragment = `
uniform sampler2D materials;
in vec3 world, normal;
in vec2 wall, quad;
flat in int look;
out vec4 color;
float bars(float x,float w) {
  float soft = max(fwidth(x),.0001);
  float edge = abs(fract(x)-.5);
  return mix(1.-smoothstep(w*.5-soft*.5,w*.5+soft*.5,edge),w,smoothstep(.35,.9,soft));
}
void main() {
  vec4 paint = texelFetch(materials,ivec2(0,look),0), size = texelFetch(materials,ivec2(1,look),0);
  int kind = int(paint.a+.5);
  if (kind==9) {
    // A lattice or a net: bars and diagonals, and the gaps between them.
    vec2 g = wall/size.x, f = abs(fract(g)-.5), s = fwidth(g);
    float line = max(max(f.x,f.y),.5-.7*min(abs(fract(g.x+g.y)-.5),abs(fract(g.x-g.y)-.5)));
    float some = max(s.x,s.y);
    if (some>.5 ? hash(vec3(gl_FragCoord.xy,1.))>1.6*size.y : line<.5-.5*size.y) discard;
  }
  if (casting!=0) return;
  float far = distance(world,eye), close = 1.-smoothstep(90.,420.,far);
  vec3 d = (world-eye)/far, n = normalize(normal);
  if (dot(n,d)>0.) n = -n;
  vec3 r = reflect(d,n), rgb = paint.rgb, emit = vec3(0);
  float fresnel = .16+.84*pow(1.-abs(dot(d,n)),4.);
  float grime = noise(world.xy*.31+world.z*.17)*.6+noise(vec2(wall.x*1.3,wall.y*.35))*.4;
  if (kind==0) rgb *= (.93+.13*grime)*(1.+close*.07*(noise(wall*9.)-.5));
  else if (kind==1) { rgb *= .95+.08*grime; emit = environment(r,.22)*fresnel*.4*(1.-dark()); }
  else if (kind==2 || kind==3) {
    // A curtain wall, or windows in masonry: bays and floors, lit rooms at night, blinds and reveals close by.
    vec2 grid = wall/size.xy, cell = fract(grid), room = floor(grid);
    float seed = float(look), pane = bars(grid.x,size.z)*bars(grid.y,size.w);
    if (abs(n.z)>.7) pane = 0.;
    bool glass = kind==2;
    vec2 off = abs(cell-.5)/size.zw;
    float frame = pane*smoothstep(.42,.48,max(off.x,off.y))*close;
    float reveal = glass ? 0. : close*pane*smoothstep(.16,.5,(cell.y-.5)/size.w);
    float blind = close*step(.62,hash(vec3(room,seed+2.)))*step(cell.y,.5+size.w*.5)*step(.5-size.w*.1,cell.y);
    vec3 inside = glass ? paint.rgb*(.86+.2*hash(vec3(room,seed+6.))) : mix(vec3(.12,.14,.16),vec3(.5,.48,.44),blind*.55);
    vec3 solid = glass ? mix(paint.rgb,vec3(.62,.65,.67),.45) : paint.rgb*(.95+.09*grime);
    rgb = mix(solid,inside,pane);
    rgb = mix(rgb,glass ? solid*.8 : vec3(.78,.77,.74),frame*.6)*(1.-.45*reveal);
    if (!glass) rgb *= 1.-.12*smoothstep(.93,1.,cell.y)*(1.-smoothstep(.25,.7,fwidth(grid.y)));
    emit = environment(r,.22)*fresnel*(pane-frame*.7)*(glass ? .7 : .3)*(1.-dark())*(1.-reveal);
    float on = mix(step(.62,hash(vec3(room,seed))),.38,smoothstep(.4,1.1,max(fwidth(grid.x),fwidth(grid.y))));
    vec3 lamp = mix(vec3(1.,.74,.42),vec3(.86,.93,1.),step(.6,hash(vec3(room.y,seed,9.))));
    emit += dark()*(pane-frame*.7)*on*lamp*(.85+.7*hash(vec3(room,seed+4.)));
  } else if (kind==4) {
    // Clay tiles: barrels down the slope and courses across it.
    vec2 g = vec2(wall.x/size.x,world.z*3.1);
    float round = 1.-.34*pow(abs(fract(g.x)-.5)*2.,2.)*(1.-smoothstep(.3,.8,fwidth(g.x)));
    float course = 1.-.2*smoothstep(.75,.98,fract(g.y))*(1.-smoothstep(.2,.7,fwidth(g.y)));
    rgb *= mix(1.,round*course,close)*(.86+.28*hash(vec3(floor(g),4.))*close+.14*(1.-close))*(.92+.16*grime);
  } else if (kind==5) rgb = photoAt(world.xy)*1.12;
  else if (kind==6) emit = dark()*paint.rgb*1.7;
  else if (kind==7) {
    // Fabric glows with the light behind it, by day and by night.
    rgb *= .97+.05*grime;
    emit = paint.rgb*(.12*sunlight()*max(0.,dot(-n,sun))+dark()*vec3(.5,.47,.42));
  } else if (kind==8) {
    float g = wall.y/size.x;
    rgb *= (1.-.4*close*smoothstep(.86,.98,fract(g))*(1.-smoothstep(.3,.8,fwidth(g))))*(.84+.26*hash(vec3(floor(g),floor(wall.x/3.),2.)));
  }
  rgb = shine(rgb,world,n)+emit;
  vec2 f = quad;
  float line = wires(f.x>f.y ? vec3(1.-f.x,f.x-f.y,f.y) : vec3(1.-f.y,f.y-f.x,f.x));
  color = vec4(air(wireframe(rgb,world,line),world),1.);
}`;

// Broad crowns and palms, each a unit shape scaled to the tree the lidar measured.
export const treeVertex = `
layout(location=0) in vec2 place;
layout(location=1) in vec2 size;     // height and radius in decimetres
layout(location=2) in vec3 shape;    // unit crown (z from 0 to 1), or the trunk (z below 0)
layout(location=3) in float z;        // the ground there
uniform vec3 part;
uniform bool palm;
out vec3 world, bary, normal, leaf;
void main() {
  vec2 p = part.xy+(place/65535.-.5)*vec2(2.,-2.)*part.z;
  float tall = size.x*.1, r = size.y*.1, spin = hash(vec3(place,1.))*6.28;
  float foot = palm ? tall-1.6 : tall*.22;
  bool trunk = shape.z<0.;
  // Every crown is lopsided in its own way. Shared corners get the same push.
  float push = trunk || palm ? 1. : .78+.44*hash(vec3(shape.xy*3.7+place*.013,shape.z*5.1));
  vec2 xy = mat2(cos(spin),sin(spin),-sin(spin),cos(spin))*shape.xy*push;
  world = vec3(p+xy*(trunk ? (palm ? .2 : .28) : palm ? max(r,1.9)*1.25 : r),
               trunk ? z+(shape.z>-.75 ? foot+.4 : -.5) : z+mix(foot,tall,shape.z));
  normal = normalize(palm && !trunk ? vec3(xy*.5,1.) : vec3(xy,(shape.z-.35)*1.3));
  leaf = trunk ? vec3(.33,.28,.21) : palm ? mix(vec3(.22,.28,.12),vec3(.33,.36,.17),hash(vec3(place,2.)))
       : mix(vec3(.17,.23,.11),vec3(.30,.33,.18),hash(vec3(place,2.)));
  int k = gl_VertexID%3;
  bary = vec3(k==0,k==1,k==2);
  gl_Position = project(world);
}`;

export const treeFragment = `
in vec3 world, bary, normal, leaf;
out vec4 color;
void main() {
  if (casting!=0) return;
  float close = 1.-smoothstep(60.,380.,distance(world,eye));
  vec3 rgb = mix(leaf,photoAt(world.xy)*.8,.35)*(.8+.4*noise(world.xy*1.7+world.z));
  // Clumps of leaves and the gaps between them.
  vec3 w = mat3(.8,-.5,-.3,.5,.86,-.2,.33,.1,.93)*world*2.6;  // turned, so no axis shows
  float clump = (noise(w.xy)+noise(w.yz+7.)+noise(w.zx+13.))*.2+(noise(w.xy*2.9)+noise(w.yz*2.9)+noise(w.zx*2.9))*.1333;
  rgb *= 1.+close*2.4*(clump-.5);
  vec3 n = normalize(normal+close*.5*(vec3(noise(world.yz*4.),noise(world.xz*4.+9.),noise(world.xy*4.+5.))-.5));
  rgb = shine(rgb,world,n)*1.1;
  color = vec4(air(wireframe(rgb,world,wires(bary)*.6),world),1.);
}`;

export const carVertex = `
layout(location=0) in vec4 spot;     // x, y, height in decimetres and heading (65536 to a turn)
layout(location=1) in vec4 shape;    // metres forward, left and up, and the part
layout(location=2) in vec3 face;
layout(location=3) in float number;
uniform vec3 part;
uniform float moving;                // the spot is in metres and radians, and the number sets the looks
out vec3 world, normal;
flat out vec2 look;                  // part and a random number
void main() {
  vec2 p = moving>.5 ? spot.xy : part.xy+(spot.xy/65535.-.5)*vec2(2.,-2.)*part.z;
  vec2 who = moving>.5 ? vec2(number,7.) : spot.xy;
  float a = moving>.5 ? spot.w : spot.w/65536.*6.2831853, pick = hash(vec3(who,3.));
  // A quarter of the traffic is vans and pickups.
  vec3 s = shape.xyz*(shape.w<3.5 && pick>.76 ? vec3(1.15,1.05,1.3) : vec3(1.));
  mat2 turn = mat2(cos(a),sin(a),-sin(a),cos(a));
  world = vec3(p+turn*s.xy,(moving>.5 ? spot.z : (spot.z>32767. ? spot.z-65536. : spot.z)*.1)+s.z);
  normal = vec3(turn*face.xy,face.z);
  look = vec2(shape.w,hash(vec3(who,4.)));
  gl_Position = distance(vec3(p,world.z),eye)>2600. ? vec4(2.,2.,2.,1.) : project(world);
}`;

export const carFragment = `
in vec3 world, normal;
flat in vec2 look;
out vec4 color;
void main() {
  if (casting!=0) return;
  float c = look.y;
  vec3 paint = c<.3 ? vec3(.86) : c<.5 ? vec3(.12,.12,.13) : c<.7 ? vec3(.5,.52,.54) : c<.8 ? vec3(.5,.08,.07)
             : c<.9 ? vec3(.1,.2,.42) : vec3(.33,.32,.28);
  if (look.x>3.5) {                    // people: legs, shirt, head
    vec3 cloth = look.x<4.5 ? vec3(.1,.11,.16) : look.x>5.5 ? mix(vec3(.24,.13,.08),vec3(.68,.46,.36),fract(c*7.))
               : .12+.7*vec3(hash(vec3(c,1.,1.)),hash(vec3(c,2.,1.)),hash(vec3(c,3.,1.)));
    color = vec4(air(wireframe(shine(cloth,world,normalize(normal)),world,0.),world),1.);
    return;
  }
  vec3 rgb = look.x>.5 && look.x<1.5 && normal.z<.5 ? vec3(.05,.07,.08) : paint;
  vec3 r = reflect(normalize(world-eye),normalize(normal));
  rgb = shine(rgb,world,normalize(normal))+environment(vec3(r.xy,abs(r.z)),.23)*.16*(1.-dark());
  if (look.x>1.5) rgb += dark()*(look.x<2.5 ? vec3(1.6,1.5,1.2) : vec3(1.2,.08,.05));
  color = vec4(air(wireframe(rgb,world,0.),world),1.);
}`;

export const lampVertex = `
layout(location=0) in vec3 lamp;
uniform float pixels;
out vec3 tint;
void main() {
  gl_Position = project(lamp);
  float d = distance(lamp,eye);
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

/** The pools of light under the lamps, painted from above. */
export const poolVertex = `
layout(location=0) in vec3 lamp;
uniform float pixels;
void main() {
  gl_Position = vec4((lamp.xy-pool.xy)/pool.z,0.,1.);
  gl_PointSize = pixels;
}`;
export const poolFragment = `
out vec4 color;
void main() {
  float r = 2.*length(gl_PointCoord-.5);
  color = vec4(r<.4 ? mix(.8,.33,r/.4) : max(0.,mix(.33,0.,(r-.4)/.6)));
}`;

/** An aircraft one flies: its model stands nose to x, up y and right wing to z, and its rotors turn about their pivots. */
export const craftVertex = `
layout(location=0) in vec3 position;
layout(location=1) in vec3 normal;
layout(location=2) in vec4 finish;
uniform mat3 body;
uniform vec3 place, pivot, spin;
uniform float tip;
centroid out vec3 world, facing;
centroid out vec4 paint;
out float side;
vec3 rotate(vec3 p) {
  vec3 axis = spin.x<-.5 ? vec3(0.,0.,-1.) : vec3(spin.x,1.-spin.x,0.);
  return p*spin.y+cross(axis,p)*spin.z+axis*dot(axis,p)*(1.-spin.y);
}
void main() {
  vec3 own = rotate(position)+pivot;
  side = own.z/tip;
  world = place+body*own;
  facing = body*rotate(normal);
  paint = finish;
  gl_Position = project(world);
}`;
export const craftFragment = `
centroid in vec3 world, facing;
centroid in vec4 paint;
in float side;
out vec4 color;
void main() {
  if (casting!=0) return;
  vec3 n = normalize(facing), toward = normalize(eye-world);
  if (dot(n,toward)<0.) n = -n;
  vec3 base = pow(max(paint.rgb,vec3(0.)),vec3(1./2.2));
  float rough = fract(paint.a); // plus 1 on clear-coated paint or 2 on bare metal, as decode() packs it
  float gloss = pow(max(0.,dot(n,normalize(sun+toward))),mix(90.,12.,rough))*(1.-rough);
  vec3 back = reflect(-toward,n), seen = environment(back,rough);
  vec3 rgb = shine(base,world,n)+sunlight()*gloss*.6*lit(world,n)+seen*pow(1.-clamp(dot(n,toward),0.,1.),4.)*.35*(1.-rough);
  // Metal mirrors the sky above and the darker ground below in its own colour.
  if (paint.a>=2.) rgb = base*(seen*mix(.35,1.1,smoothstep(-.1-rough,.1+rough,back.z))+sunlight()*gloss*1.6*lit(world,n));
  else if (paint.a>=1.) rgb += seen*.03;
  // At night a red light shines on the left wingtip and a green one on the right, and the rest shows faintly.
  rgb += dark()*(paint.rgb*.22+smoothstep(.93,.97,abs(side))*(side<0. ? vec3(1.,.08,.05) : vec3(.05,1.,.3)));
  color = vec4(air(rgb,world),0.);
}`;
