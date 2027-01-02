// KestrelBeam's passes. beam-shaders.ts fills in the shared light.
//// common
//// For an area of so many metres east to west and north to south, whose photo comes in tiles of 1 km.
#version 300 es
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
uniform mat4 sunMoving; // from the eye: far out on a large map a float is too coarse for a shadow on a switch
uniform vec2 slack;     // how far off a surface, metres, and how much nearer the sun it is asked
uniform bool dynamicShadows;
uniform int casting;            // 0 on screen, or which of those shadow maps is being drawn
uniform vec4 mesh;       // wireframe strength, its centre and its radius
uniform vec4 around;     // where the middle of the area lies on the land around: u, v and the size of a metre
uniform vec3 pool;       // the square with painted lamp light: its middle and half its side
uniform isampler2D slots; // per tile: its layer in the half-size photos, the sharp ones, its own ground and shore, and the 4 km photos, or -1.
                          // In a second half to the right of these, its layers in lanes: the roads on the ground, and those on bridges
uniform sampler2DArray photo, sharp, mid, shore, relief, lanes;
uniform sampler2D wide, wideWater, water, glow, heights, whole;
uniform sampler2DShadow shadow, shadowClose, shadowMoving;
const vec2 HALF = vec2($halfWide,$halfHigh);
const float TILE = 1000.;

// Tiles east and south of the north-west corner.
vec2 tiled(vec2 p) { return (HALF+p*vec2(1.,-1.))/TILE; }
float beyond(vec2 p) { vec2 d = abs(p)-HALF; return max(d.x,d.y); }

