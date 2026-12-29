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
uniform vec4 wakeOf[$WAKES]; // speed, length, beam, track number
uniform vec4 trail[$TRACKS*($SEGMENTS+1)]; // stern positions, distance along track and age
uniform vec2 origin;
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
// Project onto the nearest reach of a vessel's track. The fourth component
// records the age of the water here, even if the ship has changed speed.
vec4 wash(vec2 p, int id, float beam) {
  int start = (id-1)*($SEGMENTS+1);
  vec4 a = trail[start], best = vec4(0.,1e5,0.,0.);
  float closest = 1e10;
  for (int j=1; j<=$SEGMENTS; ++j) {
    vec4 b = trail[start+j];
    vec2 span = b.xy-a.xy;
    float len2 = dot(span,span);
    if (len2<.001) break;
    float u = clamp(dot(p-a.xy,span)/len2,0.,1.);
    vec2 delta = p-mix(a.xy,b.xy,u);
    float r2 = dot(delta,delta);
    if (r2<closest) {
      closest = r2;
      vec2 along = span*inversesqrt(len2);
      vec2 history = mix(a.zw,b.zw,u);
      float over = dot(delta,along);
      best = vec4(history.x+over,sqrt(r2)*sign(dot(delta,vec2(-along.y,along.x))+.0001),
                  max(0.,over)/beam,history.y);
    }
    a = b;
  }
  return best;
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
  // Advect surface detail in world space so it streams aft past the hull.
  vec2 water = p + origin;
  float foam = 0., bubbles = 0., lift = 0., shade = 0.;
  for (int i=0; i<$WAKES; i++) {
    vec4 own = wakeOf[i];
    if (own.x<1.) continue;
    vec2 off = p-wakeAt[i].xy, h = wakeAt[i].zw, right = vec2(h.y,-h.x);
    float speed = own.x, len = own.y, beam = own.z;
    float back = -dot(off,h), across = dot(off,right), side = abs(across);
    float bow = back+len*.435, aft = back-len*.5;
    float radius = len*.55+max(beam*24.,speed*64.);
    if (dot(off,off)>radius*radius || foot>beam*12.) continue;

    vec4 path = vec4(aft,across,0.,aft/speed);
    if (own.w>.5) {
      int id = int(own.w);
      float reach = trail[id*($SEGMENTS+1)-1].z;
      if (length(vec2(aft,across)) < reach*1.08+beam*2.) path = wash(p,id,beam);
      else path = vec4(-beam,1e5,0.,0.);
    }
    bool nearHull = bow>-.22*beam && bow<len+speed*19. && side<beam*1.35+max(0.,bow)*.42;
    if (!nearHull && (path.x<0. || abs(path.y)>beam*1.4+path.x*.19+foot)) continue;

    float power = smoothstep(.5,7.,speed), detail = 1.-smoothstep(.06,.8,foot);
    float scale = clamp(beam*.085,.42,1.6);
    vec2 drift = water/scale;
    float eddy = noise(drift*.23+seconds*.12)-.5;
    vec2 warp = vec2(eddy,noise(drift*.31-seconds*.16)-.5);
    float froth = noise(drift*.92+warp*2.4+seconds*.21)-.5;
    float fine = (noise(drift*3.2+warp*3.-seconds*.37)-.5)*detail;
    float lace = .92+.83*eddy+1.12*froth+1.11*fine;
    float breakup = noise(.085*water+.17*warp+seconds*.035);
    float jitter = (.17*eddy+.071*froth+.035*fine)*beam;
    float band = .08*beam+foot*.48;

    if (nearHull) {
      // The bow wave climbs the flare, breaks at the shoulder, then peels
      // away as a dispersive train. The transom generates a second set.
      float run = max(0.,bow), start = smoothstep(-beam*.18,beam*.4,bow);
      float width = beam*.47*(1.-exp(-run/(len*.134)));
      float edge = side-width+jitter*.47;
      float skin = start*exp(-abs(edge)/(band*1.55))*(1.-smoothstep(0.,beam,aft));
      shade = max(shade, start*exp(-max(0.,edge)/(.37*beam))*(1.-smoothstep(0.,beam,aft)));
      float pressure = skin*(.24+.97*exp(-run/(2.*beam)));
      foam = max(foam,power*pressure*lace);
      lift += pressure*.032*beam*power;
      if (own.w==2. || own.w==3.) {
        // A planing boat rides clear forward, throwing spray at its chines.
        float plane = smoothstep(3.,14.,speed)*smoothstep(.1,.43,run/len);
        float spray = plane*exp(-abs(edge-.15*beam)/(.21*beam+foot))*(1.-smoothstep(0.,beam,aft));
        lift += spray*(.47+.38*froth);
        foam = max(foam,1.24*spray*lace);
      }
      for (int j=0; j<2; j++) {
        float x = j==0 ? bow : aft;
        if (x<0.) continue;
        float angle = mix(.31,.15,smoothstep(4.,17.,speed));
        float crest = side-(j==0 ? width+.116*max(0.,x-len*.13) : .4*beam+x*angle);
        float widthAt = band+.029*x;
        float energy = power*smoothstep(0.,beam*.55,x)*exp(-x/(speed*6.+beam*1.23));
        float wavelength = clamp(.175*speed*speed,beam*.52,beam*2.6);
        float phase = (crest+.64*jitter)*6.283/wavelength + .46*sin(.51*x-seconds*1.6);
        phase += (breakup-.5)*2.7 + .005*crest*crest;
        float envelope = energy*exp(-abs(crest)/(.15*x+band*2.));
        float breaker = pow(max(0.,cos(phase)),2.)*exp(-abs(crest+jitter)/widthAt);
        breaker *= smoothstep(.19,.81,breakup+.53*froth)*1.13;
        foam = max(foam,energy*breaker*lace);
        slope += (sign(across)*right+h*angle)*envelope*(.21*sin(phase)+.14*froth);
        lift += envelope*cos(phase)*min(.53,wavelength*.034);
      }
    }

    if (path.x>-.25*beam && path.z<1. && abs(path.y)<beam+path.x*.23+foot) {
      float x = max(0.,path.x), y = path.y, age = max(0.,path.w);
      float life = own.w==1. || own.w>=4. ? 60. : own.w>1. ? 24. : 74.;
      float churn = power*smoothstep(-.22*beam,.08*beam,path.x)*(1.-smoothstep(.0,1.,path.z));
      churn *= exp(-age*2.45/life)*(1.-smoothstep(.71,1.,age/life));
      // Two streams merge into a turbulent core. OTH-IV runs a single jet.
      float jets = own.w==3. ? 0. : .21*beam*exp(-x/(beam*4.));
      float broad = .165*beam+.086*x/(1.+.028*x/beam)+.48*foot;
      float swirl = jitter*(1.+1.75*smoothstep(0.,beam*3.,x));
      float r = (abs(y+swirl)-jets)/broad;
      float core = exp(-r*r*1.45);
      float seam = (abs(y+swirl*.86)-.4*beam-.056*x)/(.072*beam+.023*x+foot*.36);
      float rim = exp(-seam*seam);
      float pulse = sin(2.5*x/scale-3.6*seconds+eddy*5.);
      float chop = sin((x*.58+.009*y*y)/scale+2.3*eddy-seconds*1.3);
      float crossWave = churn*exp(-abs(seam)*.49);
      slope += h*chop*crossWave*.16;
      lift += crossWave*scale*.19*chop;
      float boil = clamp(core*(.72+.18*pulse+froth)+rim*.78,0.,1.25);
      foam = max(foam,churn*boil*lace);
      bubbles = max(bubbles,churn*(core+.32*rim));
      slope += churn*(core+rim)*(.21*warp+.12*vec2(froth,pulse));
      lift += churn*core*scale*(.13*pulse+.34*froth);
    }
  }
  float cap = noise(water*.9+seconds*.17)*.6+noise(water*2.7)*.4;
  foam += smoothstep(.62,.95,swell*1.6+cap*.32)*.16*(1.-smoothstep(.6,5.,foot));
  foam = clamp(foam,0.,1.);
  rough += .021*foam;
  // Offset the depth at the waterline as the crests pass the hull.
  gl_FragDepth = clamp(1.-near/((height-clamp(lift+.32*swell,-.55,height*.48))/-d.z*dot(d,axes[2])),0.,1.);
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
  rgb *= 1.-.48*shade;
  rgb += bubbles*vec3(.009,.045,.052);
  rgb += foam*vec3(.104,.13,.149)*(.84+.54*max(0.,dot(n,moon)));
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
  float heat = .36-.11*pow(1.-facing,3.)+.05*(noise(water*.004)-.5)+.10*clamp(swell,-1.,1.)*(1.-smoothstep(1.,30.,foot))+.09*foam;
  color = film(rgb,mix(heat,.27,fade));
}

