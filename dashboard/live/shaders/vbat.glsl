// V-BAT Sim at night: the sea, what is on it and its lamps (vbat-scene.ts).
//// common
#version 300 es
precision highp float;
precision highp int;
uniform mat3 axes;
uniform vec2 lens;
uniform float near, seconds;
uniform int mode;
uniform vec4 lampAt[$LAMPS];
uniform vec3 lampOf[$LAMPS];
const vec3 moon = vec3($moon);
float hash(vec3 p) { p = fract(p*vec3(.1031,.1030,.0973)); p += dot(p,p.yxz+33.33); return fract((p.x+p.y)*p.z); }
float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f *= f*(3.-2.*f);
  return mix(mix(hash(vec3(i,1.)),hash(vec3(i+vec2(1.,0.),1.)),f.x),mix(hash(vec3(i+vec2(0.,1.),1.)),hash(vec3(i+1.,1.)),f.x),f.y);
}
vec4 project(vec3 p) { vec3 v = p*axes; return vec4(v.xy*lens, v.z-2.*near, v.z); }

//// film
// The picture that the chosen camera makes of light and heat.
vec4 film(vec3 rgb, float heat) {
  float grain = hash(vec3(gl_FragCoord.xy,floor(seconds*24.)))-.5;
  if (mode==0) return vec4(pow(1.-exp(-rgb*2.6),vec3(1./2.2))+grain*.012,1.);
  if (mode==1) {
    float g = pow(1.-exp(-dot(rgb,vec3(.3,.5,.2))*3.4),1./2.);
    return vec4(vec3(.93,1.,.97)*(g+grain*.10),1.);
  }
  float v = clamp((heat-.12)*1.12+grain*.045,0.,1.);
  if (mode==3) v = .94-v*.9;
  return vec4(vec3(v)*vec3(.97,1.,.98),1.);
}

//// world
//// What the shared explosion needs to know of this scene, where the camera is the middle of the world and film() knows heat.
#define eye vec3(0.)
#define sun moon
#define ir float(mode>1)
#define clouded(p) 1.
#define shown(light,at) film(light,(light).r).rgb
vec3 sunlight() { return vec3(.12,.125,.12); }
vec3 skylight() { return vec3(.012,.016,.023); }

//// seaVertex
out vec3 ray;
void main() {
  vec2 corner = vec2(gl_VertexID==1 ? 3. : -1., gl_VertexID==2 ? 3. : -1.);
  gl_Position = vec4(corner,.999999,1.);
  ray = axes*vec3(corner/lens,1.);
}