/** Where a point lands that lies v from the eye. */
vec4 view(vec3 v) {
  v = v*axes;
  return vec4(v.xy*lens.xy, v.z*lens.z+lens.w, v.z);
}
vec4 project(vec3 p) {
  if (casting==1) return sunView*vec4(p,1.);
  if (casting==2) return sunClose*vec4(p,1.);
  if (casting==3) return sunMoving*vec4(p-eye,1.);
  return view(p-eye);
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
float seen(vec3 p) { return distance(p,eye); }
// What bombs have torn out of Florida Sim's map (beam-damage.ts): where each hit, the ground there, and how far its hole reaches.
uniform int harms;
uniform vec4 harm[32];
/** How deep a point lies in the nearest of those holes: above 0 it is gone, and from there down to -1 it is scorched. */
float torn(vec3 p) {
  float deep = -9.;
  for (int i=0;i<harms;i++) {
    vec4 hole = harm[i];
    float far = distance(p.xy,hole.xy);
    if (far>2.4*hole.w) continue;
    // Ragged, and a little wider the higher up.
    float rag = .72+.34*noise(p.xy*.23+p.z*.13)+.2*noise(p.xy*.8+p.z*.6);
    deep = max(deep,1.-far/(hole.w*rag*(1.+.35*(1.-exp(-max(0.,p.z-hole.z)*.02)))));
    if (deep>0. && abs(p.z-hole.z)<.35) deep = -.05; // what lies flat on the ground stays, and the ground itself asks from far below
  }
  return deep;
}
// Shadows in the survey photos have a teal cast: fade it out of the darkest ground. And pale ground is lit twice, by the sun of
// the photo and by the page's: take some of the first out.
vec3 neutral(vec3 rgb) {
  float grey = dot(rgb,vec3(.33,.45,.22));
  rgb = mix(vec3(grey),rgb,smoothstep(.16,.38,grey));
  return rgb*(1.-.5*max(grey-.52,0.)/max(grey,.01));
}
$daylight
vec3 air(vec3 rgb,vec3 p) {
  vec3 ray = p-eye;
  float d = length(ray);
  // Marine haze thins with height, and hides the far edge of the land around.
  float f = 1.-exp(-d*.00006*exp(-max(0.,.5*(eye.z+p.z)-100.)/1500.));
  f = max(f,smoothstep(9000.,18500.,beyond(p.xy)));
  return mix(rgb,haze(ray/d),f);
}

//// surface
//// Photo, shadow and mesh lookups, for fragment shaders only.
uniform float seconds;
$skylight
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
// The roads of beam_roads.py. A texel of lanes holds the ribbon that lies on top there: metres to the right of its line, metres
// along it, its direction, and a code of its kind, lanes ahead, lanes back and whether it is on a bridge.
const int PATH = 1, STALLS = 2, SERVICE = 3, RAILS = 4, LOCAL = 5, STREET = 6, AVENUE = 7, RAMP = 8, FREEWAY = 9, TAXIWAY = 10,
          RUNWAY = 11, JUNCTION = 12, CROSSING = 13, BAR = 14, ARROW = 15;
const float ROAD_FAR = 1150.; // m from the camera to where the photo takes over
float laneOf(int kind) { return kind==FREEWAY ? 3.66 : kind==RAMP ? 3.8 : kind==LOCAL ? 3.2 : 3.4; }
/** How far a ribbon reaches to the left and the right of its line, as Road has it in beam_roads.py. */
vec2 reachOf(int code) {
  int kind = code&15, ahead = code>>4&7, back = code>>7&7;
  if (kind==LOCAL) return vec2(5.2);
  if (kind>=STREET && kind<=FREEWAY) {
    vec2 beside = kind==FREEWAY ? vec2(2.4,3.) : kind==RAMP ? vec2(1.2,2.2) : kind==AVENUE ? vec2(.6,1.8) : vec2(2.2);
    return .5*float(ahead+back)*laneOf(kind)+(back>0 ? beside.yy : beside);
  }
  if (kind==STALLS) return vec2(0.,5.5);
  if (kind==RAILS) return vec2(1.9);
  if (kind==CROSSING) return vec2(2.4);
  if (kind==ARROW) return vec2(1.5);
  if (kind==BAR) return vec2(1.2);
  return vec2(.5*float(ahead+8*back));
}
/** How much of a pixel of width soft falls on a line of width w round x = 0. */
float line(float x,float w,float soft) {
  soft = max(soft,.012);
  return clamp(min(x+.5*soft,.5*w)-max(x-.5*soft,-.5*w),0.,soft)/soft;
}
/** Lines of 10 feet every 40, or their average where they are too far to tell apart. */
float dashes(float t,float soft) { return mix(line(mod(t,12.192)-6.096,3.048,soft),.25,smoothstep(5.,12.,soft)); }
/** The surface of the road at p as its colour and how much of the photo, image, it covers. dx and dy: how p changes from pixel to pixel. */
vec4 roadAt(vec2 p,vec2 dx,vec2 dy,int layer,float far,vec3 image) {
  vec2 q = fract(tiled(p)), size = vec2(textureSize(lanes,0).xy), at = q*size-.5;
  ivec2 c = ivec2(floor(at));
  int code = 0;
  float best = -99., s, t, a;
  // Of the four texels round p, the one with the ribbon that p lies on, or lies nearest to.
  for (int k=0;k<4;k++) {
    ivec2 i = clamp(c+ivec2(k&1,k>>1),ivec2(0),ivec2(size)-1);
    vec4 found = texelFetch(lanes,ivec3(i,layer),0);
    int its = int(found.a+.5);
    if (its==0) continue;
    vec2 off = (at-vec2(i))*TILE/size*vec2(1.,-1.), ahead = vec2(cos(found.b),sin(found.b)), reach = reachOf(its);
    float own = found.r+dot(off,vec2(ahead.y,-ahead.x)), inside = min(own+reach.x,reach.y-own);
    float worth = inside>=0. ? float(its&15) : inside-1.;
    if (worth>best) { best = worth; code = its; s = own; t = found.g+dot(off,ahead); a = found.b; }
  }
  if (code==0) return vec4(0);
  int kind = code&15, ahead = code>>4&7, back = code>>7&7;
  vec2 way = vec2(cos(a),sin(a)), side = vec2(way.y,-way.x), reach = reachOf(code);
  float sx = abs(dot(dx,side))+abs(dot(dy,side)), st = abs(dot(dx,way))+abs(dot(dy,way)); // metres a pixel, across and along
  float left = s+reach.x, right = reach.y-s, edge = min(left,right), close = 1.-smoothstep(40.,260.,far);
  float grain = noise(p*.13)*.5+noise(p*.9)*.3+noise(p*6.)*.2;
  // How light the road is in the photo, blurred past the cars on it, tells old concrete from new asphalt.
  ivec4 slot = texelFetch(slots,ivec2(tiled(p)),0);
  float seen = slot.x>=0 ? dot(neutral(textureLod(photo,vec3(q,slot.x),3.2).rgb),vec3(.33,.45,.22)) : .45;
  vec3 tar = vec3(1.,.985,.96)*mix(.37,.5,smoothstep(.3,.62,seen))*(.87+.26*grain), pale = vec3(.62,.605,.57)*(.88+.24*grain);
  vec3 white = vec3(.84,.84,.82), yellow = vec3(.82,.60,.13);
  float paint = 0., gold = 0., cover = smoothstep(-.25,.25,edge);
  // Sealed cracks: some across the road, and in places one that wanders along it.
  float cell = floor(t/6.967), wander = t-(cell+.2+.6*hash(vec3(cell,a,1.)))*6.967-.5*noise(vec2(s*.7,cell))-.12*noise(vec2(s*5.,cell));
  float crack = line(wander,.05,st)*step(.6,hash(vec3(cell,floor(s/3.5),2.)));
  crack = max(crack,line(s-1.4*noise(vec2(t*.16,7.))-.15*noise(vec2(t*2.1,3.))+.8,.045,sx)*step(.56,noise(vec2(t*.04,a))));
  crack *= close;
  if (kind==FREEWAY || kind==RAMP || kind==AVENUE || kind==STREET || kind==LOCAL) {
    float wide = laneOf(kind), all = float(ahead+back), from = -.5*all*wide; // the lanes begin here
    float u = (s-from)/wide, lane = clamp(floor(u),0.,all-1.), in_lane = (u-lane-.5)*wide, on = step(0.,u)*step(u,all);
    bool concrete = kind==FREEWAY && seen>.47;
    vec3 ground = tar;
    if (concrete) {
      ground = pale*(.93+.12*hash(vec3(lane,floor(t/4.4335),2.)));
      ground *= 1.-.3*close*max(line(mod(t,4.4335)-2.2,.03,st),line(abs(in_lane)-.5*wide,.03,sx));
      ground = mix(mix(tar,pale,.18),ground,smoothstep(-.12,.12,min(s-from+.25,.5*all*wide+.25-s)));
    } else ground *= .95+.1*hash(vec3(lane,floor(t/61.),floor(a*4.)));
    // Tyres polish two tracks, and oil drips between them.
    ground *= 1.+on*(.05*line(abs(in_lane)-.85,.5,sx+.35)-.13*line(in_lane,.55,sx+.5)*(.6+.8*noise(vec2(t*.05,lane))));
    if (!concrete) ground = mix(ground,vec3(.17),crack*.75);
    if (kind!=LOCAL) {
      float inner = min(abs(in_lane-.5*wide),abs(in_lane+.5*wide)), rim = min(u,all-u)*wide; // to the nearest line between lanes, and to the outer ones
      float between = line(inner,.12,sx)*step(.6,rim)*dashes(t,st), split = from+float(back)*wide;
      if (back>0) {
        // Two yellow lines where the directions meet.
        gold = line(abs(s-split)-.15,.11,sx);
        if (abs(s-split)<.8) between = 0.;
        paint = between;
        if (kind==AVENUE) paint = max(paint,line(abs(s)-.5*all*wide,.15,sx)*.9);
      } else {
        paint = max(between,line(s+from,.15,sx));
        gold = line(s-from,.15,sx);
      }
      paint *= .8+.2*smoothstep(.3,.6,noise(p*2.3));
    }
    if (kind>=RAMP) {
      // Rumble strips, and dust where the shoulder ends.
      if (kind==FREEWAY) ground *= 1.-.25*close*line(edge-1.5,.4,sx)*step(.5,fract(t/.3))*(1.-smoothstep(.1,.3,st));
      ground = mix(vec3(.47,.42,.35),ground,smoothstep(.0,.7,edge));
    } else {
      // The gutter and the kerb.
      ground = mix(pale*.93,ground,smoothstep(-.5*sx,.5*sx,edge-.45));
      ground *= 1.-.35*close*line(edge-.03,.07,sx);
      ground = mix(ground,pale*1.12,smoothstep(.5*sx,-.5*sx,edge)*close);
    }
    tar = ground;
  } else if (kind==JUNCTION || kind>=CROSSING) {
    tar = mix(tar,vec3(.17),crack*.6);
    cover = kind==JUNCTION ? smoothstep(0.,.4,edge) : 1.;
    if (kind==CROSSING) paint = ahead==1 ? line(s,3.,sx)*mix(line(mod(t,1.2192)-.6096,.6,st),.5,smoothstep(.5,1.2,st)) : line(abs(s)-1.5,.3,sx);
    else if (kind==BAR) paint = line(s,.45,sx);
    else if (kind==ARROW) {
      float soft = max(sx,st);
      bool through = ahead==2 || ahead>3;
      float turn = ahead==1 || ahead==4 ? -1. : ahead==3 || ahead==5 ? 1. : 0., x = s*turn;
      paint = line(s,.13,sx)*step(.0,t)*step(t,through ? 2.9 : 2.1);
      if (through) paint = max(paint,step(2.6,t)*line(s,2.*max(0.,.42*(3.8-t)/1.2),sx));
      if (turn!=0.) paint = max(paint,max(line(t-2.05,.2,st)*step(0.,x)*step(x,.55),step(.5,x)*line(t-2.05,2.*max(0.,.5*(1.15-x)/.65),st)));
      paint *= 1.-smoothstep(.4,1.2,soft);
    }
    paint *= .78+.22*smoothstep(.3,.6,noise(p*2.3));
  } else if (kind==STALLS) {
    tar = mix(tar*1.06,vec3(.17),crack*.6);
    tar *= 1.-.1*smoothstep(.5,.75,noise(p*.8)); // oil
    paint = line(mod(t+1.3547,2.7093)-1.3547,.1,st)*step(s,5.2)*.85;
    cover = smoothstep(0.,.3,edge);
  } else if (kind==SERVICE) {
    tar = mix(tar,vec3(.17),crack);
    cover = .9*smoothstep(-.2,.7,edge);
    if (reach.x>30.) {
      // A whole car park: its beds stay as the photo has them.
      vec3 bed = slot.x>=0 ? textureLod(photo,vec3(q,slot.x),1.).rgb : vec3(.4);
      cover = .92*(1.-smoothstep(.0,.035,bed.g-max(bed.r,bed.b)));
    }
  } else if (kind==PATH) {
    tar = pale*1.03*(1.-.22*close*line(mod(t,1.524)-.762,.03,st));
    cover = .85*smoothstep(-.1,.15,edge);
  } else if (kind==RAILS) {
    tar = vec3(.45,.41,.37)*(.7+.6*mix(.5,noise(p*9.),close));
    tar = mix(tar,vec3(.52,.5,.47),line(s,2.6,sx)*mix(line(mod(t,.6096)-.3048,.25,st),.41,smoothstep(.3,.6,st)));
    tar = mix(tar,vec3(.6,.58,.56),line(abs(s)-.7175,.075,sx));
    cover = .9*smoothstep(0.,.6,edge);
  } else {
    // The photo shows a runway's own markings: what is paler than the concrete round it is paint. A taxiway's yellow lines are
    // too thin for it.
    vec3 round = slot.x>=0 ? neutral(textureLod(photo,vec3(q,slot.x),3.4).rgb) : image;
    if (kind==RUNWAY) paint = .9*smoothstep(.03,.075,dot(image-round,vec3(.33,.45,.22)));
    else gold = max(line(s,.3,sx),line(abs(abs(s)-reach.x+.6)-.2,.15,sx)*step(8.,reach.x));
    tar = mix(image,round,.4)*.95;
    cover = kind==RUNWAY ? smoothstep(0.,2.,edge) : gold;
  }
  vec3 rgb = mix(mix(tar,white,paint),yellow,gold);
  return vec4(rgb,cover*(1.-smoothstep(.75*ROAD_FAR,ROAD_FAR,far)));
}
/** The layer with the roads over p, on the ground or on bridges, or -1. */
int roadLayer(vec2 p,bool raised) {
  if (beyond(p)>-.1) return -1;
  ivec2 at = ivec2(tiled(p));
  at.x += textureSize(slots,0).x/2;
  ivec4 slot = texelFetch(slots,at,0);
  return raised ? slot.y : slot.x;
}
$shadows
vec3 apart = vec3(0.); // from the eye to the surface where that is known better than p-eye, which is rounded to a centimetre
float lit(vec3 p,vec3 n) {
  float s = cityLight(p,n);
  if (!dynamicShadows) return s;
  vec3 c = (sunMoving*vec4((apart==vec3(0.) ? p-eye : apart)+n*slack.x,1.)).xyz*.5+.5;
  float edge = max(abs(c.x-.5),abs(c.y-.5));
  if (edge>=.5) return s;
  float px = 1./float(textureSize(shadowMoving,0).x), moving = 0.;
  for (int j=0;j<4;j++)
    moving += texture(shadowMoving,vec3(c.xy+px*(vec2(j&1,j>>1)-.5),c.z-slack.y));
  return min(s,mix(moving*.25,1.,smoothstep(.42,.5,edge)));
}
$materials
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

//// landVertex
//// One indexed grid with a skirt, used for tiles with ground of their own, blocks of the coarse ground and the land around.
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
}