//// thingVertex
layout(location=0) in vec3 position;
layout(location=1) in vec3 normal;
layout(location=2) in vec4 finish;
uniform mat3 body;
uniform vec3 place, pivot, axis;
uniform vec2 turn;
out vec3 world, facing, local;
out vec4 paint;
vec3 rotate(vec3 p) { return p*turn.x+cross(axis,p)*turn.y+axis*dot(axis,p)*(1.-turn.x); }
void main() {
  world = place+body*(rotate(position)+pivot);
  facing = body*rotate(normal);
  local = position;
  paint = finish;
  gl_Position = project(world);
}

//// thingFragment
in vec3 world, facing, local;
uniform int style; // 0 heat, 1 V-BAT, 2 PBR escort, 3 Stone with deck shading
uniform float touchdown;
in vec4 paint; // colour and warmth, plus 2 where it shines by itself
uniform float glow;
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
  float lit = craft ? 0. : step(1.5,paint.a), heat = craft ? .42 : paint.a>5. ? .66 : paint.a-2.*lit;
  vec3 rgb = paint.rgb*(vec3(.012,.016,.023)*(.65+.35*n.z)+vec3(.12,.125,.12)*max(0.,dot(n,moon))+glow*(.3+.7*abs(n.z)));
  rgb += vec3(.02,.024,.03)*pow(1.-max(0.,dot(n,v)),4.);
  rgb += vec3(.12)*pow(max(0.,dot(n,normalize(v+moon))),40.);
  for (int i=0; i<$LAMPS; i++) {
    if (lampAt[i].w<=0.) continue;
    vec3 off = lampAt[i].xyz-world, l = normalize(off);
    float far = dot(off,off)/(lampAt[i].w*lampAt[i].w);
    rgb += (paint.rgb*(.12+.88*max(0.,dot(n,l)))+.12*pow(max(0.,dot(n,normalize(v+l))),30.))*lampOf[i]/(1.+far*8.);
  }
  if (style==3 && lit<.5) {
    // Salt streaks follow the plating. The non-skid deck has much finer
    // aggregate, two worn wheel tracks and a contact shadow under the duct.
    float grain = noise(local.xz*vec2(2.7,.37)+local.y*.28);
    float weather = noise(local.xz*vec2(16.,1.1)+local.y*.17);
    rgb *= .96+.11*grain+.055*weather;
    if (local.y<2.) rgb *= .74+.26*smoothstep(.1,2.,local.y+weather*.26);
    if (local.x< -22. && abs(local.y-7.4)<.065 && abs(n.z)>.8) {
      float grit = noise(local.xz*36.);
      float streak = noise(local.xz*vec2(.36,9.));
      float tyre = abs(abs(local.z)-1.53);
      float worn = (1.-smoothstep(.06,.47,tyre))*(1.-smoothstep(0.,1.2,-local.x-40.));
      vec2 pad = local.xz+vec2(40.,0.);
      float shadow = exp(-dot(pad,pad)*1.52)*touchdown;
      float drain = smoothstep(6.59,7.82,abs(local.z));
      rgb *= (.92+.17*grit+.15*streak-.23*worn-.32*drain)*(1.-.74*shadow);
      rgb *= .51+.49*smoothstep(0.,2.7,-local.x-22.8);
    }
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