//// seaFragment
in vec3 ray;
uniform float height, pixel;
uniform vec4 waves[$WAVES];  // direction times wave number, phase at the camera, steepness
uniform vec4 wakeAt[$WAKES]; // place, heading as a vector
uniform vec4 wakeOf[$WAKES]; // speed, length, beam
out vec4 color;
vec3 sky(vec3 d, bool sharp) {
  float up = max(0.,d.z), m = max(0.,dot(d,moon));
  vec3 c = mix(vec3(.013,.02,.032),vec3(.0016,.0034,.0085),1.-exp(-6.*up));
  c += vec3(.12,.13,.13)*pow(m,60.)+vec3(.03,.035,.042)*pow(m,6.);
  vec2 q = d.xy/(up+.14);
  float cloud = noise(q*1.7+seconds*.002)*.55+noise(q*3.9+7.)*.28+noise(q*8.3)*.17;
  float cover = smoothstep(.5,.78,cloud)*smoothstep(0.,.16,up);
  c = mix(c,vec3(.0065,.009,.013)+vec3(.07,.078,.082)*pow(m,9.),cover*.8);
  if (!sharp) return c;
  // Stars lie in the cells of a grid on a cube round the camera.
  vec3 a = abs(d);
  vec2 f = a.x>a.y && a.x>a.z ? d.yz/a.x : a.y>a.z ? d.xz/a.y : d.xy/a.z;
  float side = a.x>a.y && a.x>a.z ? sign(d.x) : a.y>a.z ? 2.*sign(d.y) : 3.*sign(d.z);
  vec2 cell = floor(f*150.);
  float seed = hash(vec3(cell,side+9.));
  if (seed>.965) {
    vec2 at = fract(f*150.)-vec2(.3+.4*hash(vec3(cell,side+31.)),.3+.4*hash(vec3(cell,side+57.)));
    float bright = pow((seed-.965)/.035,3.);
    c += vec3(.8,.9,1.)*(.05+.85*bright)*exp(-dot(at,at)*mix(130.,60.,bright))*(1.-cover)*smoothstep(.02,.2,up)*(.8+.2*sin(seconds*(3.+seed*9.)+seed*900.));
  }
  float disc = acos(min(1.,dot(d,moon)));
  if (disc<.0085) c = vec3(1.5,1.45,1.3)*(.72+.4*noise(d.xz*520.))*smoothstep(.0085,.0078,disc);
  return c;
}
void main() {
  vec3 d = normalize(ray);
  if (d.z>-1e-5) {
    gl_FragDepth = 1.;
    color = film(sky(d,mode<2), .2+.12*exp(-9.*d.z)+.02*noise(d.xy*7./(d.z+.1)));
    return;
  }
  float t = height/-d.z;
  vec2 p = d.xy*t, q = p;
  gl_FragDepth = clamp(1.-near/(t*dot(d,axes[2])),0.,1.);
  float foot = t*pixel/sqrt(-d.z); // how wide a pixel lies on the water
  vec2 slope = vec2(0.);
  float rough = .0035, swell = 0.;
  for (int i=0; i<$WAVES; i++) {
    vec4 w = waves[i];
    float k = length(w.xy), a = dot(w.xy,q)+w.z, e = exp(sin(a)-1.), s = e*cos(a);
    float keep = 1.-smoothstep(.5,2.4,k*foot);
    slope += w.xy/k*s*w.w*keep;
    q -= w.xy/(k*k)*s*.55;
    rough += (1.-keep)*w.w*w.w*.11;
    swell += (e-.45)*w.w*keep;
  }
  // Wakes: bow foam hugging the hull, Kelvin arms, transverse swell and propeller churn astern.
  float foam = 0.;
  for (int i=0; i<$WAKES; i++) {
    vec4 own = wakeOf[i];
    if (own.x<1. || own.y<1.) continue;
    vec2 off = p-wakeAt[i].xy, h = wakeAt[i].zw, hp = vec2(h.y,-h.x);
    float fwd = dot(off,h), lat = dot(off,hp), al = abs(lat), L = own.y, B = own.z, v = own.x;
    float fromBow = L*.5-fwd, stern = -L*.5-fwd; // fromBow: 0 at the stem, L at the transom; stern: 0 at the transom, positive astern
    if (fromBow<-2. || fromBow>L*7.+v*90. || al>L*.5+max(0.,fromBow)*.42+8.) continue;
    float seed = float(i)*7.31+3.7, sl = lat>=0. ? 1. : -1.;
    // Hull half-beam at the waterline: a sharp stem flaring to full beam by 12% of the length.
    float halfB = B*.5*smoothstep(0., .14, clamp(fromBow/L, 0., 1.));
    // Bow wave: white water down both sides of the stem, thickest over the forward third.
    float hullX = (al-halfB)/max(.45, B*.04+fromBow*.028);
    float bowMask = smoothstep(-1., 4., fromBow)*(1.-smoothstep(L*.18, L*.52, fromBow));
    float bowN = noise(vec2(fromBow*.22+seed, lat*.5));
    float bowFoam = exp(-abs(hullX)*1.3)*bowMask*(.45+.55*bowN);
    // Kelvin arms leave the bow shoulders at 19.47 degrees; broken whitecaps ride them and die out astern.
    float armOut = max(0., fromBow-L*.06);
    float armR = halfB+armOut*.353;
    float armD = (al-armR)/(.65+armOut*.018);
    float armGate = smoothstep(L*.02, L*.11, fromBow)*(1.-smoothstep(L*.9+v*40., L*3.2+v*100., fromBow));
    float armN = noise(vec2(fromBow*.26+seed*1.3, lat*.22+seed))*.65+noise(vec2(fromBow*.7+seed, lat*.5+seed*.3))*.35;
    float armEnv = exp(-armD*armD);
    float armFoam = armEnv*armGate*mix(1., .35, smoothstep(L*.3, L*.95, fromBow))*smoothstep(.36, .78, armN)*.95;
    float rip = sin(fromBow*.62+abs(armD)*2.6+seed*1.7)*armEnv*armGate;
    // Transverse crests inside the wedge, shorter and weaker than the arms.
    float wedge = 1.-smoothstep(armR-1.5, armR+1., al);
    float transGate = smoothstep(-2., 10., fromBow)*(1.-smoothstep(L*1.5+v*70., L*3.8+v*110., fromBow))*wedge;
    // Propeller churn: fresh froth behind the transom, breaking into ragged lacy streaks as it widens and dies.
    float t = max(0., stern);
    float cHalf = min(B*1.15, B*(.38+.032*sqrt(t)+.0012*t));
    float spread = B*(.36+.016*sqrt(t)), screw = (al-spread*.32)/(1.4+.03*t), prop = exp(-screw*screw);
    float cN = noise(vec2(al*.55+seed, t*.035+seed*.7))*.48+noise(vec2(al*1.25+seed*.4, t*.09+seed))*.32+noise(vec2(al*3.1+seed*1.7, t*.26+seed*.3))*.20;
    float edgeN = noise(vec2(al*.9+seed*2.1, t*.06+seed*.5))*.6+noise(vec2(al*2.3+seed, t*.17))*.4;
    float body = 1.-smoothstep(cHalf*.55, cHalf*1.08, al+(edgeN-.5)*cHalf*1.1);
    float fresh = exp(-t/(L*.26+v*16.)), lull = exp(-t/(L*.9+v*46.));
    float lacy = smoothstep(.35+.22*(1.-fresh), .75, cN);
    float churn = smoothstep(-1.5, 2.5, stern)*(body*(fresh*(.62+.38*cN)*1.12+lull*lacy*.62*(.35+.65*body))
      +prop*exp(-al/(B*.6))*fresh*.6*(.5+.5*cN));
    // Their flanks tilt the surface, so the moon and the ships' lamps catch them.
    slope += hp*sl*(-hullX*exp(-hullX*hullX)*bowMask*.30+armD*armEnv*armGate*.36+(cN-.5)*body*smoothstep(0., 4., stern)*exp(-t/(L*.38+30.))*.36);
    slope += h*(rip*.13+cos(fromBow*.257+seed)*transGate*.10+(cN-.5)*body*smoothstep(0., 4., stern)*exp(-t/(L*.38+30.))*.60);
    float w = max(churn, bowFoam*.95);
    w = max(w, armFoam)*(1.-.6*smoothstep(2., 14., foot));
    foam = max(foam, clamp(w, 0., 1.));
  }
  float lace = noise(p*.9+waves[3].z)*.6+noise(p*2.7)*.4;
  foam *= mix(1.,.45+.9*lace,1.-smoothstep(.3,3.,foot));
  foam += smoothstep(.62,.95,swell*1.6+lace*.32)*.16*(1.-smoothstep(.6,5.,foot));
  vec3 n = normalize(vec3(-slope,1.)), v = -d;
  float facing = max(.02,dot(n,v)), mirror = .02+.98*pow(1.-facing,5.)/(1.+22.*sqrt(rough));
  vec3 back = reflect(d,n);
  back.z = abs(back.z);
  vec3 rgb = vec3(.0006,.0027,.0042)*(1.+3.*max(0.,swell))+sky(normalize(back),false)*mirror;
  // The moon on the facets of waves too small to draw, and the ships' lamps likewise.
  vec3 half_ = normalize(v+moon);
  vec2 miss = half_.xy/half_.z+slope;
  float glint = exp(-dot(miss,miss)/(2.*rough))/(6.283*rough)*(.02+.98*pow(1.-dot(v,half_),5.));
  rgb += vec3(.5,.5,.45)*min(6.,glint*.03/(max(.05,v.z)*half_.z));
  rgb += foam*vec3(.05,.06,.064);
  for (int i=0; i<$LAMPS; i++) {
    if (lampAt[i].w<=0.) continue;
    vec3 off = lampAt[i].xyz-vec3(p,-height), l = normalize(off), h = normalize(v+l);
    vec2 m = h.xy/h.z+slope;
    float r = rough+.006, far = dot(off,off)/(lampAt[i].w*lampAt[i].w);
    rgb += lampOf[i]*(exp(-dot(m,m)/(2.*r))/(6.283*r)*(.02+.98*pow(1.-dot(v,h),5.))*.12/(.3+sqrt(far))+(.02+.5*foam)*l.z)/(1.+far*3.);
  }
  float fade = 1.-exp(-t*.000045);
  rgb = mix(rgb,vec3(.0115,.0175,.028),fade*fade);
  // Water that faces the camera shows its own warmth. Seen flat, it mirrors the cold sky.
  float heat = .36-.11*pow(1.-facing,3.)+.05*(noise(p*.004+waves[0].z*.0)-.5)+.10*clamp(swell,-1.,1.)*(1.-smoothstep(1.,30.,foot))+.09*foam;
  color = film(rgb,mix(heat,.27,fade));
}