//// landFragment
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
  vec2 dx = dFdx(p), dy = dFdy(p);
  float reach = distance(world,eye), paved = 0., hurt = harms>0 && !outside ? torn(vec3(p,-1e3)) : -9.;
  if (!outside && reach<ROAD_FAR) {
    int roads = roadLayer(p,false);
    if (roads>=0) {
      vec4 road = roadAt(p,dx,dy,roads,reach,image);
      image = mix(image,road.rgb/1.12,road.a);
      sea *= 1.-road.a;
      paved = road.a;
    }
  }
  // The mapped bay runs under piers and boats, which are pale in the photo. Shallows over sand are pale too, but blue and green.
  float shallow = smoothstep(.05,.16,min(image.g,image.b)-image.r);
  if (!outside) sea *= 1.-(1.-shallow)*smoothstep(.36,.52,dot(image,vec3(.4,.4,.2)));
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
  // Only level, grey ground is paved. The rest is soil.
  float dull = max(image.r,max(image.g,image.b))-min(image.r,min(image.g,image.b));
  paved = max(paved,smoothstep(.09,.05,dull)*smoothstep(.985,.996,n.z));
  grass *= 1.-paved;
  sand = max(sand,(1.-grass)*(1.-paved));
  // Hard shadows in the photo are blue on pale concrete. Pools are bluer still.
  float blue = min(image.g,image.b)-image.r;
  vec3 plain = mix(image,vec3(dot(image,vec3(.2,.4,.4))),smoothstep(.02,.07,blue)*(1.-smoothstep(.2,.3,blue))*(1.-grass)*(1.-sea));
  if (hurt>-1.) {
    // Scorched earth, hollowed out towards the middle.
    float burnt = smoothstep(-.8,.1,hurt+.35*(noise(p*.6)-.5));
    plain = mix(plain,vec3(.115,.1,.085)*(.6+.9*noise(p*1.9)),.93*burnt);
    grass *= 1.-burnt;
    n = normalize(n+vec3(torn(vec3(p.x+.6,p.y,-1e3))-hurt,torn(vec3(p.x,p.y+.6,-1e3))-hurt,0.)*5.*smoothstep(-.5,0.,hurt));
  }
  vec3 rgb = groundLight(plain*1.12,world,n,grass,sand);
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
    float calm = 1.-.85*smoothstep(3.,16.,max(length(dx),length(dy))); // waves smaller than a pixel would only sparkle
    p += seconds*vec2(.56,.32);
    vec2 slope = vec2(noise(p*.11)-noise(p*.11+7.),noise(p*.13+31.)-noise(p*.13+47.))
               + .7*vec2(noise(p*.45)-noise(p*.45+7.),noise(p*.41+3.)-noise(p*.41+17.))*exp(-dist/2500.);
    vec3 w = normalize(vec3(slope*.05*calm,1.));
    vec3 r = reflect(d,w); r.z = abs(r.z);
    float fresnel = .03+.97*pow(1.-max(0.,dot(-d,w)),5.);
    vec3 deep = mix(vec3(.07,.24,.27),image,.42+.14*shallow*smoothstep(.2,.42,image.g))*(skylight()*1.2+.7*sunlight());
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
}

//// cityVertex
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
}

