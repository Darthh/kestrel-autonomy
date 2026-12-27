// The light of KestrelBeam and Ukraine Sim (lighting.ts).
//// daylight
float day() { return smoothstep(-.1,.22,sun.z); }
float dark() { return 1.-smoothstep(-.07,.08,sun.z); }
vec3 sunlight() {
  return mix(vec3(1.,.42,.16),vec3(1.,.95,.87),smoothstep(0.,.42,sun.z))*smoothstep(-.03,.1,sun.z);
}
vec3 skylight() { return mix($night,vec3(.46,.51,.58),day()); }
vec3 haze(vec3 d) {
  float s = max(0.,dot(d,sun)), low = 1.-smoothstep(.1,.45,sun.z);
  vec3 bright = mix(vec3(.70,.785,.865),vec3(1.,.95,.84),s*s*s*.8);
  vec3 dusk = mix(vec3(.45,.41,.46),vec3(1.05,.5,.2),pow(s,2.5));
  vec3 night = vec3(.05,.052,.07);
  vec3 lit = mix(bright,dusk,low);
  return mix(night+vec3(.34,.13,.03)*pow(s,3.)*smoothstep(-.28,-.02,sun.z),lit,smoothstep(-.12,.12,sun.z));
}

//// skylight
//// The photographed sky, and the light that comes from it.
uniform bool hdr, detail;
uniform sampler2D skyMap;
uniform sampler2DArray groundMap;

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

//// shadows
float cityLight(vec3 p,vec3 n) {
  // Land outside the square can lie past the far end of the maps. Not every graphics chip clamps that depth to 1 itself.
  vec3 c = min((sunClose*vec4(p+n*.35,1.)).xyz*.5+.5,1.);
  float edge = max(abs(c.x-.5),abs(c.y-.5)), sum = 0.;
  if (edge<.49) {
    float px = 1./float(textureSize(shadowClose,0).x);
    for (int j=0;j<9;j++) sum += texture(shadowClose,vec3(c.xy+px*1.1*(vec2(j%3,j/3)-1.),c.z-$close));
    sum /= 9.;
    if (edge<.44) return sum;
  }
  c = min((sunView*vec4(p+n*2.4,1.)).xyz*.5+.5,1.);
  float rim = max(abs(c.x-.5),abs(c.y-.5));
  if (rim>.499) return 1.;
  float px = 1./float(textureSize(shadow,0).x), wide = 0.;
  for (int j=0;j<4;j++) wide += texture(shadow,vec3(c.xy+px*(vec2(j&1,j>>1)*1.5-.75),c.z-$wide));
  return mix(sum,mix(wide*.25,1.,smoothstep(.46,.499,rim)),edge<.49 ? (edge-.44)/.05 : 1.);
}

//// materials
//// Surfaces under that light.
vec3 shine(vec3 base,vec3 p,vec3 n) {
  // The square root keeps low sun on flat ground as bright as a camera would.
  vec3 seen = base*(ambient(n)+.92*sunlight()*sqrt(max(0.,dot(n,sun)))*lit(p,n));
  // Bright roofs and concrete keep their detail: what a screen cannot show is eased towards white, as on film.
  vec3 over = max(seen-.55,0.);
  return seen-over+.45*(1.-exp(-over/.45));
}
// Scans carry tangent normals, relative albedo and roughness. Preserve the survey colours and markings.
vec3 groundLight(vec3 base,vec3 p,vec3 n,float grass,float sand) {
  float amount = 1.-smoothstep(95.,380.,seen(p));
  if (!detail || amount<=0.) return shine(base,p,n);
  vec2 uv = p.xy/4.5;
  // Two turns of the same scan, by patches, so that its cracks do not line up from copy to copy.
  vec4 hard = mix(texture(groundMap,vec3(uv,0.)),texture(groundMap,vec3(mat2(.6,.8,-.8,.6)*uv*.87+.31,0.)),smoothstep(.42,.58,noise(p.xy*.11)));
  vec4 mat = mix(hard,texture(groundMap,vec3(uv*.79,1.)),grass);
  float other = smoothstep(.4,.6,noise(p.xy*.17+9.));
  mat = mix(mat,mix(texture(groundMap,vec3(uv*1.18,2.)),texture(groundMap,vec3(mat2(.6,.8,-.8,.6)*uv*.71+.57,2.)),other),sand);
  n = normalize(n+vec3((mat.xy-.5)*vec2(2.,-2.)*amount,0.));
  base *= 1.+amount*(mat.z*2.-1.);
  vec3 view = normalize(eye-p);
  float gloss = pow(max(dot(n,normalize(sun+view)),0.),mix(95.,7.,mat.w));
  return shine(base,p,n)+amount*(1.-mat.w)*sunlight()*gloss*lit(p,n)*.34;
}

//// skyVertex
out vec3 ray;
void main() {
  vec2 corner = vec2(gl_VertexID==1 ? 3. : -1., gl_VertexID==2 ? 3. : -1.);
  gl_Position = vec4(corner,1.,1.);
  ray = axes*vec3(corner/lens.xy,1.);
}

//// skyFragment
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
}