//// thingVertex
layout(location=0) in vec3 position;
layout(location=1) in vec3 normal;
layout(location=2) in vec4 finish;
uniform mat3 body;
uniform vec3 place, pivot, axis;
uniform vec2 turn;
out vec3 world, facing;
out vec4 paint;
vec3 rotate(vec3 p) { return p*turn.x+cross(axis,p)*turn.y+axis*dot(axis,p)*(1.-turn.x); }
void main() {
  world = place+body*(rotate(position)+pivot);
  facing = body*rotate(normal);
  paint = finish;
  gl_Position = project(world);
}

//// thingFragment
in vec3 world, facing;
in vec4 paint; // colour and finish: warmth for drawn shapes, roughness (+1 coat, +2 metal, 6.5 glow) for ships
uniform float glow;
uniform int style; // 0 drawn shape, 1 V-BAT, 2 Blender-built cutter
out vec4 color;
void main() {
  vec3 n = normalize(facing), v = normalize(-world);
  if (dot(n,v)<0.) n = -n;
  float t = length(world), fade = 1.-exp(-t*.000045);
  if (style==2) {
    bool emissive = paint.a>5.;
    float rough = paint.a, metal = 0., coat = 0.;
    if (emissive) rough = .5;
    else if (paint.a>=2.) { rough = paint.a-2.; metal = 1.; }
    else if (paint.a>=1.) { rough = paint.a-1.; coat = 1.; }
    rough = clamp(rough, .04, 1.);
    vec3 albedo = paint.rgb, diffuse = albedo*(1.-metal), f0 = mix(vec3(.04), albedo, metal);
    float ndv = max(0., dot(n,v)), shin = mix(10., 240., pow(1.-rough, 2.));
    // Overcast night sky above, cold sea below, and the moon.
    vec3 amb = vec3(.017,.023,.033)*(.55+.45*n.z) + vec3(.004,.0055,.0065)*(.5-.5*n.z);
    vec3 rgb = diffuse*(amb + vec3(.12,.125,.12)*max(0., dot(n,moon)));
    rgb += f0*(.16+.34*coat)*pow(max(0., dot(n,normalize(v+moon))), shin)*(shin+2.)/8.;
    float fres = pow(1.-ndv, 5.)*(.04+.4*coat+.25*metal);
    rgb += fres*mix(vec3(.025,.034,.045), vec3(.035,.05,.065)*(1.+3.*pow(max(0.,reflect(-v,n).z),2.)), coat);
    if (emissive) rgb += albedo*3.4;
    // The hangar floods and the lamps of the other ships, with a tight wet highlight on paint and glass.
    vec3 specCol = f0*(1.+1.8*coat);
    float specPow = shin+12.;
    for (int i=0; i<$LAMPS; i++) {
      if (lampAt[i].w<=0.) continue;
      vec3 off = lampAt[i].xyz-world, l = normalize(off);
      float far = dot(off,off)/(lampAt[i].w*lampAt[i].w), ndl = max(0., dot(n,l));
      float sp = pow(max(0., dot(n,normalize(v+l))), specPow)*(specPow+2.)/8.;
      rgb += lampOf[i]/(1.+far*5.5)*(diffuse*(.1+.9*ndl)*.82 + specCol*sp*(.2+ndl));
    }
    float heat = emissive ? .96 : .32+.12*paint.g+.05*n.z-.10*metal-.05*coat;
    color = film(mix(rgb, vec3(.0115,.0175,.028), fade*fade), mix(heat,.27,fade*.8));
    return;
  }
  bool craft = style==1;
  float lit = craft ? 0. : step(1.5,paint.a), heat = craft ? .42 : paint.a-2.*lit;
  vec3 rgb = paint.rgb*(vec3(.012,.016,.023)*(.65+.35*n.z)+vec3(.12,.125,.12)*max(0.,dot(n,moon))+glow*(.3+.7*abs(n.z)));
  rgb += vec3(.02,.024,.03)*pow(1.-max(0.,dot(n,v)),4.);
  rgb += vec3(.12)*pow(max(0.,dot(n,normalize(v+moon))),40.);
  for (int i=0; i<$LAMPS; i++) {
    if (lampAt[i].w<=0.) continue;
    vec3 off = lampAt[i].xyz-world, l = normalize(off);
    float far = dot(off,off)/(lampAt[i].w*lampAt[i].w);
    rgb += (paint.rgb*(.12+.88*max(0.,dot(n,l)))+.12*pow(max(0.,dot(n,normalize(v+l))),30.))*lampOf[i]/(1.+far*8.);
  }
  rgb += lit*paint.rgb*.9;
  color = film(mix(rgb,vec3(.0115,.0175,.028),fade*fade),mix(heat+.05*n.z,.27,fade*.8));
}

//// lampVertex
layout(location=0) in vec3 position;
layout(location=1) in vec4 light; // colour and width in metres
uniform float tall;
out vec3 tint;
void main() {
  gl_Position = project(position);
  float t = length(position), wide = light.a*tall*lens.y/max(1.,gl_Position.w);
  gl_PointSize = clamp(wide*5.,5.,90.);
  tint = light.rgb*clamp(1.15-t*.00003,.25,1.);
}

//// lampFragment
in vec3 tint;
out vec4 color;
void main() {
  float r = 2.*length(gl_PointCoord-.5);
  if (r>1.) discard;
  float a = exp(-r*r*14.)+.16*(1.-r)*(1.-r);
  color = vec4(mode==0 ? tint*a : vec3(dot(tint,vec3(.4)))*a*(mode==1 ? 1. : 0.),0.);
}