//// cityFragment
in vec3 world, bary, wall;
flat in vec3 normal, kind;
uniform int region;   // 1 Florida Sim: Cuba lies south of its middle, the Keys up to 95 km north of it, and then the mainland. 2 Hormuz Sim
out vec4 color;
// The paints of Havana, of the wooden houses in the Keys and of Homestead's stucco, and those of shutters.
const vec3 HAVANA[10] = vec3[10](vec3(.80,.66,.42),vec3(.60,.71,.75),vec3(.63,.74,.65),vec3(.81,.63,.57),vec3(.84,.78,.65),vec3(.78,.53,.43),vec3(.82,.80,.75),vec3(.66,.64,.59),vec3(.48,.66,.66),vec3(.86,.77,.52));
const vec3 KEYS[10] = vec3[10](vec3(.86,.86,.84),vec3(.88,.88,.85),vec3(.84,.85,.85),vec3(.87,.83,.68),vec3(.71,.80,.85),vec3(.72,.82,.76),vec3(.87,.75,.70),vec3(.86,.86,.83),vec3(.74,.75,.74),vec3(.80,.78,.86));
const vec3 STUCCO[10] = vec3[10](vec3(.84,.78,.66),vec3(.87,.85,.80),vec3(.86,.74,.62),vec3(.86,.80,.62),vec3(.80,.62,.53),vec3(.76,.78,.70),vec3(.84,.83,.80),vec3(.78,.70,.60),vec3(.83,.69,.60),vec3(.72,.77,.80));
// Dubai's render, stone and white paint, and the earth colours of the towns across the strait.
const vec3 GULF[10] = vec3[10](vec3(.88,.84,.76),vec3(.84,.77,.65),vec3(.90,.88,.84),vec3(.80,.71,.58),vec3(.86,.80,.69),vec3(.76,.68,.57),vec3(.91,.89,.86),vec3(.82,.75,.66),vec3(.74,.64,.52),vec3(.87,.82,.74));
const vec3 IRAN[10] = vec3[10](vec3(.72,.58,.44),vec3(.82,.77,.67),vec3(.66,.52,.40),vec3(.79,.74,.66),vec3(.63,.61,.57),vec3(.77,.66,.51),vec3(.86,.83,.76),vec3(.70,.63,.53),vec3(.60,.47,.37),vec3(.80,.72,.58));
// The glass of towers, and the sheets of sheds.
const vec3 TINTS[6] = vec3[6](vec3(.13,.27,.42),vec3(.14,.33,.34),vec3(.33,.25,.17),vec3(.22,.27,.32),vec3(.36,.47,.54),vec3(.10,.19,.31));
const vec3 SHEETS[5] = vec3[5](vec3(.84,.83,.79),vec3(.78,.73,.63),vec3(.70,.76,.80),vec3(.88,.87,.85),vec3(.72,.70,.66));
const vec3 TRIMS[5] = vec3[5](vec3(.16,.30,.52),vec3(.58,.16,.13),vec3(.18,.40,.30),vec3(.80,.52,.16),vec3(.36,.37,.40));
const vec3 LEAF[6] = vec3[6](vec3(.17,.34,.27),vec3(.18,.32,.47),vec3(.33,.21,.14),vec3(.74,.74,.70),vec3(.24,.47,.48),vec3(.44,.36,.26));
// How much of a pixel falls inside the bars of width w centred in each unit cell.
float bars(float x,float w) {
  float soft = max(fwidth(x),.0001);
  float edge = abs(fract(x)-.5);
  return mix(1.-smoothstep(w*.5-soft*.5,w*.5+soft*.5,edge),w,smoothstep(.35,.9,soft));
}
void main() {
  float hurt = harms>0 ? torn(world) : -9.;
  if (hurt>0.) discard;
  if (casting!=0) return;
  float seed = kind.x, tall = kind.y, far = distance(world,eye);
  vec2 dx = dFdx(world.xy), dy = dFdy(world.xy);
  float close = 1.-smoothstep(90.,420.,far);
  vec3 rgb, emit = vec3(0), n = normal;
  vec3 image = photoAt(world.xy);
  float a = hash(vec3(seed,1.,7.)), b = hash(vec3(seed,2.,7.));
  bool tropics = region==1, gulf = region==2;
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
      int roads = far<ROAD_FAR ? roadLayer(world.xy,true) : -1;
      if (roads>=0) {
        vec4 road = roadAt(world.xy,dx,dy,roads,far,image);
        rgb = mix(rgb,road.rgb,road.a);
      }
    } else if (kind.z>1.5) {
      // Courses of tile or shingle run level across the slope.
      float course = fract(world.z*4.2);
      if (tropics && world.y>0. && world.y<95000.) {
        // The Keys have tin roofs, whose seams run down the slope.
        float seam = dot(world.xy,normalize(vec2(-normal.y,normal.x)))/.42;
        rgb *= 1.+close*(1.-smoothstep(.25,.7,fwidth(seam)))*(.12*smoothstep(.1,.0,abs(fract(seam)-.5))-.18*smoothstep(.1,.0,abs(fract(seam)-.66)));
      } else rgb *= 1.-close*.2*smoothstep(.72,.98,course)*(1.-smoothstep(.2,.7,fwidth(world.z*4.2)));
    } else {
      rgb *= 1.+close*.16*(noise(world.xy*9.)-.5);
      if (region>0) {
        // Sheets of roofing with their seams, stains where rain stands, and patches.
        vec2 q = mat2(cos(a*6.),sin(a*6.),-sin(a*6.),cos(a*6.))*world.xy;
        float mid = 1.-smoothstep(160.,700.,far), stain = noise(q*.23)*.65+noise(q*.9)*.35;
        rgb *= 1.-mid*.17*smoothstep(.4,.8,stain)-close*.13*smoothstep(.47,.5,abs(fract(q.x)-.5))*(1.-smoothstep(.2,.6,fwidth(q.x)));
        rgb = mix(rgb,tropics && world.y<0. ? vec3(.52,.36,.29) : vec3(.74),mid*.3*step(.85,hash(vec3(floor(q*vec2(.21,.13)),seed))));
      }
    }
  } else if (seed<.5) {
    rgb = vec3(.56,.56,.55)*(1.+close*.12*(noise(vec2(wall.x,wall.y)*1.7)-.5));
  } else {
    if (tall>7.4) tall -= .9;            // the parapet above the roof is plain wall
    bool parapet = wall.y>tall, house = tall<9.;
    // San Diego stucco and concrete, with more glass the taller the building is.
    vec3 paint = a<.3 ? vec3(.74,.70,.63) : a<.55 ? vec3(.66,.60,.51) : a<.75 ? vec3(.72,.72,.70)
               : a<.88 ? vec3(.57,.50,.44) : vec3(.60,.44,.36);
    bool glass = tall>38. && b>.45, balconies = !glass && tall>14. && b<.3;
    bool cuba = tropics && world.y<0., keys = tropics && !cuba && world.y<95000.;
    int shade = int(a*9.99);
    if (tropics) paint = cuba ? HAVANA[shade] : keys ? KEYS[shade] : STUCCO[shade];
    // In the Gulf: 0 framed windows, 1 ribbons, 2 loggias, 3 strips of glass from top to bottom, 4 small windows and darker bays.
    int style = gulf ? int(hash(vec3(seed,3.,7.))*4.99) : -1;
    bool shed = gulf && wall.z>38. && tall>4.5 && tall<13. && b>.3, iran = gulf && world.y>50000.;
    if (gulf) {
      // The satellite knows the tone of each roof, and walls are much like it unless it is of red tiles.
      vec3 roof = photoAt(world.xy-normal.xy*2.5);
      paint = mix(iran ? IRAN[shade] : GULF[shade],min(roof*1.1,vec3(.93)),.4*(1.-smoothstep(.1,.2,roof.r-roof.g)));
      glass = !iran && tall>34. && b>.34;
      balconies = !glass && tall>12. && style==2;
    }
    if (tall>38.) paint = mix(paint,vec3(.62,.63,.63),.55);
    float floors = max(1.,round(tall/3.5)), bays = max(1.,round(wall.z/(glass ? 1.7 : 2.6+2.*b)));
    vec2 grid = vec2(wall.x/max(wall.z,.1)*bays,wall.y/max(tall,.1)*floors);
    vec2 cell = fract(grid), room = floor(grid);
    bool shop = !house && room.y<.5 && b>.12;
    vec2 open = glass ? vec2(.9,.8) : house ? vec2(.34,.4) : shop ? vec2(.86,.74) : balconies ? vec2(.8,.62) : vec2(.56,.5);
    // Havana has tall windows behind shutters. Houses in the Keys are of boards, with the shutters beside the windows.
    bool old = cuba && !glass && !balconies, wooden = keys && house;
    if (old) open = shop ? vec2(.6,.8) : vec2(.4,.72);
    if (wooden) open = vec2(.3,.46);
    bool ribbon = gulf && !glass && !house && !shop && style==1;
    if (gulf && !glass && !shop) open = house ? vec2(.38,.5) : ribbon ? vec2(1.,.46) : style==3 ? vec2(.5,.93) : style==4 ? vec2(.42,.56) : open;
    float pane = (ribbon ? 1. : bars(grid.x,open.x))*bars(grid.y,open.y), around = 0., leaf = 0.;
    vec3 shutter = LEAF[int(b*5.99)];
    if (old) around = bars(grid.x,open.x+.13)*bars(grid.y,min(.97,open.y+.1))-pane;
    else if (tropics && house) around = bars(grid.x,open.x+.07)*bars(grid.y,open.y+.07)-pane;
    if (wooden) leaf = max(0.,bars(grid.x,open.x*1.95)*bars(grid.y,open.y)-pane-around*.5)*step(.3,b);
    if (gulf && (house || style==0) && !glass && !shop) {
      vec2 o = (cell-.5)/open*2.;
      if (house && style<3 && o.y>.1) pane *= 1.-close*smoothstep(.9,1.1,length(vec2(o.x,(o.y-.1)/.9))); // round arches
      around = max(0.,bars(grid.x,open.x+.1)*bars(grid.y,open.y+.09)-pane);
    }
    if (wall.z<1.2 || parapet || shed) pane = around = leaf = 0.;
    // Houses skip some windows and have a door by the ground.
    if (house && !cuba && hash(vec3(room,seed+8.))<.25) { pane *= 1.-close; around *= 1.-close; leaf *= 1.-close; }
    vec3 d = normalize(world-eye), r = reflect(d,normal);
    float fresnel = .16+.84*pow(1.-abs(dot(d,normal)),4.);
    vec3 pale = glass ? (gulf ? TINTS[int(hash(vec3(seed,4.,7.))*5.99)] : mix(vec3(.16,.25,.3),vec3(.22,.3,.32),a)) : vec3(.12,.14,.16);
    // A window sits back from the wall: its head is in shade and its frame catches light.
    vec2 off = abs(cell-.5)/open;
    float frame = pane*smoothstep(.40,.47,max(off.x,off.y))*close;
    float reveal = close*pane*smoothstep(.16,.5,(cell.y-.5)/open.y);
    // A lighter curtain or blind in some rooms.
    float blind = close*step(.6,hash(vec3(room,seed+2.)))*step(cell.y,.5+open.y*.5)*step(.5-open.y*.1,cell.y);
    vec3 inside = mix(pale,vec3(.52,.5,.46),glass ? 0. : blind*.6);
    rgb = paint*(.94+.1*hash(vec3(room.y,seed,2.)))*(1.+close*.1*(noise(vec2(wall.x*.5,wall.y*.16)*3.)-.5));
    float mid = 1.-smoothstep(140.,600.,far), shut = 0., slats = 1.-.3*close*bars(wall.y/.09,.4)*(1.-smoothstep(.3,.9,fwidth(wall.y/.09)));
    if (cuba) {
      // Paint that peels to the plaster, and dark streaks below the roof's edge.
      vec2 q = vec2(wall.x+seed*3.1,wall.y);
      float worn = noise(q*vec2(.35,.5))*.55+noise(q*1.7)*.3+noise(q*6.)*.15;
      rgb = mix(rgb,vec3(.55,.52,.46)*(.8+.4*noise(q*3.)),mid*.75*smoothstep(.72-.26*b,.78-.26*b,worn));
      rgb *= 1.-mid*.34*noise(vec2(q.x*2.3,q.y*.12))*smoothstep(tall-3.5,tall+.5,wall.y);
      if (parapet) rgb *= 1.-close*.45*bars(wall.x/.34,.5)*step(.35,b)*smoothstep(.15,.2,wall.y-tall)*smoothstep(.78,.72,wall.y-tall);
      // Shutters are closed at some windows, and stand ajar at the others.
      if (old) shut = max(step(.52,hash(vec3(room,seed+6.))),smoothstep(.2,.24,off.x))*mid;
      inside = mix(inside,shutter*slats*(1.-.5*close*smoothstep(.03,.0,abs(cell.x-.5))),shut);
    } else if (wooden) {
      float board = wall.y/.17;
      rgb *= 1.-close*.2*smoothstep(.78,1.,fract(board))*(1.-smoothstep(.3,.9,fwidth(board)));
      rgb = mix(rgb,vec3(.88),close*(1.-step(.16,min(wall.x,wall.z-wall.x))));
    } else if (region>0 && !glass) rgb = mix(rgb,vec3(.86,.85,.82),mid*smoothstep(tall-.32,tall-.28,wall.y)); // a white edge below the roof
    if (shed) {
      // Ribbed sheets, a coloured band below the roof, and roller doors.
      float rib = wall.y<1. ? 0. : bars(wall.x/.34,.5)*(1.-smoothstep(.3,.9,fwidth(wall.x/.34))), door = abs(fract(wall.x/13.+a)-.5)*13.;
      rgb = SHEETS[int(a*4.99)]*(.95+.06*noise(wall.xy*.4))*(1.-close*.12*rib);
      rgb = mix(rgb,TRIMS[int(b*4.99)],mid*smoothstep(tall-1.1,tall-1.,wall.y));
      float open_ = (1.-smoothstep(2.1,2.1+fwidth(wall.x),door))*(1.-smoothstep(4.1,4.1+fwidth(wall.y),wall.y));
      rgb = mix(rgb,vec3(.50,.52,.54)*(1.-.25*close*bars(wall.y/.22,.4)*(1.-smoothstep(.3,.9,fwidth(wall.y/.22)))),open_*mid);
    } else if (gulf && !glass && !house && style>2) {
      // Bays in a second colour, which run from the shops to the roof.
      float bay = step(.5,hash(vec3(mod(room.x,4.),seed,6.)))*(1.-smoothstep(.4,1.,fwidth(grid.x)));
      rgb = mix(rgb,iran ? paint*.72 : mix(paint*.68,vec3(.52,.34,.25),.35*step(.5,a)),bay*mid*.8);
    }
    if (iran && !glass) rgb *= 1.-close*.1*bars(wall.y/.09,.25)*(1.-smoothstep(.3,.9,fwidth(wall.y/.09)));
    rgb = mix(rgb,mix(vec3(.84,.83,.79),paint*1.12,cuba ? .5 : 0.),around*mid);
    rgb = mix(rgb,shutter*slats,leaf*mid);
    rgb = mix(rgb,inside,pane);
    pane *= 1.-shut;
    frame *= 1.-shut;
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
  if (hurt>-1.4) {
    // Through a hole one sees the back of the other walls. Round it everything is black with soot.
    if (dot(normal,world-eye)>0.) { rgb = vec3(.5,.47,.42)*(.75+.4*noise(wall.xy*1.3)); emit = vec3(0.); n = -normal; }
    float soot = smoothstep(-1.1,0.,hurt+.5*(noise(world.xy*.5+world.z*.4)-.5));
    rgb *= 1.-.8*soot;
    emit *= 1.-soot;
  }
  rgb = (kind.z>.5 && wall.z>.05 && kind.z<1.5 ? groundLight(rgb,world,n,0.,0.) : shine(rgb,world,n))+emit;
  color = vec4(air(wireframe(rgb,world,wires(bary)),world),1.);
}

