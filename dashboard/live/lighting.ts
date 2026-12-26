// The light of KestrelBeam and Ukraine Sim: sun, sky, haze, shadows and scanned ground. Each world's own shaders declare what these
// read: eye, sun, axes, lens, noise(), the shadow maps with their matrices, seen(), how far off a point looks, and lit(), how much
// of the sun reaches it.
import { slanted } from "./photo-layers.ts";

/** By the height of the sun: how bright it and the sky are, and the colour of the air. `night` is the light when the sun is gone. */
export const daylight = (night = "vec3(.1,.115,.165)") => `float day() { return smoothstep(-.1,.22,sun.z); }
float dark() { return 1.-smoothstep(-.07,.08,sun.z); }
vec3 sunlight() {
  return mix(vec3(1.,.42,.16),vec3(1.,.95,.87),smoothstep(0.,.42,sun.z))*smoothstep(-.03,.1,sun.z);
}
vec3 skylight() { return mix(${night},vec3(.46,.51,.58),day()); }
vec3 haze(vec3 d) {
  float s = max(0.,dot(d,sun)), low = 1.-smoothstep(.1,.45,sun.z);
  vec3 bright = mix(vec3(.70,.785,.865),vec3(1.,.95,.84),s*s*s*.8);
  vec3 dusk = mix(vec3(.45,.41,.46),vec3(1.05,.5,.2),pow(s,2.5));
  vec3 night = vec3(.05,.052,.07);
  vec3 lit = mix(bright,dusk,low);
  return mix(night+vec3(.34,.13,.03)*pow(s,3.)*smoothstep(-.28,-.02,sun.z),lit,smoothstep(-.12,.12,sun.z));
}
`;
/** The photographed sky, and the light that comes from it. */
export const skylight = `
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
`;
/** The share of sunlight at a point, from a sharp map round the view and a wide one. The two are how far, as a share of the maps' depth,
 *  a thing must stand in front of the point to shade it. */
export const shadows = (close = ".00022", wide = ".0007") => `
float cityLight(vec3 p,vec3 n) {
  // Land outside the square can lie past the far end of the maps. Not every graphics chip clamps that depth to 1 itself.
  vec3 c = min((sunClose*vec4(p+n*.35,1.)).xyz*.5+.5,1.);
  float edge = max(abs(c.x-.5),abs(c.y-.5)), sum = 0.;
  if (edge<.49) {
    float px = 1./float(textureSize(shadowClose,0).x);
    for (int j=0;j<9;j++) sum += texture(shadowClose,vec3(c.xy+px*1.1*(vec2(j%3,j/3)-1.),c.z-${close}));
    sum /= 9.;
    if (edge<.44) return sum;
  }
  c = min((sunView*vec4(p+n*2.4,1.)).xyz*.5+.5,1.);
  float rim = max(abs(c.x-.5),abs(c.y-.5));
  if (rim>.499) return 1.;
  float px = 1./float(textureSize(shadow,0).x), wide = 0.;
  for (int j=0;j<4;j++) wide += texture(shadow,vec3(c.xy+px*(vec2(j&1,j>>1)*1.5-.75),c.z-${wide}));
  return mix(sum,mix(wide*.25,1.,smoothstep(.46,.499,rim)),edge<.49 ? (edge-.44)/.05 : 1.);
}
`;
/** Surfaces under that light. */
export const materials = `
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

/** A shadow map on a texture unit, and how to draw one. */
export function shadowMap(gl: WebGL2RenderingContext, unit: number, size: number) {
  gl.activeTexture(gl.TEXTURE0 + unit);
  const depth = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, depth);
  gl.texStorage2D(gl.TEXTURE_2D, 1, gl.DEPTH_COMPONENT24, size, size);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_COMPARE_MODE, gl.COMPARE_REF_TO_TEXTURE);
  for (const p of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, p, gl.LINEAR);
  for (const p of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, p, gl.CLAMP_TO_EDGE);
  const frame = gl.createFramebuffer();
  gl.bindFramebuffer(gl.FRAMEBUFFER, frame);
  gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, depth, 0);
  gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  return {
    frame,
    unit,
    size,
    cast(solids: () => void) {
      // The map cannot be read while it is being drawn.
      gl.activeTexture(gl.TEXTURE0 + unit);
      gl.bindTexture(gl.TEXTURE_2D, null);
      gl.bindFramebuffer(gl.FRAMEBUFFER, frame);
      gl.viewport(0, 0, size, size);
      gl.clear(gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.POLYGON_OFFSET_FILL);
      gl.polygonOffset(1.5, 3);
      solids();
      gl.disable(gl.POLYGON_OFFSET_FILL);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.activeTexture(gl.TEXTURE0 + unit);
      gl.bindTexture(gl.TEXTURE_2D, depth);
    },
  };
}
export type ShadowMap = ReturnType<typeof shadowMap>;

/** Fetch the sky and the scans of asphalt, grass and sand for two texture units. `arrived` gets the name of each once it can be used. */
export async function surfaces(gl: WebGL2RenderingContext, units: { hdr: number; detail: number }, arrived: (name: "hdr" | "detail") => void) {
  const read = async (name: string, bytes: number) => {
    const response = await fetch("assets/flight/" + name + ".bin");
    if (!response.ok) throw new Error(`Could not load ${name}.bin (${response.status})`);
    const data = await response.arrayBuffer();
    if (data.byteLength !== bytes) throw new Error("Incomplete " + name + " texture");
    return data;
  };
  // What a page does to its own pictures as it uploads them must not touch these.
  const raw = (upload: () => void) => {
    const flipped = gl.getParameter(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    upload();
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, flipped);
  };
  const sky = async () => {
    const pixels = new Uint32Array(await read("sky", 5592320));
    gl.activeTexture(gl.TEXTURE0 + units.hdr);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.texStorage2D(gl.TEXTURE_2D, 8, gl.RGB9_E5, 2048, 512);
    let offset = 0;
    for (let level = 0; level < 8; level++) {
      const w = 2048 >> level, h = 512 >> level;
      raw(() => gl.texSubImage2D(gl.TEXTURE_2D, level, 0, 0, w, h, gl.RGB, gl.UNSIGNED_INT_5_9_9_9_REV, pixels, offset));
      offset += w * h;
    }
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    arrived("hdr");
  };
  const ground = async () => {
    const pixels = new Uint8Array(await read("ground", 3 * 512 * 512 * 4));
    gl.activeTexture(gl.TEXTURE0 + units.detail);
    gl.bindTexture(gl.TEXTURE_2D_ARRAY, gl.createTexture());
    raw(() => gl.texImage3D(gl.TEXTURE_2D_ARRAY, 0, gl.RGBA8, 512, 512, 3, 0, gl.RGBA, gl.UNSIGNED_BYTE, pixels));
    gl.generateMipmap(gl.TEXTURE_2D_ARRAY);
    gl.texParameteri(gl.TEXTURE_2D_ARRAY, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    slanted(gl, gl.TEXTURE_2D_ARRAY);
    arrived("detail");
  };
  await Promise.all([sky(), ground()]);
}
