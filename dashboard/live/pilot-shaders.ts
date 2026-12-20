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
  // Haze thins with height (about a 1.6 km scale height), so high sightlines stay clear.
  float d = length(ray)*exp(-max(0.,.5*(eye.z+p.z)-150.)/1600.);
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
uniform sampler2D cover, detail;
uniform vec4 towns;
uniform vec2 district;
uniform float padRadius;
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
  vec2 lane = p-towns.xy;
  vec2 direction = normalize(towns.zw-towns.xy);
  float along = dot(lane,direction);
  float across = dot(lane,vec2(direction.y,-direction.x));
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
  // Different neighbouring fields and harvest strips are readable at flying
  // height. Filter narrow stalks out before their spacing becomes sub-pixel.
  float strip = noise(vec2(across*.037,along*.0065));
  float field = noise(vec2(across,along)*.0082+9.);
  float ochre = smoothstep(.28,.73,strip*.46+field*.54);
  vec3 crop = mix(vec3(.73,1.02,.65),vec3(1.31,1.10,.74),ochre);
  col *= mix(vec3(1.),crop,surface.g*.82);
  float cut = noise(row*vec2(1.23,.093));
  col *= 1.+surface.g*near*((cut-.5)*.35-.09*smoothstep(.36,.49,abs(fract(across*.095)-.5)));
  float blades = abs(sin(furrow*5.9));
  col *= 1. + (blades-.64)*surface.g*.43*(1.-smoothstep(.11,.41,fwidth(furrow)));
  float track = abs(across + 1.5*sin(along*.013) + .25*sin(along*.023))+.68*(clump-.5);
  float laneMask = smoothstep(-700.,-630.,along)*(1.-smoothstep(2510.,2580.,along));
  vec3 earth = vec3(.68,.567,.414)*(.55+.56*clump+.25*small+.14*noise(p*.12));
  float rut = 1.-smoothstep(.32,.63,abs(track-1.04));
  float road = 1.-smoothstep(1.63,2.68,track);
  col = mix(col,earth*(.76+.26*rut),laneMask*min(1.,road*(.86+.14*noise(p*.088))+.18*rut));
  // Blend broad patches of cut stubble into individual stems, earth and stones.
  vec3 flecks = texture(detail,p/5.2).rgb;
  vec3 straw = texture(detail,row*vec2(.072,.18)).rgb;
  float mixField = surface.g*(1.-road*laneMask);
  col *= 1. + (flecks-vec3(.48,.47,.41))*(1.-smoothstep(8.,74.,d))*1.25;
  col *= 1. + (straw-vec3(.48,.47,.41))*mixField*(1.-smoothstep(24.,162.,d))*.92;
  // Village streets, garden plots, gravel verges and the painted landing pad.
  float dtown = length(p-district);
  bool inTown = dtown<420.;
  vec2 block = inTown ? p-district+25. : p - (p.y>(towns.y+towns.w)*.5 ? towns.xy : towns.zw);
  float village = inTown ? dtown-170. : length(block - vec2(-88.,-55.));
  vec2 streets = abs(mod(block+vec2(40.,35.),vec2(80.,70.))-vec2(40.,35.));
  float edge = min(streets.x,streets.y);
  float yard = (1.-smoothstep(184.,218.,village))*(inTown ? 1. : smoothstep(-8.,-2.,across));
  float plot = noise(floor((p+clump*.55)/vec2(20.,24.)));
  vec3 lawn = mix(vec3(.285,.368,.156),vec3(.59,.526,.31),plot)*(.42+clump+.16*small);
  lawn *= .64+.78*flecks;
  // Kitchen gardens between cottage plots, broken by narrow gravel walks.
  float beds = smoothstep(9.,11.,streets.x)*(1.-smoothstep(24.,25.,streets.x))*smoothstep(20.,21.,streets.y);
  float rowCover = (1.-smoothstep(.38,.65,fwidth(p.x)))*cos(p.x*6.5);
  lawn = mix(lawn,vec3(.33,.31,.17)*(.43+clump+.19*rowCover),beds*.81);
  vec3 gravel = mix(vec3(.31,.305,.286),earth,smoothstep(1.92,2.88,edge+.4*(clump-.5)));
  gravel *= .52+.64*small+.37*clump+.25*(flecks-.47);
  gravel *= 1.-.19*(1.-smoothstep(.09,.46,abs(edge-1.11)));
  col = mix(col,mix(lawn,gravel,1.-smoothstep(3.07,3.77,edge+clump*.47)),yard);
  col = mix(col,earth*.86,yard*(1.-smoothstep(.36,.86,abs(edge-5.3)))*.72);
  col = min(col,vec3(.69,.705,.63))+max(col-vec3(.69,.705,.63),vec3(0.))*.26;
  vec2 pad = p-towns.zw;
  float radius = length(pad);
  float aa = clamp(fwidth(radius),.025,.8);
  vec3 concrete = vec3(.26,.274,.272)*(.74+.22*small+.3*clump+.22*(flecks-.5));
  float stripe = 1.-smoothstep(.29,.29+aa,abs(radius-padRadius+.34));
  float dashed = 1.-smoothstep(.12,.12+aa,abs(radius-padRadius+.98));
  vec2 letter = abs(pad);
  float glyph = min(max(abs(letter.x-2.5)-.64,letter.y-4.3),max(letter.y-.62,letter.x-2.8));
  float paint = 1.-smoothstep(-aa*.5,aa*.5,glyph);
  concrete = mix(concrete,vec3(.99,.68,.125),stripe);
  concrete = mix(concrete,vec3(.99,.986,.89),max(paint,dashed));
  col = mix(col,concrete,1.-smoothstep(padRadius+1.,padRadius+1.3,radius));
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
    float size = (1.-smoothstep(9.,49.,dist))*height;
    pos += right*(q.x-.5)*(.5+.38*variation);
    pos.x += .07*q.y*sin(seconds*2.4+base.x*.78+base.y*.33);
    world = vec3(pos,base.z + q.y*size-.045);
    kind = 3.;
    tint = soil(textureLod(photo,uv(base.xy),0.).rgb)*mix(vec3(.69,1.08,.6),vec3(1.36,1.15,.73),variation)*(.52+q.y*1.02);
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
    if(pass==1) world.xy+=vec2(.09,.035)*q.y*q.y*sin(base.x*.27+base.y*.13+seconds*1.6);
    tint = mix(vec3(.64,.815,.73),vec3(1.08,.95,.72),fract(variation*8.34))*(.73+.27*variation+.32*q.y);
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
    float opacity = pass==2 ? min(1.,sprig.a*2.)*(1.-smoothstep(15.,43.,distance(world,eye))) : 1.;
    color = vec4(air(sprig.rgb/sprig.a*tint*light(world.xy),world),opacity);
  }
}`;

export const houseVertex = `
layout(location=0) in vec4 base;
layout(location=1) in float variation;
layout(location=2) in vec4 vertex;
out vec3 world;
out vec3 local;
flat out float tone;
flat out float part;
flat out float floors;
uniform int pass;
uniform float flatRoof;
uniform vec2 roofHalf;
void main() {
  local = vertex.xyz;
  tone = variation;
  part = vertex.w;
  bool block = tone >= flatRoof;
  floors = block ? floor(base.w/3.) : 1.;
  vec2 extent = block ? roofHalf : vec2(6.,4.);
  if (block) {
    if(part>1.5){gl_Position=vec4(2.,2.,2.,1.);return;}
    if(part>.5) local.xy = clamp(local.xy,vec2(-1.),vec2(1.));
    if(local.z>0.) local.z=1.;
  }
  world = base.xyz + local*vec3(extent,base.w);
  if(part>2.5) {
    world.xy=base.xy+local.xy;
    world.z=ground(world.xy)+local.z;
  }
  if (pass==1) {
    // Also stamp a path to the gate and a strip of shade along the fence.
    local = vec3(gl_VertexID<6 ? vertex.x : vertex.y,0.,vertex.z>.0 ? 1. : -1.);
    vec2 p=base.xy;
    if(gl_VertexID<6) p+=local.xz*(extent+.35) - (1.-local.x)*.43*sun.xy*base.w/sun.z;
    else {
      part=4.;
      p+=local.xz*vec2(9.9,3.9)-vec2(1.35,7.3);
      local.xy=p-base.xy;
    }
    world=vec3(p,ground(p)+.08);
  }
  gl_Position = project(world);
}`;

export const houseFragment = `
in vec3 world;
in vec3 local;
flat in float tone;
flat in float part;
flat in float floors;
uniform int pass;
vec3 brick(vec2 p){
  p *= vec2(3.7,11.);
  p.x += .5*mod(floor(p.y),2.);
  vec2 f=abs(fract(p)-.5);
  float mortar=smoothstep(.43,.48,max(f.x,f.y));
  return mix(vec3(.64,.337,.22)*(.72+.48*noise(floor(p))),vec3(.76,.688,.572),mortar*.74);
}
out vec4 color;
void main() {
  if(pass==1){
    float fade = 1.-smoothstep(150.,600.,distance(world,eye));
    if(part>3.5){
      float path = 1.-smoothstep(.85,1.5,abs(local.x)+noise(world.xy*2.)*.41);
      float shadow = (1.-smoothstep(.11,.63,abs(local.y+5.91)))*step(-10.,local.x)*step(local.x,7.8);
      color=vec4(mix(vec3(.591,.527,.428)*(.83+.3*noise(world.xy*3.)),vec3(.035,.033,.031),shadow),
                 fade*max(.75*path*(1.-smoothstep(8.,11.,abs(local.y))),.46*shadow));
      return;
    }
    color=vec4(.066,.09,.082,.54*fade*(1.-smoothstep(.85,1.,max(abs(local.x),abs(local.z)))));
    return;
  }
  vec3 n = normalize(cross(dFdx(world), dFdy(world)));
  bool end=abs(n.x)>.5, block=floors>1.5;
  float side = end?local.y:local.x;
  vec2 face=vec2(end?world.y:world.x,world.z);
  float dist=distance(eye,world);
  float close=1.-smoothstep(15.,80.,dist);
  float patina=noise(face*.75)*.16+noise(face*6.)*.14;
  vec3 trim=mix(vec3(.11,.407,.352),vec3(.171,.388,.635),step(.48,fract(tone*7.2)));
  vec3 col=vec3(.84,.804,.698);
  if(part<.5) {
    // Whitewash, exposed red brick, painted timber frames and concrete plinths.
    float h=block?fract(local.z*floors):local.z/.59;
    if(fract(tone*11.8)>.67) col=mix(vec3(.68,.405,.275),brick(face),close);
    else col=mix(col,vec3(.758,.807,.779),smoothstep(.42,.66,tone));
    if(local.z<.06+.038*noise(face*3.7)) col=vec3(.46,.431,.375);
    float wx=abs(fract((side+1.)*(block?3.:(end?1.:2.)))-.5);
    if(h<.82 && h>.27 && wx<.233) {
      col=(wx<.015||wx>.197||abs(h-.645)<.028||h>.782||h<.321) ?
          (block?vec3(.86,.87,.75):trim) : vec3(.104,.175,.194)+.16*noise(face*.9);
    }
    if(abs(side)<.082 && local.z<(block?.8/floors:.427) && !end) {
      col=trim*(.62+.3*step(.1,fract(side*59.)));
      if(side>.049&&side<.074 && abs(local.z-(block?.29/floors:.177))<.009) col=vec3(.865,.768,.533);
    }
    if(abs(side)>.951 && abs(side)<.976) col*=.745;
    if(local.z>(block?.976:.53)) col*=.56;
    col*=.87+patina;
  } else if(part<1.5 && block) {
    // A flush light-coloured landing surface with tar seams and painted corners.
    vec2 edge=abs(local.xy);
    col=vec3(.53,.537,.525)*(.75+.24*noise(world.xy*.61)+.22*noise(world.xy*7.));
    col*=.84+.16*smoothstep(.0,.026,abs(fract(world.x*.49)-.5));
    if(max(edge.x,edge.y)>.954) col=vec3(.278,.292,.296);
    if((abs(edge.x-.71)<.014 && edge.y>.44 && edge.y<.76) ||
       (abs(edge.y-.74)<.02 && edge.x>.47 && edge.x<.72)) col=vec3(1.,.915,.64);
    float r=distance(world.xy,eye.xy);
    col*=1.-.5*(1.-smoothstep(.12,.36,r))*(1.-smoothstep(.4,4.,eye.z-world.z));
  } else if(part<1.5) {
    // Weathered corrugated sheet on a hipped roof.
    float age=fract(tone*12.9);
    col=mix(vec3(.329,.345,.35),vec3(.58,.568,.505),age);
    if(fract(tone*4.8)>.68) col=vec3(.48,.231,.162);
    float seam=abs(fract((abs(n.y)>abs(n.x)?local.x:local.y)*8.)-.5);
    col*=.86+.19*noise(world.xy)+.13*noise(world.xy*8.)-.31*close*(1.-smoothstep(.01,.05,seam));
    if(abs(local.y)<.042 || local.z<.596) col*=.67;
  } else if(part<2.5) {
    col=local.z>1.086 ? vec3(.28,.259,.249) : brick(face);
  } else {
    // Picket fence and double gate. The cutouts follow each slat.
    float x=local.x, z=local.z;
    float slat=fract(x*4.);
    col=trim*(.7+.43*noise(vec2(floor(x*4.),.5)));
    if(abs(x)>1.82) {
      if((slat<.16 || z>1.27+.09*cos(x*2.)) && abs(z-.66)>.07) discard;
      col=mix(col,vec3(.414,.325,.232),step(.5,fract(tone*5.)));
    } else {
      float diamond=abs(abs(x)-.9)+1.65*abs(z-.73);
      if(abs(diamond-.61)<.058) col=vec3(.818,.738,.522);
      if(abs(x)<.035||slat<.05) col*=.55;
    }
  }
  col *= .61+.53*max(0.,dot(n,sun))+.1*noise(local.xy*52.);
  color = vec4(air(col*light(world.xy),world),1.);
}`;