//// markVertex
//// Landmarks: models of their own, with a table of materials (tools/beam_landmarks/kit.py).
layout(location=4) in vec4 stand;    // for what comes many times: where it stands and its heading
layout(location=5) in float size;
layout(location=0) in vec3 place;
layout(location=1) in vec3 facing;
layout(location=2) in vec2 spot;     // along and up the wall, in 1/20 m
layout(location=3) in float material;
uniform int posed;                   // for what leans: ships that sink, and missiles
uniform mat3 pose;
out vec3 world, normal;
out vec2 wall, quad;
flat out int look;
void main() {
  mat2 turn = mat2(cos(stand.w),sin(stand.w),-sin(stand.w),cos(stand.w));
  world = (posed==1 ? pose*place : vec3(turn*place.xy,place.z))*size+stand.xyz;
  normal = posed==1 ? pose*facing : vec3(turn*facing.xy,facing.z);
  wall = spot*.05;
  look = int(material+.5);
  int k = gl_VertexID%4;
  quad = vec2(k==1||k==2,k>1);
  gl_Position = project(world);
}

//// puffVertex
//// The smoke behind a missile: round puffs that face the camera, each with its own place, age from 0 to 1, and size.
layout(location=0) in vec4 puff;     // where, and its age
layout(location=1) in vec2 kind;     // metres across, and a number of its own
out vec2 at;
out float age, seed;
out vec3 world;
const vec2 corners[6] = vec2[6](vec2(-1,-1),vec2(1,-1),vec2(1,1),vec2(-1,-1),vec2(1,1),vec2(-1,1));
void main() {
  at = corners[gl_VertexID];
  age = puff.w; seed = kind.y;
  // Never thinner than about a pixel, so that a far trail stays a line.
  float wide = max(kind.x*(.5+3.2*sqrt(age)),distance(puff.xyz,eye)/lens.x*.0016);
  world = puff.xyz+(axes[0]*at.x+axes[1]*at.y)*wide;
  gl_Position = project(world);
}

//// puffFragment
in vec2 at;
in float age, seed;
in vec3 world;
out vec4 color;
void main() {
  float r = length(at), body = (1.-smoothstep(.25,1.,r+.45*(noise(at*2.1+seed*17.)-.5)));
  float thick = body*.62*pow(1.-age,1.4);
  if (thick<.004) discard;
  vec3 smoke = vec3(.86,.85,.83)*(sunlight()*(.55+.25*at.y)+skylight()*.8);
  float hot = smoothstep(.035,0.,age);
  color = vec4(air(mix(smoke,vec3(7.,3.2,.9),hot),world)*thick,thick);
}

//// markFragment
uniform sampler2D materials;
uniform int ruin;   // 1 for rubble, which lies in the holes that bombs tear, and 2 for the insides of buildings, which show round them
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
  float hurt = harms>0 ? torn(world) : -9.;
  if (ruin!=1 && hurt>0. || ruin==2 && hurt<-.5) discard;
  if (kind==9) {
    // A lattice or a net: bars and diagonals, and the gaps between them.
    vec2 g = wall/size.x, f = abs(fract(g)-.5), s = fwidth(g);
    float line = max(max(f.x,f.y),.5-.7*min(abs(fract(g.x+g.y)-.5),abs(fract(g.x-g.y)-.5)));
    float some = max(s.x,s.y);
    if (some>.5 ? hash(vec3(gl_FragCoord.xy,1.))>1.6*size.y : line<.5-.5*size.y) discard;
  }
  if (casting!=0) return;
  float far = distance(world,eye), close = 1.-smoothstep(90.,420.,far);
  vec2 dx = dFdx(world.xy), dy = dFdy(world.xy);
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
  } else if (kind==10) {
    int roads = far<ROAD_FAR ? roadLayer(world.xy,true) : -1;
    vec4 road = roads>=0 ? roadAt(world.xy,dx,dy,roads,far,rgb) : vec4(0);
    rgb = mix(rgb*(.93+.13*grime),road.rgb,road.a);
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
  if (hurt>-1.4) {
    float soot = ruin==1 ? .35+.5*noise(world.xy*.4) : smoothstep(-1.1,0.,hurt+.5*(noise(world.xy*.5+world.z*.4)-.5));
    rgb *= 1.-.8*soot;
    emit *= 1.-soot;
  }
  rgb = shine(rgb,world,n)+emit;
  vec2 f = quad;
  float line = wires(f.x>f.y ? vec3(1.-f.x,f.x-f.y,f.y) : vec3(1.-f.y,f.y-f.x,f.x));
  color = vec4(air(wireframe(rgb,world,line),world),1.);
}

//// grassVertex
//// Blades of grass round the camera, in clumps on a grid that moves with it a cell at a time. They take their colour from the photo.
layout(location=0) in vec2 blade;    // across from -1 to 1, and up from 0 to 1, of one of the clump's blades
layout(location=1) in float which;
uniform vec4 lawn;                   // the grid: its corner in cells, metres a cell, and cells a side
uniform vec2 ring;                   // metres from the eye at which this grid starts and ends
uniform float seconds;
out vec3 world, normal, tint;
void main() {
  gl_Position = vec4(2.,2.,2.,1.);
  ivec2 at = ivec2(lawn.xy)+ivec2(gl_InstanceID%int(lawn.w),gl_InstanceID/int(lawn.w));
  vec3 key = vec3(at&1023,which);
  vec2 p = (vec2(at)+vec2(hash(key),hash(key+7.)))*lawn.z;
  float away = distance(p,eye.xy);
  if (away<ring.x || away>ring.y || dot(vec3(p,0.)-vec3(eye.xy,0.),axes[2])<-6.-abs(axes[2].z)*30. || beyond(p)>-2.) return;
  vec2 q = tiled(p), f = fract(q);
  ivec4 slot = texelFetch(slots,ivec2(q),0);
  if (slot.z<0 || max(slot.x,slot.y)<0 || textureLod(shore,vec3(f,slot.z),0.).r>.3) return;
  int road = texelFetch(slots,ivec2(q)+ivec2(textureSize(slots,0).x/2,0),0).x;
  if (road>=0 && texelFetch(lanes,ivec3(f*vec2(textureSize(lanes,0).xy),road),0).a>.5) return;
  vec3 image = neutral(slot.y>=0 ? textureLod(sharp,vec3(f,slot.y),0.).rgb : textureLod(photo,vec3(f,slot.x),0.).rgb);
  // Green ground, or dry grass, which is yellow but darker than sand.
  float grey = dot(image,vec3(.33,.45,.22)), warm = max(image.r,image.g)-image.b;
  float lush = max(smoothstep(.004,.05,image.g-max(image.r,image.b)),.8*smoothstep(.05,.11,warm)*smoothstep(.5,.4,grey));
  if (lush<.2+.7*hash(key+3.) || harms>0 && torn(vec3(p,-1e3))>-.6) return;
  // The ground as landVertex lays it: two triangles to a cell.
  vec2 g = f*100.;
  ivec2 c = ivec2(g)+1;
  g = fract(g);
  float z10 = texelFetch(relief,ivec3(c+ivec2(1,0),slot.z),0).r, z01 = texelFetch(relief,ivec3(c+ivec2(0,1),slot.z),0).r;
  float ground = g.x+g.y<1. ? (1.-g.x-g.y)*texelFetch(relief,ivec3(c,slot.z),0).r+g.x*z10+g.y*z01
                            : (g.x+g.y-1.)*texelFetch(relief,ivec3(c+1,slot.z),0).r+(1.-g.x)*z01+(1.-g.y)*z10;
  float far = distance(vec3(p,ground),eye), spin = 6.2832*hash(key+11.), r = hash(key+17.);
  float high = mix(.1,.36,noise(p*.09))*(.55+.75*r)*(1.-smoothstep(.72*ring.y,ring.y,far));
  if (high<.02) return;
  vec2 side = vec2(cos(spin),sin(spin)), lean = vec2(-side.y,side.x)*(.25+.5*hash(key+23.));
  float gust = sin(seconds*1.9+p.x*.21+p.y*.13)*.5+sin(seconds*3.7+r*6.)*.2;
  lean += vec2(.22,.1)*(.4+gust);
  float wide = (.0035+.0009*far)*(1.-.92*blade.y*blade.y);
  world = vec3(p+side*blade.x*wide+lean*high*blade.y*blade.y,ground+high*blade.y-.01);
  normal = normalize(vec3(lean*.6+side*blade.x*.35,1.));
  tint = image*mix(vec3(.62,.64,.6),vec3(1.3,1.32,1.12),blade.y)*(.78+.44*hash(key+29.));
  gl_Position = project(world);
}

//// grassFragment
in vec3 world, normal, tint;
out vec4 color;
void main() {
  color = vec4(air(shine(tint*1.12,world,normalize(normal)),world),1.);
}

//// treeVertex
//// Broad crowns and palms, each a unit shape scaled to the tree the lidar measured.
layout(location=0) in vec2 place;
layout(location=1) in vec2 size;     // height and radius in decimetres
layout(location=2) in vec3 shape;    // unit crown (z from 0 to 1), or the trunk (z below 0)
layout(location=3) in float z;        // the ground there
uniform vec3 part;
uniform bool palm;
out vec3 world, bary, normal, leaf;
out float bushy;                      // 1 on a broad crown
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
  bushy = float(!trunk && !palm);
  leaf = trunk ? vec3(.33,.28,.21) : palm ? mix(vec3(.22,.28,.12),vec3(.33,.36,.17),hash(vec3(place,2.)))
       : mix(vec3(.17,.23,.11),vec3(.30,.33,.18),hash(vec3(place,2.)));
  int k = gl_VertexID%3;
  bary = vec3(k==0,k==1,k==2);
  gl_Position = project(world);
}

//// treeFragment
in vec3 world, bary, normal, leaf;
in float bushy;
out vec4 color;
void main() {
  if (harms>0 && torn(world)>-.35) discard;
  if (casting!=0) return;
  float close = 1.-smoothstep(60.,380.,distance(world,eye));
  vec3 rgb = mix(leaf,photoAt(world.xy)*.8,.35)*(.8+.4*noise(world.xy*1.7+world.z));
  // Clumps of leaves and the gaps between them, through which the sky shows at the rim.
  vec3 w = mat3(.8,-.5,-.3,.5,.86,-.2,.33,.1,.93)*world*2.2;  // turned, so no axis shows
  float clump = (noise(w.xy)+noise(w.yz+7.)+noise(w.zx+13.))*.333, leaves = (noise(w.xy*4.7)+noise(w.yz*4.7+3.)+noise(w.zx*4.7+5.))*.333;
  if (bushy>.5 && abs(dot(normalize(normal),normalize(eye-world)))<close*(1.5*leaves+.9*clump-.78)) discard;
  rgb *= 1.+close*(1.5*(clump-.5)+1.9*(leaves-.5));
  vec3 n = normalize(normal+close*.5*(vec3(noise(world.yz*4.),noise(world.xz*4.+9.),noise(world.xy*4.+5.))-.5));
  rgb = shine(rgb,world,n)*1.1;
  color = vec4(air(wireframe(rgb,world,wires(bary)*.6),world),1.);
}

//// carVertex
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
  vec3 s = shape.xyz*((shape.w<3.5 || shape.w>6.5) && pick>.76 ? vec3(1.15,1.05,1.3) : vec3(1.));
  mat2 turn = mat2(cos(a),sin(a),-sin(a),cos(a));
  world = vec3(p+turn*s.xy,(moving>.5 ? spot.z : (spot.z>32767. ? spot.z-65536. : spot.z)*.1)+s.z);
  normal = vec3(turn*face.xy,face.z);
  bool parked = moving<.5 || number<0.;  // its lights are off
  look = vec2(parked && shape.w>1.5 && shape.w<3.5 ? 7. : shape.w,hash(vec3(who,4.)));
  gl_Position = distance(vec3(p,world.z),eye)>2600. ? vec4(2.,2.,2.,1.) : project(world);
}

//// carFragment
in vec3 world, normal;
flat in vec2 look;
out vec4 color;
void main() {
  if (harms>0 && torn(world+vec3(0.,0.,1.))>-.1) discard;
  if (casting!=0) return;
  float c = look.y;
  vec3 paint = c<.3 ? vec3(.86) : c<.5 ? vec3(.12,.12,.13) : c<.7 ? vec3(.5,.52,.54) : c<.8 ? vec3(.5,.08,.07)
             : c<.9 ? vec3(.1,.2,.42) : vec3(.33,.32,.28);
  if (look.x>6.5) {                    // tyres and trim
    color = vec4(air(wireframe(shine(vec3(.075),world,normalize(normal)),world,0.),world),1.);
    return;
  }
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
}

//// lampVertex
layout(location=0) in vec3 lamp;
uniform float pixels;
out vec3 tint;
void main() {
  gl_Position = project(lamp);
  float d = distance(lamp,eye);
  gl_PointSize = clamp(pixels*4.5/d,2.6,30.);
  tint = mix(vec3(1.,.66,.3),vec3(1.,.9,.75),step(.7,hash(lamp)))*dark()*clamp(4200./d,.45,1.);
}

//// lampFragment
in vec3 tint;
out vec4 color;
void main() {
  float r = length(gl_PointCoord-.5)*2.;
  color = vec4(tint*(pow(max(0.,1.-r),2.)*.9+smoothstep(.4,.1,r)*.6),1.);
}

//// poolVertex
//// The pools of light under the lamps, painted from above.
layout(location=0) in vec3 lamp;
uniform float pixels;
void main() {
  gl_Position = vec4((lamp.xy-pool.xy)/pool.z,0.,1.);
  gl_PointSize = pixels;
}

//// poolFragment
out vec4 color;
void main() {
  float r = 2.*length(gl_PointCoord-.5);
  color = vec4(r<.4 ? mix(.8,.33,r/.4) : max(0.,mix(.33,0.,(r-.4)/.6)));
}

//// traceVertex
//// A tile's roads seen from above, for lanes: beam-detail.ts makes the ribbons. The first pass leaves a margin beyond their edges,
//// and the second fills in all that lies within them.
layout(location=0) in vec2 spot;     // metres east and north of the middle of the tile
layout(location=1) in vec4 ribbon;   // metres to the right of the line and along it, its direction, its code
out vec4 found;
void main() {
  found = ribbon;
  gl_Position = vec4(spot.x/500.,-spot.y/500.,0.,1.); // the first row lies in the north
}

//// traceFragment
in vec4 found;
uniform bool margin;
out vec4 color;
void main() {
  int code = int(found.a+.5);
  vec2 reach = reachOf(code);
  if (margin==(min(found.r+reach.x,reach.y-found.r)>=0.)) discard;
  color = vec4(found.r,mod(found.g,48.768),found.b,code);
}

//// boardVertex
//// The green signs over freeways: panels with a picture of their text.
layout(location=0) in vec3 place;
layout(location=1) in vec2 spot;
out vec3 world;
out vec2 uv;
void main() {
  world = place;
  uv = spot;
  gl_Position = project(place);
}

//// boardFragment
uniform sampler2D words;
in vec3 world;
in vec2 uv;
out vec4 color;
void main() {
  if (casting!=0) return;
  vec3 n = normalize(cross(dFdx(world),dFdy(world)));
  if (dot(n,eye-world)<0.) n = -n;
  vec3 rgb = uv.x<0. ? vec3(.5,.52,.53) : texture(words,uv).rgb; // its back is bare metal
  color = vec4(air(shine(rgb,world,n)+dark()*rgb*.5,world),1.);
}

//// wireVertex
//// Power lines. A line on the screen is a pixel wide at any distance, so it fades to what a wire of 3 cm would cover.
layout(location=0) in vec3 place;
out vec3 world;
void main() {
  world = place;
  gl_Position = project(place);
}

//// wireFragment
in vec3 world;
out vec4 color;
void main() {
  float far = distance(world,eye);
  color = vec4(air(vec3(.1)+.12*skylight(),world),min(.7,17./far)*(1.-smoothstep(700.,1300.,far)));
}

//// craftVertex
//// An aircraft one flies: its model stands nose to x, up y and right wing to z, and its rotors turn about their pivots.
layout(location=0) in vec3 position;
layout(location=1) in vec3 normal;
layout(location=2) in vec4 finish;
uniform mat3 body;
uniform vec3 place, pivot, axis;
uniform vec3 off;    // place from the eye: far from the middle of a large map the difference of the two would be too coarse, and it would shake
uniform vec2 turn;   // about the axis: cosine and sine
uniform vec2 iris;   // of a fighter's nozzle: how far its petals reach behind the pivot, and by what share they open
uniform float tip, metre; // the right wingtip, and how many metres a unit is
uniform vec3 petals; // of the X-BAT's nozzle: where they are hinged, how far behind that they end, and by what share they open there
uniform vec2 steer;  // how far they push the jet up and to the right
centroid out vec3 world, facing;
centroid out vec4 paint;
centroid out vec3 skin; // where it lies on the aircraft, in metres
centroid out vec3 away; // from the eye
out float side;
vec3 rotate(vec3 p) { return p*turn.x+cross(axis,p)*turn.y+axis*dot(axis,p)*(1.-turn.x); }
void main() {
  vec3 own = position;
  if (iris.y!=0. && own.x<0.) own.yz *= 1.-iris.y*own.x/iris.x;
  own = rotate(own)+pivot;
  skin = (position+pivot)*metre;
  float aft = petals.x-own.x;
  if (aft>0. && length(own.yz)<.16) own.yz = own.yz*(1.+petals.z*aft/petals.y)+steer*aft;
  side = own.z/tip;
  world = place+body*own;
  away = off+body*own;
  facing = body*rotate(normal);
  paint = finish;
  gl_Position = casting==0 ? view(away) : casting==3 ? sunMoving*vec4(away,1.) : project(world);
}

//// craftFragment
centroid in vec3 world, facing, skin, away;
centroid in vec4 paint;
in float side;
uniform bool ghost, glass, worn; // a fighter, which shows its wear and shines as its paint and metal really do
uniform float hot; // how much a burner glows
uniform int seat;  // 0 seen from outside, 1 the cockpit that one sits in, 2 the jet round it, without the plainer one of its own
uniform vec3 cut[8]; // the boxes round that, by two corners each, metres
out vec4 color;
$wear
// Light off a rough surface (GGX): how much of it comes this way.
float glint(float nh,float lh,float rough) {
  float a = rough*rough, d = nh*nh*(a*a-1.)+1.;
  return a*a/(d*d*max(.1,lh*lh)*(4.*rough+2.));
}
vec3 fighter(vec3 base,float rough,vec3 n,vec3 toward,bool metal,bool coat) {
  if (seat!=1) wear(skin,1.-smoothstep(.003,.02,length(fwidth(skin))),metal,base,rough,n);
  vec3 h = normalize(sun+toward);
  float nv = clamp(dot(n,toward),0.,1.), nl = max(0.,dot(n,sun)), nh = max(0.,dot(n,h)), lh = max(0.,dot(sun,h));
  float edge = pow(1.-nv,5.), low = metal ? 1. : .04, sunny = nl>0. ? lit(world,n) : 0.;
  vec3 back = reflect(-toward,n), seen = environment(back,rough)*mix(.45,1.,smoothstep(-.1-rough,.1+rough,back.z));
  float spark = min(3.,glint(nh,lh,rough)*(low+(1.-low)*pow(1.-lh,5.)))*nl*sunny;
  if (metal) return base*(seen*1.05+sunlight()*spark*.9)+seen*edge*.5*(1.-rough);
  vec3 rgb = shine(base,world,n)+sunlight()*min(.17,spark)*2.1+seen*(low+(max(1.-rough,low)-low)*edge)*.9;
  if (coat) rgb += environment(back,.12)*(.03+.5*edge)+sunlight()*min(2.,glint(nh,lh,.16)*.04)*nl*sunny*3.;
  vec3 over = max(rgb-.6,0.); // glare is eased towards white, as shine() does
  return rgb-over+.36*(1.-exp(-over/.5));
}
void main() {
  if (seat==2) for (int i=0;i<8;i+=2) if (all(greaterThan(skin,cut[i])) && all(lessThan(skin,cut[i+1]))) discard;
  if (casting!=0) return;
  apart = away;
  if (ghost && ((int(gl_FragCoord.x)^int(gl_FragCoord.y))&1)==0) discard; // half of it shows what is behind
  vec3 n = normalize(facing), toward = -normalize(away);
  if (dot(n,toward)<0.) n = -n;
  vec3 base = pow(max(paint.rgb,vec3(0.)),vec3(1./2.2)), back = reflect(-toward,n);
  if (glass) {
    // A tinted pane: more of a mirror the flatter one looks along it. From the seat it is clear, and mirrors the dark cockpit.
    float edge = pow(1.-clamp(dot(n,toward),0.,1.),3.), spark = pow(max(0.,dot(n,normalize(sun+toward))),260.);
    vec3 mirrored = environment(back,.05)*(.05+.45*edge)*(seat==0 ? 1. : .25);
    if (spark>.0001) mirrored += sunlight()*spark*lit(world,n);
    float a = seat==0 ? clamp(.30+.5*edge,0.,1.) : .03+.25*edge;
    color = vec4(seat==0 ? air(shine(base,world,n)+mirrored/a,world)*a : mirrored,a);
    return;
  }
  float rough = fract(paint.a); // plus 1 on clear-coated paint or 2 on bare metal, as decode() packs it
  vec3 rgb;
  if (worn) rgb = fighter(base,rough,n,toward,paint.a>=2.,paint.a>=1.);
  else {
    float gloss = pow(max(0.,dot(n,normalize(sun+toward))),mix(90.,12.,rough))*(1.-rough);
    vec3 seen = environment(back,rough);
    // Metal mirrors the sky above and the darker ground below in its own colour.
    if (paint.a>=2.) rgb = base*(seen*mix(.35,1.1,smoothstep(-.1-rough,.1+rough,back.z))+sunlight()*gloss*1.6*lit(world,n));
    else rgb = shine(base,world,n)+sunlight()*gloss*.6*lit(world,n)+seen*(pow(1.-clamp(dot(n,toward),0.,1.),4.)*.35*(1.-rough)+(paint.a>=1. ? .03 : 0.));
  }
  rgb += hot*mix(vec3(1.,.24,.04),vec3(1.15,.74,.36),clamp(hot*.7,0.,1.));
  // At night a red light shines on the left wingtip and a green one on the right, and the rest shows faintly.
  rgb += dark()*(paint.rgb*.22+smoothstep(.93,.97,abs(side))*(side<0. ? vec3(1.,.08,.05) : vec3(.05,1.,.3)));
  if (abs(paint.a-1.1)<.004) rgb += dark()*paint.rgb*3.; // lamps, screens and formation lights, known by their finish
  if (ghost) rgb = mix(rgb,vec3(.45,.85,1.),.7);
  color = vec4(air(rgb,world),0.);
}

//// pageFragment
//// What the screens, dials and the head-up display of a cockpit show (beam-displays.ts).
centroid in vec3 world, facing, away;
centroid in vec4 paint; // where on the page
uniform sampler2D page;
uniform int kind;       // 0 a screen, 1 a dial behind its glass, 2 symbols on the head-up display
out vec4 color;
void main() {
  apart = away;
  vec3 n = normalize(facing), toward = -normalize(away), ink = texture(page,paint.xy).rgb;
  if (kind==2) {
    float a = max(ink.r,max(ink.g,ink.b));
    color = vec4(ink*mix(1.05,.7,dark()),a); // the alpha of an aircraft is 0, so that its symbols are not smeared with the land
    return;
  }
  float edge = pow(1.-clamp(dot(n,toward),0.,1.),5.), sunny = max(0.,dot(n,sun));
  if (sunny>0.) sunny *= lit(world,n);
  vec3 rgb = kind==0 ? ink*mix(.95,.72,dark())+vec3(.012,.014,.016)*day()+sunlight()*sunny*.05 : shine(ink,world,n)+dark()*ink*.42;
  color = vec4(rgb+environment(reflect(-toward,n),.3)*(.012+.5*edge),0.);
}

//// plumeVertex
//// The jet behind an engine: a box round it, made from vertex numbers alone, through which each pixel looks. All in metres from
//// the middle of the nozzle's lip, along the aircraft's own forward, up and right.
uniform mat3 body;
uniform vec3 place, low, high; // the lip, and two corners of the box
out vec3 at;
void main() {
  int face = gl_VertexID/6, k = gl_VertexID%6;
  float way = face<3 ? 1. : -1.;
  vec3 p = vec3(way,way*(k==1||k==2||k==4 ? 1. : -1.),k==2||k==4||k==5 ? 1. : -1.);
  p = face%3==0 ? p : face%3==1 ? p.zxy : p.yzx;
  at = mix(low,high,p*.5+.5);
  gl_Position = project(place+body*at);
}

//// plumeFragment
in vec3 at;
uniform mat3 body;
uniform vec3 place, low, high;
uniform vec2 mouth, steer; // half the nozzle's height and width
uniform bool flat_;        // a slot, not a circle
uniform float power, burn; // of the engine, and of its afterburner
out vec4 color;
void main() {
  vec3 from = (eye-place)*body, ray = normalize(at-from);
  vec3 a = (low-from)/ray, b = (high-from)/ray, enter = min(a,b), leave = max(a,b);
  float near = max(0.,max(enter.x,max(enter.y,enter.z))), deep = max(0.,min(leave.x,min(leave.y,leave.z))-near);
  float size = 2.*sqrt(mouth.x*mouth.y), pace = deep/28.; // the nozzle's width, by which everything else is measured
  vec3 light = vec3(0.);
  float veil = 0.;
  // The pipe's wall hides what is in it, unless one looks in through the mouth.
  vec2 rim = (from.yz-ray.yz*from.x/ray.x)/mouth;
  bool open = ray.x>0. && (flat_ ? length(rim*rim) : length(rim))<1.;
  for (int i=0;i<28;i++) {
    vec3 p = from+ray*(near+pace*(float(i)+hash(vec3(gl_FragCoord.xy,seconds*60.))));
    float aft = -p.x/size;
    p.yz += steer*min(p.x,0.);
    // It widens as it goes, and its edge tears into eddies that run aft.
    vec2 q = abs(p.yz)/(mouth+size*.045*max(aft,0.));
    float r = flat_ ? sqrt(length(q*q)) : length(q);
    r += .24*(noise(vec2(aft*1.2-seconds*30.+p.y/size,(p.z*2.+p.y*1.7)/size))-.5)*smoothstep(.3,4.,aft);
    if (aft<0.) {
      // Looking up the pipe: the hot turbine and the flame before it.
      if (open) light += step(r,.96)*pace/size*mix(vec3(.5,.13,.03)*(.25+power),vec3(2.4,1.25,.5),burn);
      continue;
    }
    // Without the afterburner: a clear blue jet round a warm core, over which the eye sees mostly shimmer.
    float dry = (1.-smoothstep(.25,1.,r))*exp(-aft/(1.4+4.2*power))*(.12+.88*sqrt(power))*(1.-burn);
    light += pace/size*dry*mix(vec3(.34,.47,.80),vec3(1.05,.62,.34),exp(-aft*.7)*(1.-r*.6))*1.5;
    veil += pace/size*dry*.1;
    if (burn<=0.) continue;
    // With it: a violet sheath that turns orange as it cools, and standing shocks where the jet squeezes itself.
    float reach = 3.5+4.5*burn, fade = exp(-aft*1.6/reach)*(1.-smoothstep(reach*.75,reach*1.25,aft));
    float beat = .5+.5*cos(6.2832*(aft/1.18-.55)), tight = r/(.62+.30*(1.-beat));
    float sheath = (1.-smoothstep(.55,1.05,r))*fade, core = (1.-smoothstep(.15,.9,tight))*fade;
    float shock = pow(beat,7.)*(1.-smoothstep(.1,.62,r))*exp(-aft*.24);
    light += pace/size*burn*(sheath*mix(vec3(.42,.36,1.25),vec3(1.15,.42,.16),smoothstep(.3,4.5,aft))*.55
      +core*mix(vec3(1.2,.82,.62),vec3(1.3,.62,.22),smoothstep(.5,5.,aft))+shock*vec3(2.6,2.,1.5));
    veil += pace/size*burn*(.1*sheath+.2*core);
  }
  // However deep one looks into it, the flame keeps its colour.
  light *= 2.2/(2.2+max(light.r,max(light.g,light.b)));
  color = vec4(light*(1.+.5*dark()),1.-exp(-veil));
}

//// ringVertex
//// A ring of a race, made from vertex numbers alone: 64 x 8 cells of two triangles round its tube.
uniform vec3 place;
uniform vec2 ahead; // the way through it, level
uniform float radius, later;
out vec3 world, facing;
void main() {
  int cell = gl_VertexID/6, k = gl_VertexID%6;
  float round = float(cell%64+(k==1||k==2||k==4 ? 1 : 0))*.09817477, about = float(cell/64+(k==2||k==4||k==5 ? 1 : 0))*.78539816;
  vec3 out1 = cos(round)*vec3(ahead.y,-ahead.x,0.)+vec3(0.,0.,sin(round));
  facing = cos(about)*out1+sin(about)*vec3(ahead,0.);
  // Never thinner than a pixel or two, however far off.
  float thick = max(.035*radius,length(place-eye)*.0011)*(1.-.45*later);
  world = place+radius*out1+thick*(out1+facing);
  gl_Position = project(world);
}

//// ringFragment
in vec3 world, facing;
uniform float later;
out vec4 color;
void main() {
  vec3 hue = mix(vec3(1.,.36,.12),vec3(.86,.9,.95),later);
  color = vec4(air(hue*(1.+.8*dark())*(.82+.3*max(0.,dot(normalize(facing),normalize(eye-world)))),world),1.);
}
